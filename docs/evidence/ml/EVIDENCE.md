# Evidence: cross-project generalisation (issue #3)

What this folder shows: the 001 weakness (the random forest collapses on projects it has never seen,
LOPO F1 0.05 vs 0.71 in 10-fold CV) was reproduced exactly, then attacked three ways: a leakage-free
decision threshold, per-project feature normalisation, and warm-starting on the new project's own
labelled tests. Supports the report's **Proof of Concept development and process** section
("technical decisions justified with evidence") and the business-case claim that FlakeGuard learns
from each organisation's own CI history.

Every PNG terminal screenshot is rendered by `tools/terminal_png.py` from the `.txt` file next to it,
which is the captured stdout/stderr of the real run (local checkout paths shortened to `<repo>`).
Machine: Apple M2, 8 GB RAM, Python 3.11, scikit-learn 1.9.1. Data: FlakeFlagger (Zenodo 4450723, CC BY 4.0).

## Commands (run from the repo root)

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
python data/get_data.py
cd src
python train.py            # 1. reproduce 001                         (~2 min)
python lopo_tuning.py      # 2. threshold / weighting / normalisation  (took 32 min)
python warm_start.py       # 3. warm start, 5 seeds x 5 k x 27 projects (took 2 h 58 min here, machine shared with other jobs)
cd .. && python -m pytest -v   # 4. leakage tests
streamlit run app.py           # 5. Generalisation tab
```

## Files

| File | What it is |
|---|---|
| `01_reproduce_001.txt/.png` | `train.py` re-run: identical to the committed 001 `outputs/metrics.json` |
| `01_reproduce_compare.txt` | Script output: max absolute difference over every metric = 0, confusion matrix identical |
| `metrics_001_committed.json` | Copy of the 001 metrics as committed, for the comparison |
| `02_lopo_tuning.txt/.png` | `lopo_tuning.py` run (8 configurations x 27 held-out projects, plus CV check) |
| `lopo_tuning.json/.png` | Full results, per-project thresholds, chart |
| `03_warm_start.txt/.png` | `warm_start.py --seeds 5` run |
| `warm_start.json/.png` | Full results incl. per-project F1 at each k, chart |
| `04_pytest.txt/.png` | Test run: leakage tests pass |
| `05_dashboard_generalisation.png` | The new dashboard tab, screenshotted with headless Chrome |

Decisions citing these numbers: `docs/decisions/2026-12-19-random-forest-and-features.md`,
`2026-12-19-decision-threshold-and-class-weighting.md`, `2026-12-19-warm-start-on-own-history.md`.

## Headline numbers

**1. Reproduction (001).** 26,619 tests, 968 flaky (3.64%), 27 projects, 23 features. RF 10-fold CV
precision 0.775, recall 0.653, F1 0.709; LOPO precision 0.182, recall 0.028, F1 0.048, PR-AUC 0.099.
Identical to 001 (max difference 0.00). `predictions.csv` differs only in the last float digits and
was not re-committed.

**2. Unseen projects (LOPO, no labels from the new project).**

| Configuration | F1 @ 0.5 | F1 @ nested threshold | PR-AUC |
|---|---|---|---|
| RF balanced, raw (001) | 0.048 | **0.211** (P 0.145, R 0.390) | 0.099 |
| RF no class weighting | 0.032 | 0.178 | 0.103 |
| RF per-project rank | 0.000 | 0.086 | 0.063 |
| RF per-project z-score | 0.002 | 0.091 | 0.059 |
| RF raw + per-project rank | 0.000 | 0.099 | 0.086 |
| RF no weighting, per-project rank | 0.000 | 0.100 | 0.066 |
| Logistic regression | 0.093 | 0.144 | 0.063 |
| Gradient boosting | 0.162 | 0.164 | 0.074 |

- Nested threshold (chosen on the other 26 projects' out-of-fold predictions only): F1 0.048 -> 0.211,
  recall 2.8% -> 39%. Median threshold 0.20 (range 0.04-0.39). Ranking (PR-AUC) unchanged.
- Class weighting: balanced kept (F1 0.211 vs 0.178; inner-validation F1 0.140 vs 0.135).
- Per-project normalisation: **rejected**, it hurts unseen projects (PR-AUC 0.099 -> 0.063) although it
  helps known projects slightly (CV F1 0.709 -> 0.724).
- Selection was made on inner-validation F1 (training projects only); it agrees with the held-out result.

**3. Warm start (pooled over the 27 projects' held-out 60%; mean ± SD over 5 seeds).**

| Own labelled tests | F1 @ 0.5 | Precision | Recall | PR-AUC | F1 @ cold-start threshold | Median per-project F1 @ 0.5 |
|---|---|---|---|---|---|---|
| 0% | 0.042 ± 0.007 | 0.184 | 0.024 | 0.103 | 0.214 | 0.000 |
| 5% | 0.405 ± 0.016 | 0.782 | 0.273 | 0.477 | 0.385 | 0.000 |
| 10% | 0.493 ± 0.023 | 0.816 | 0.354 | 0.561 | 0.423 | 0.017 |
| 20% | 0.588 ± 0.021 | 0.801 | 0.464 | 0.637 | 0.457 | 0.171 |
| 40% | 0.641 ± 0.024 | 0.776 | 0.546 | 0.709 | 0.499 | 0.177 |

In the chart, "001 model" = the 001 forest at threshold 0.5; "002 model" = the same forest with each
project's cold-start nested threshold. Their predictions are identical; only the threshold differs.

- Warm start helps a lot in pooled terms: 5% of a project's labels gives F1 0.41 (from 0.04); 40% gives
  0.64, ~90% of the known-project CV figure (0.709).
- Honest limits: the gain is concentrated in projects with many flaky tests (top three hold 44% of
  them); median per-project F1 stays low (0.18 at 40%); 8 of 25 projects with flaky tests reach
  F1 ≥ 0.5 at 40%; the 6 projects with 1-2 flaky tests stay at 0.
- Once a project has labels, the cold-start threshold is too low (precision falls to ~0.3); 0.5 wins
  at every k > 0.

**4. Tests.** 14 leakage/correctness tests pass (`tests/test_generalisation.py`), including:
held-out project rows never appear in any of the 4 fits per LOPO fold (3 inner + 1 outer); warm-start
evaluation rows never trained on; evaluation set fixed across k; nested, stratified samples;
normalisation of one project never changes another's values. Plus a Streamlit AppTest for the tab.

## Not done (future work)

A Flakify-style code language model: the FlakeFlagger CSVs hold features, not test source. The source
is in 24 per-project archives totalling 34.4 GB on the same Zenodo record, and fine-tuning CodeBERT on
~26k test methods is not practical on an 8 GB M2 without a GPU. See the model ADR.
