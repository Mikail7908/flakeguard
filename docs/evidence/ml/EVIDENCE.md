# Evidence: cross-project generalisation (issue #3)

What this folder shows: the 001 weakness (the random forest collapses on projects it has never seen,
LOPO F1 0.05 vs 0.71 in 10-fold CV) was reproduced exactly, then attacked three ways: a leakage-free
decision threshold, per-project feature normalisation, and warm-starting on the new project's own
labelled tests. Supports the report's **Proof of Concept development and process** section
("technical decisions justified with evidence") and the business-case claim that FlakeGuard learns
from each organisation's own CI history.

Every PNG terminal screenshot is rendered by `tools/terminal_png.py` from the `.txt` file next to it,
which is the captured stdout/stderr of the real run (local checkout paths shortened to `<repo>`).
Machine: Apple M2, 8 GB RAM. Experiments ran on Python 3.11 with scikit-learn 1.9.1 (before main pinned 1.10.0); the 001 numbers reproduced exactly on that version. Data: FlakeFlagger (Zenodo 4450723, CC BY 4.0).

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
# screenshot (dev-only: pip install playwright; uses the installed Google Chrome)
streamlit run app.py --server.headless true --server.port 8599 &
python tools/screenshot_tab.py "Generalisation" docs/evidence/ml/05_dashboard_generalisation.png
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

**Pooled vs per-project: both figures, and why they differ.** The pooled F1 above treats the 27
held-out evaluation sets as one big set, so it is weighted by flaky tests. Those are very unevenly
spread: spring-boot (168), hbase (146) and alluxio (116) hold 44% of all 968 flaky tests, and the
model does well on exactly these projects (F1 0.84, 0.68 and 0.99 at k = 40%). The per-project figure
gives each project one vote, so the many projects with few flaky tests pull it down.

Scoreable projects: 2 projects have no flaky test at all (excluded: F1 undefined) and 7 have only
1-4 (Achilles, assertj-core, hadoop, handlebars.java, ninja, oryx, zxing). With at most 2-3 flaky
tests in a project's evaluation set, its F1 can only be 0, 0.5, 0.67 or 1 and mostly says nothing; the
6 projects with 1-2 flaky tests score 0 at every k because their one flaky test is always in the
evaluation set and the model never sees one from that project. So the table reports the 25 projects
with any flaky test and, separately, the **18 projects with at least 5 flaky tests**.

Per-project F1 (mean over 5 seeds), median [interquartile range], and projects reaching F1 ≥ 0.25:

| Own labelled tests | Threshold 0.5: all 25 | Threshold 0.5: 18 scoreable | ≥ 0.25 (of 18) | Cold-start threshold: all 25 | Cold-start threshold: 18 scoreable | ≥ 0.25 (of 18) |
|---|---|---|---|---|---|---|
| 0% | 0.000 [0.000-0.000] | 0.000 [0.000-0.000] | 1 | 0.044 [0.000-0.344] | 0.156 [0.044-0.393] | 7 |
| 5% | 0.000 [0.000-0.136] | 0.046 [0.000-0.243] | 5 | 0.113 [0.000-0.382] | 0.252 [0.106-0.449] | 9 |
| 10% | 0.017 [0.000-0.316] | 0.140 [0.013-0.541] | 7 | 0.152 [0.000-0.433] | 0.247 [0.143-0.461] | 9 |
| 20% | 0.171 [0.000-0.578] | 0.265 [0.056-0.673] | 9 | 0.216 [0.019-0.404] | 0.317 [0.170-0.456] | 10 |
| 40% | 0.177 [0.000-0.682] | 0.351 [0.161-0.757] | 10 | 0.233 [0.042-0.480] | 0.359 [0.228-0.489] | 12 |

What this means:
- Warm start clearly helps on both views: the per-project median for the 18 scoreable projects rises
  from 0.00-0.16 (cold) to 0.27-0.32 at 20% labelled.
- The threshold verdict depends on the view. Pooled, 0.5 wins at every k > 0 (large projects with many
  flaky tests get high-precision flags). Per project, the lower cold-start threshold gives the higher
  median at every k, because in small projects the forest rarely scores a flaky test above 0.5. No
  single global threshold is best for both; the right fix is a per-repository threshold tuned on that
  repository's own labels once it has some (future work, see the warm-start ADR).
- The pooled figure should not be quoted alone: "F1 0.59 at 20% labelled" is true for flaky tests
  overall but a typical project sees about 0.27-0.32.

**NFR-2** (F1 ≥ 0.25 with ≤ 20% of a project labelled, `docs/design/requirements.md`):

| k | Pooled F1 (0.5) | Median per-project F1, 18 scoreable (best threshold) | Verdict |
|---|---|---|---|
| 0% | 0.042 (0.214 nested) | 0.156 | **Not met** |
| 5% | 0.405 | 0.252 (cold-start threshold) | Met pooled; per-project borderline |
| 10% | 0.493 | 0.247 (cold-start threshold) | Met pooled; per-project just missed |
| 20% | 0.588 | 0.317 (cold-start threshold) / 0.265 (0.5) | **Met** on both views |
Across all 25 projects including those with 1-4 flaky tests, the per-project median never reaches 0.25
(best 0.216 at 20%).

**4. Tests.** Full suite: 19 passed with the pinned `requirements-dev.txt` (Python 3.13, scikit-learn 1.10.0), as CI runs it. 14 of them are the new leakage/correctness tests (`tests/test_generalisation.py`), including:
held-out project rows never appear in any of the 4 fits per LOPO fold (3 inner + 1 outer); warm-start
evaluation rows never trained on; evaluation set fixed across k; nested, stratified samples;
normalisation of one project never changes another's values. Plus a Streamlit AppTest for the tab.

## Not done (future work)

A Flakify-style code language model: the FlakeFlagger CSVs hold features, not test source. The source
is in 24 per-project archives totalling 34.4 GB on the same Zenodo record, and fine-tuning CodeBERT on
~26k test methods is not practical on an 8 GB M2 without a GPU. See the model ADR.
