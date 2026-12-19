#!/usr/bin/env python3
"""Compare local small-model triage with the cached frontier-model triage (001).

Reads outputs/triage.json (frontier, cached) and one or more local result files, prints a
table and writes docs/evidence/llm/comparison.json. Every number comes from those files or
from the assumptions listed in ASSUMPTIONS (with sources), so it can be re-derived.

    python scripts/compare_triage.py outputs/triage_local.json [outputs/triage_local_1.5b.json]
"""
from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRONTIER = ROOT / "outputs/triage.json"
OUT = ROOT / "docs/evidence/llm/comparison.json"

ASSUMPTIONS = {
    "frontier_model": "claude-sonnet-5-5 (model used for outputs/triage.json in 001)",
    "frontier_price_usd_per_mtok": {"input": 2.00, "output": 10.00,
                                    "source": "Anthropic API pricing, https://platform.claude.com/docs/en/about-claude/pricing"},
    "frontier_tokens": "001 did not log usage. Input tokens assumed equal to the local prompt tokens for the same "
                       "prompt (different tokenizers: treat as +/-20%). Output tokens estimated as characters/4 of "
                       "the cached JSON answer; excludes any thinking tokens, so it is a lower bound.",
    "frontier_energy_wh_per_query": {"low": 0.24, "high": 0.3, "sources": [
        "Google (2025) median Gemini Apps text prompt 0.24 Wh, https://arxiv.org/abs/2508.15734",
        "Epoch AI (2025) ~0.3 Wh per typical GPT-4o query, https://epoch.ai/gradient-updates/how-much-energy-does-chatgpt-use"],
        "note": "No published per-query figure for Claude; these are comparable frontier-model estimates incl. data-centre overhead."},
    "local_energy": "Measured: (mean whole-system power during the model call - 10 s idle baseline) x latency, "
                    "from macOS ioreg PowerTelemetryData.SystemLoad (src/power.py). Laptop on battery.",
    "electricity_gbp_per_kwh": None,  # filled in from ELECTRICITY below
}
ELECTRICITY = {"gbp_per_kwh": 0.3269,
               "source": "Ofgem energy price cap, 1 Jan - 31 Mar 2027, average electricity unit rate (direct debit, "
                         "England, Scotland and Wales) 32.69 p/kWh, https://www.ofgem.gov.uk/your-energy-supply/"
                         "your-energy-bill/energy-price-cap-unit-rates-and-standing-charges"}
USD_TO_GBP = 0.79  # approximate; only used to put both costs in one currency


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def tests_of(results: dict) -> list[str]:
    return [k for k in results if not k.startswith("_")]


def summarise(local_path: Path, frontier: dict) -> dict:
    local = load(local_path)
    meta = local.get("_meta", {})
    rows, latencies, p_tok, o_tok, energy = [], [], [], [], []
    for name in tests_of(local):
        r = local[name]
        f = frontier.get(name, {})
        frontier_cat = f.get("category")
        row = {
            "test": name,
            "status": r.get("status"),
            "local_category": r.get("category"),
            "frontier_category": frontier_cat,
            "agree": (r.get("category") == frontier_cat) if frontier_cat and r.get("category") else None,
            "latency_s": r.get("latency_s"),
            "prompt_tokens": r.get("prompt_tokens"),
            "output_tokens": r.get("output_tokens"),
            "energy_wh_above_idle": (r.get("power") or {}).get("energy_wh_above_idle"),
            "mean_w": (r.get("power") or {}).get("mean_w"),
        }
        rows.append(row)
        if frontier_cat:  # only the 4 shared examples count towards cost/latency stats
            for lst, key in ((latencies, "latency_s"), (p_tok, "prompt_tokens"), (o_tok, "output_tokens"),
                             (energy, "energy_wh_above_idle")):
                if row[key] is not None:
                    lst.append(row[key])
    compared = [r for r in rows if r["agree"] is not None]
    return {
        "file": str(local_path.relative_to(ROOT)) if local_path.is_relative_to(ROOT) else local_path.name,
        "model": meta.get("model"),
        "model_size_bytes": meta.get("model_size_bytes"),
        "model_details": meta.get("model_details"),
        "idle_w": (meta.get("power") or {}).get("idle_w_median_10s"),
        "rows": rows,
        "category_agreement": f"{sum(r['agree'] for r in compared)}/{len(compared)}" if compared else None,
        "latency_s_mean": round(statistics.mean(latencies), 2) if latencies else None,
        "latency_s_max": max(latencies) if latencies else None,
        "prompt_tokens_mean": round(statistics.mean(p_tok)) if p_tok else None,
        "output_tokens_mean": round(statistics.mean(o_tok)) if o_tok else None,
        "energy_wh_per_test_mean": round(statistics.mean(energy), 4) if energy else None,
    }


