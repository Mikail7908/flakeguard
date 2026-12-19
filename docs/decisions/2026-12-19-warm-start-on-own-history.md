# ADR: Warm-start on each repository's own labelled history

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
- **Threshold: no single global value is right once a repository has labels.** With no labels use the
  nested cold-start threshold (pooled F1 0.214 vs 0.042). With labels, the two views disagree:
  pooled F1 is higher at 0.5 for every k > 0 (0.405 vs 0.385 at 5%, 0.641 vs 0.499 at 40%) because
  the projects with many flaky tests get high-precision flags (precision ~0.8 vs ~0.3), but the median
  per-project F1 is higher with the lower cold-start threshold at every k (18 projects with at least
  5 flaky tests: 0.317 vs 0.265 at 20%), because the forest rarely scores a small project's flaky tests
  above 0.5. Decision: tune the threshold per repository on its own labels once it has enough of them
  (future work); until then use the cold-start threshold, which serves the typical project better.

## Consequences and honest limits

- **The gain is concentrated.** Pooled F1 is driven by projects with many flaky tests (spring-boot 168,
  hbase 146, alluxio 116; the top three hold 44% of all flaky tests). Per project (each project one
  vote), the median F1 for the 18 projects with at least 5 flaky tests is 0.32 at 20% labelled and
  0.36 at 40% (cold-start threshold), not the pooled 0.59-0.64. Full table with interquartile ranges in
  `docs/evidence/ml/EVIDENCE.md`. The 6 projects
  with only 1-2 flaky tests stay at F1 0 at every k (a project's single flaky test is always in the
  evaluation set, so the model never sees one from that project).
- The threshold comparison was read off this experiment, not chosen in advance, so treat it as a
  hypothesis to confirm on new data.
- Operationally, FlakeGuard needs a labelling loop: rerun-confirmed or developer-confirmed flaky
  failures feed back as labels. The dashboard's Generalisation tab shows the curve so a team can see
  what to expect.

## References

- Alshammari, A. et al. (2021) 'FlakeFlagger: Predicting flakiness without rerunning tests', ICSE 2021.
- Zimmermann, T. et al. (2009) 'Cross-project defect prediction: a large scale experiment on data vs. domain vs. process', ESEC/FSE 2009 (cross-project prediction is hard; the same pattern appears here).
