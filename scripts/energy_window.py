#!/usr/bin/env python3
"""Energy per triage call from coarse power telemetry: idle window vs sustained-load window.

macOS exposes whole-system power without sudo in `ioreg -rn AppleSmartBattery`
(PowerTelemetryData.SystemLoad, mW), but it refreshes only every ~25-60 s, too coarse to time one
10-20 s model call. So instead:

  1. idle window: sample SystemLoad every 2 s for --seconds with nothing triaged
  2. load window: loop the real triage pipeline over the files for --seconds, sampling the same way
  3. energy per call = (P_load - P_idle) x load wall time / number of calls

P is the time-weighted mean of the telemetry readings in each window. Uncertainty is reported as the
standard error of the distinct readings in each window, propagated to the per-call figure. Every
call's category is also recorded, which measures run-to-run stability.

    python scripts/energy_window.py --model qwen2.5-coder:3b --seconds 300 \\
        --out docs/evidence/llm/energy_3b.json examples/*.java tests/fixtures/*.java
"""
from __future__ import annotations

import argparse
import json
import math
import re
import statistics
import subprocess
import sys
import threading
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from llm_triage import OllamaBackend, triage_one  # noqa: E402

FIELDS = re.compile(r'"(SystemLoad|ExternalConnected|CurrentCapacity)"\s*=\s*(\w+)')


MAX_PLAUSIBLE_W = 200  # SystemLoad is unsigned; transient negative values wrap to ~1.8e16 mW


def telemetry() -> dict:
    try:
        out = subprocess.run(["ioreg", "-rn", "AppleSmartBattery"], capture_output=True, text=True, timeout=20).stdout
    except subprocess.TimeoutExpired:  # under heavy memory pressure ioreg can stall; skip this sample
        return {"w": None, "on_charger": None, "battery_pct": None}
    found = dict(FIELDS.findall(out))
    w = int(found["SystemLoad"]) / 1000 if "SystemLoad" in found else None
    return {"w": w if w is not None and 0 < w < MAX_PLAUSIBLE_W else None,
            "on_charger": found.get("ExternalConnected") == "Yes",
            "battery_pct": int(found["CurrentCapacity"]) if "CurrentCapacity" in found else None}


class Window:
    def __init__(self, interval: float = 2.0):
        self.interval, self.samples, self._stop = interval, [], threading.Event()
        self.charger_states: set[bool] = set()

    def _run(self):
        while not self._stop.is_set():
            t = telemetry()
            if t["on_charger"] is not None:
                self.charger_states.add(t["on_charger"])
            if t["w"] is not None:
                self.samples.append((time.monotonic(), t["w"]))
            self._stop.wait(self.interval)

    def __enter__(self):
        self.t0 = time.monotonic()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *exc):
        self._stop.set()
        self._thread.join()
        self.t1 = time.monotonic()

    def stats(self) -> dict:
        """Time-weighted mean over the window and stats of the distinct telemetry updates."""
        s = self.samples
        weighted = sum(w * ((s[i + 1][0] if i + 1 < len(s) else self.t1) - t) for i, (t, w) in enumerate(s))
        mean = weighted / (self.t1 - s[0][0])
        distinct = [w for i, (_, w) in enumerate(s) if i == 0 or w != s[i - 1][1]]
        sem = statistics.stdev(distinct) / math.sqrt(len(distinct)) if len(distinct) > 1 else None
        return {"seconds": round(self.t1 - self.t0, 1), "mean_w": round(mean, 3), "telemetry_updates": len(distinct),
                "distinct_readings_w": distinct, "sem_w": round(sem, 3) if sem else None}


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("files", nargs="+", type=Path)
    p.add_argument("--model", default="qwen2.5-coder:3b")
    p.add_argument("--seconds", type=float, default=300)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()

    start = telemetry()
    print(f"model {args.model}; charger connected: {start['on_charger']}; battery {start['battery_pct']}%")
    backend = OllamaBackend(args.model)
    triage_one(backend, "warmup.java", args.files[0].read_text())  # load the model before measuring
    print(f"idle window: {args.seconds:.0f} s, nothing running ...", flush=True)
    with Window() as idle:
        time.sleep(args.seconds)
    print(f"  idle mean {idle.stats()['mean_w']} W over {idle.stats()['telemetry_updates']} telemetry updates")

    print(f"load window: triage loop over {len(args.files)} files for {args.seconds:.0f} s ...", flush=True)
    calls, categories, latencies = 0, defaultdict(Counter), []
    with Window() as load:
        end = time.monotonic() + args.seconds
        while time.monotonic() < end:
            for f in args.files:
                r = triage_one(backend, f.name, f.read_text())
                calls += 1
                latencies.append(r.get("latency_s"))
                cat = r.get("category") or (r.get("withheld_output") or {}).get("category") or r["status"]
                categories[f.name][f"{cat} ({r['status']})"] += 1
                if time.monotonic() >= end:
                    break
    li, ll = idle.stats(), load.stats()
    charger_states = idle.charger_states | load.charger_states
    valid = len(charger_states) == 1
    delta = ll["mean_w"] - li["mean_w"]
    per_call_wh = delta * ll["seconds"] / calls / 3600
    sem = math.sqrt((li["sem_w"] or 0) ** 2 + (ll["sem_w"] or 0) ** 2)
    per_call_sem_wh = sem * ll["seconds"] / calls / 3600
    result = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "model": args.model, "files": [f.name for f in args.files],
        "on_charger_at_start": start["on_charger"], "charger_states_seen": sorted(charger_states),
        "valid": valid,
        "invalid_reason": None if valid else "charger was connected or disconnected during the measurement",
        "method": "time-weighted mean of ioreg PowerTelemetryData.SystemLoad (whole system), idle window vs "
                  "sustained triage window; energy per call = (P_load - P_idle) x load seconds / calls",
        "idle": li, "load": ll, "calls": calls,
        "latency_s_mean": round(statistics.mean(latencies), 2), "latency_s_stdev": round(statistics.stdev(latencies), 2),
        "power_above_idle_w": round(delta, 3),
        "energy_wh_per_call": round(per_call_wh, 5), "energy_wh_per_call_sem": round(per_call_sem_wh, 5),
        "categories_per_file": {k: dict(v) for k, v in categories.items()},
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2) + "\n")
    print(f"  load mean {ll['mean_w']} W over {ll['telemetry_updates']} telemetry updates; {calls} calls, "
          f"mean latency {result['latency_s_mean']} s")
    if not valid:
        print("INVALID: the charger state changed during the measurement; energy figures not usable")
    print(f"power above idle: {delta:.2f} W -> {per_call_wh:.4f} Wh per triage call (+/- {per_call_sem_wh:.4f} Wh, 1 SE)")
    print("category per file across the repeated calls:")
    for name, counts in categories.items():
        print(f"  {name:30} " + ", ".join(f"{k} x{v}" for k, v in counts.most_common()))
    print(f"Saved {args.out.relative_to(ROOT) if args.out.is_relative_to(ROOT) else args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