def frontier_estimate(frontier: dict, prompt_tokens_mean: float | None) -> dict:
    names = tests_of(frontier)
    answer_chars = [len(json.dumps({k: frontier[n][k] for k in
                                    ("category", "confidence", "evidence", "suggested_fix", "pr_comment")}))
                    for n in names]
    out_tokens = statistics.mean(answer_chars) / 4
    price = ASSUMPTIONS["frontier_price_usd_per_mtok"]
    usd = ((prompt_tokens_mean or 0) * price["input"] + out_tokens * price["output"]) / 1e6
    return {"tests": len(names), "input_tokens_est": round(prompt_tokens_mean or 0),
            "output_tokens_est_lower_bound": round(out_tokens),
            "cost_usd_per_test": round(usd, 5), "cost_gbp_per_test": round(usd * USD_TO_GBP, 5),
            "energy_wh_per_test_range": [ASSUMPTIONS["frontier_energy_wh_per_query"]["low"],
                                         ASSUMPTIONS["frontier_energy_wh_per_query"]["high"]]}


def main(paths: list[str]) -> int:
    frontier = load(FRONTIER)
    locals_ = [summarise(ROOT / p if not Path(p).is_absolute() else Path(p), frontier) for p in paths]
    est = frontier_estimate(frontier, locals_[0]["prompt_tokens_mean"] if locals_ else None)
    for s in locals_:
        if s["energy_wh_per_test_mean"] is not None:
            s["electricity_cost_gbp_per_test"] = round(s["energy_wh_per_test_mean"] / 1000 * ELECTRICITY["gbp_per_kwh"], 7)
    ASSUMPTIONS["electricity_gbp_per_kwh"] = ELECTRICITY
    result = {"frontier_estimate": est, "local": locals_, "assumptions": ASSUMPTIONS, "usd_to_gbp": USD_TO_GBP}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, indent=2) + "\n")

    print("Per test (4 examples shared with the 001 frontier output):")
    for s in locals_:
        print(f"\n  {s['model']}  ({(s['model_size_bytes'] or 0) / 1e9:.2f} GB on disk, idle {s['idle_w']} W)")
        print(f"  {'test':30} {'local':22} {'frontier':22} {'agree':5} {'latency':>8} {'tokens in+out':>14} {'Wh>idle':>8}")
        for r in s["rows"]:
            agree = {True: "yes", False: "NO", None: "-"}[r["agree"]]
            local_cat = r["local_category"] or r["status"]
            toks = f"{r['prompt_tokens']}+{r['output_tokens']}" if r["prompt_tokens"] else "-"
            lat = f"{r['latency_s']:.1f}s" if r["latency_s"] is not None else "-"
            wh = f"{r['energy_wh_above_idle']:.4f}" if r["energy_wh_above_idle"] is not None else "-"
            print(f"  {r['test']:30} {local_cat:22} {str(r['frontier_category'] or '-'):22} {agree:5} {lat:>8} {toks:>14} {wh:>8}")
        print(f"  category agreement {s['category_agreement']}, mean latency {s['latency_s_mean']} s, "
              f"mean energy {s['energy_wh_per_test_mean']} Wh/test, electricity £{s.get('electricity_cost_gbp_per_test')}/test")
    print(f"\n  frontier (estimated): {est['input_tokens_est']} in + >={est['output_tokens_est_lower_bound']} out tokens, "
          f"${est['cost_usd_per_test']} (£{est['cost_gbp_per_test']}) per test, "
          f"{est['energy_wh_per_test_range'][0]}-{est['energy_wh_per_test_range'][1]} Wh per query (cited)")
    print(f"\nWrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:] or ["outputs/triage_local.json"]))
