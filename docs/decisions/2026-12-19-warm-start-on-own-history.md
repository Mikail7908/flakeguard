# ADR: Warm-start on each repository's own labelled history; switch threshold policy once it has labels

- **Status:** Accepted
- **Date:** 2026-12-19
- **Issue:** #3 (cross-project generalisation)
- **Evidence:** `docs/evidence/ml/warm_start.png`, `docs/evidence/ml/warm_start.json`,
  `docs/evidence/ml/03_warm_start.png`, `src/warm_start.py`, `src/generalisation.py` (`warm_start_split`)

## Context

001 claimed that "FlakeGuard trains on each organisation's own CI history" as the answer to its weak
result on unseen projects (LOPO F1 0.05). That claim was never measured. A new customer repository
has no flaky-test labels on day one; it collects them as its CI reruns tests and developers confirm
flaky failures. The question is how many of its own labels the model needs before it is useful.

## Options considered

| Option | For | Against |
|---|---|---|
| Cross-project model only (cold start) | Works on day one | F1 0.21 at best, precision 0.15 (threshold ADR) |
| Per-repository model only | Fits local conventions | A repo has a handful of flaky tests: far too few labels to train a forest alone |
| **Warm start: all other projects + the repo's own labelled tests as they accumulate (chosen)** | Uses both sources; no new model type | Needs a labelling loop (reruns / developer confirmation) |
| Transfer-learning / domain adaptation | Principled | More complex; no evidence it beats simply adding labelled rows for a forest |

## How it was measured

For each of the 27 projects in turn: train on all other projects plus a stratified k% of that project's
tests (k = 0, 5, 10, 20, 40%), and score on a fixed, stratified 60% of the project that is never
trained on and is the same for every k (so curves compare like with like; samples are nested, so 10%
contains the 5%). Repeated with 5 seeds; metrics pooled over the 27 evaluation sets (15,972 tests,
583 flaky per seed), shown as mean ± seed SD. Unit tests assert the evaluation rows never reach
training.

## Results (random forest from 001, 5 seeds)

| Own labelled tests in training | F1 @ 0.5 | Precision | Recall | PR-AUC | F1 @ cold-start threshold |
|---|---|---|---|---|---|
| 0% (unseen project) | 0.042 ± 0.007 | 0.184 | 0.024 | 0.103 | **0.214** ± 0.008 |
| 5% | **0.405** ± 0.016 | 0.782 | 0.273 | 0.477 | 0.385 |
| 10% | **0.493** ± 0.023 | 0.816 | 0.354 | 0.561 | 0.423 |
| 20% | **0.588** ± 0.021 | 0.801 | 0.464 | 0.637 | 0.457 |
| 40% | **0.641** ± 0.024 | 0.776 | 0.546 | 0.709 | 0.499 |

Reference: 10-fold CV on known projects (001) F1 0.709, PR-AUC 0.776.

## Decision

- Train on all other projects **plus** the repository's own labelled tests, retraining as labels arrive.
  Labelling just 5% of a repository's tests raises pooled F1 from 0.04 to 0.41 and PR-AUC from 0.10 to
  0.48; at 40% the model reaches F1 0.64, about 90% of the known-project figure. This supports the 001
  claim, now with numbers.
- **Threshold policy depends on whether the repository has labels.** With no labels use the nested
  cold-start threshold (F1 0.214 vs 0.042). Once the repository contributes labelled tests, the
  cold-start threshold (median 0.20) is too low: it trades precision 0.78 -> 0.29 for recall, and F1 at
  0.5 is higher at every k > 0 (0.405 vs 0.385 at 5%, 0.641 vs 0.499 at 40%). So: 0.5 once labels
  exist, re-tuned by cross-validation on the repository's own labels when there are enough of them.

## Consequences and honest limits

- **The gain is concentrated.** Pooled F1 is driven by projects with many flaky tests (spring-boot 168,
  hbase 146, alluxio 116; the top three hold 44% of all flaky tests). The median per-project F1 at 0.5
  is 0.00 at 5%, 0.17 at 20% and 0.18 at 40%; 8 of 25 projects reach F1 ≥ 0.5 at 40%. The 6 projects
  with only 1-2 flaky tests stay at F1 0 at every k (a project's single flaky test is always in the
  evaluation set, so the model never sees one from that project).
- The "0.5 once labels exist" rule was read off this experiment, not chosen in advance, so treat it as
  a hypothesis to confirm on new data. A per-repository nested threshold is future work.
- Operationally, FlakeGuard needs a labelling loop: rerun-confirmed or developer-confirmed flaky
  failures feed back as labels. The dashboard's Generalisation tab shows the curve so a team can see
  what to expect.

## References

- Alshammari, A. et al. (2021) 'FlakeFlagger: Predicting flakiness without rerunning tests', ICSE 2021.
- Zimmermann, T. et al. (2009) 'Cross-project defect prediction: a large scale experiment on data vs. domain vs. process', ESEC/FSE 2009 (cross-project prediction is hard; the same pattern appears here).
