"""Measure whole-machine power on Apple-silicon laptops without sudo.

`ioreg -rn AppleSmartBattery` exposes `PowerTelemetryData` with `SystemLoad`, the system's
total power draw in milliwatts, as estimated by the battery/power controller. It needs no
privileges (unlike `sudo powermetrics`). It is whole-system power: the model's share is
estimated as (mean power during inference - idle baseline) x inference time.
"""
from __future__ import annotations

import re
import statistics
import subprocess
import threading
import time

SYSTEM_LOAD = re.compile(r'"SystemLoad"=(\d+)')


def parse_system_load_mw(ioreg_output: str) -> int | None:
    m = SYSTEM_LOAD.search(ioreg_output)
    return int(m.group(1)) if m else None


def read_watts() -> float | None:
    try:
        out = subprocess.run(["ioreg", "-rn", "AppleSmartBattery"], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    mw = parse_system_load_mw(out)
    return mw / 1000 if mw else None


def available() -> bool:
    return read_watts() is not None


def idle_baseline(seconds: float = 10, interval: float = 0.5) -> float | None:
    samples = []
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        w = read_watts()
        if w is not None:
            samples.append(w)
        time.sleep(interval)
    return round(statistics.median(samples), 2) if samples else None


class Sampler:
    """Context manager: samples power in a background thread while the block runs."""

    def __init__(self, interval: float = 0.5):
        self.interval, self.samples = interval, []
        self._stop = threading.Event()

    def _run(self):
        while not self._stop.is_set():
            w = read_watts()
            if w is not None:
                self.samples.append(w)
            self._stop.wait(self.interval)

    def __enter__(self):
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._start = time.perf_counter()
        self._thread.start()
        return self

    def __exit__(self, *exc):
        self._stop.set()
        self._thread.join()
        self.seconds = time.perf_counter() - self._start
        return False

    def summary(self, idle_w: float | None) -> dict:
        if not self.samples:
            return {}
        mean_w = statistics.mean(self.samples)
        result = {"mean_w": round(mean_w, 2), "samples": len(self.samples),
                  "energy_wh_total": round(mean_w * self.seconds / 3600, 5)}
        if idle_w is not None:
            result["idle_w"] = idle_w
            result["energy_wh_above_idle"] = round(max(mean_w - idle_w, 0) * self.seconds / 3600, 5)
        return result
