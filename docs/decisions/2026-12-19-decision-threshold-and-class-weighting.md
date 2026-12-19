# ADR: Choose the decision threshold on other projects' validation folds; keep balanced class weights

- **Status:** Accepted
- **Date:** 2026-12-19
- **Issue:** #3 (cross-project generalisation)
- **Evidence:** `docs/evidence/ml/02_lopo_tuning.png`, `outputs/lopo_tuning.json`, `src/generalisation.py`
  (`inner_oof_threshold`, `run_lopo`), `tests/test_generalisation.py`

## Context

Only 3.6% of tests are flaky. In 001 every model used a fixed threshold of 0.5 on the predicted
probability. On unseen projects the random forest's probabilities are low across the board, so at
0.5 it flagged only 148 of 26,619 tests and caught 2.8% of flaky tests (LOPO F1 0.048). A threshold
is a product decision (how many false alarms per caught flaky test a team tolerates), but picking it
by looking at the test results would leak the answer and overstate performance.

## Options considered

| Option | For | Against |
|---|---|---|
| Fixed 0.5 (001) | No tuning, no leakage | Wrong operating point when classes are imbalanced and probabilities are shifted on new projects |
| Pick the threshold that maximises F1 on the LOPO results | Easy, best-looking number | Test-set leakage: the reported F1 would be optimistic |
| **Nested: for each held-out project, maximise F1 on out-of-fold predictions over the other 26 projects (3-fold GroupKFold, projects never split), then apply it unchanged (chosen)** | No held-out label is used; mirrors deployment, where a new repo has no labels | 3 extra model fits per project; threshold varies by fold |
| Probability calibration (Platt / isotonic) | Better-calibrated scores | Calibrating on other projects does not fix the shift on a new one; adds a fit; same leakage question |

Class imbalance was handled in 001 by `class_weight="balanced_subsample"`. The alternative is no
weighting and let the threshold absorb the imbalance.

## Results (LOPO, 27 projects)

| Random forest | Threshold | Precision | Recall | F1 | Flagged | PR-AUC |
|---|---|---|---|---|---|---|
| balanced (001) | 0.5 | 0.182 | 0.028 | 0.048 | 148 | 0.099 |
| **balanced (001)** | **nested, median 0.20 (range 0.04-0.39)** | **0.145** | **0.390** | **0.211** | 2,614 | 0.099 |
| no weighting | 0.5 | 0.372 | 0.017 | 0.032 | 43 | 0.103 |
| no weighting | nested, median 0.13 (range 0.03-0.61) | 0.115 | 0.392 | 0.178 | 3,296 | 0.103 |

The configuration was selected on mean inner-validation F1 (0.140 balanced vs 0.135 unweighted), which
uses training projects only; the held-out results agree with that choice.

## Decision

- Use a **nested threshold** chosen from the precision-recall curve of inner out-of-fold predictions
  on other projects. On unseen projects it raises F1 from 0.048 to 0.211 (x4.4) and recall from 2.8%
  to 39%, without using any held-out label. PR-AUC is unchanged (0.099) because a threshold only
  moves the operating point; it does not make the ranking better.
- **Keep balanced class weights.** Weighting barely changes ranking (PR-AUC 0.099 vs 0.103) but gives
  the better F1 after threshold tuning (0.211 vs 0.178) and the higher inner-validation F1.

## Consequences

- Honest limit: at 14.5% precision a developer sees about six false alarms for each real flaky test on
  a brand-new repository. That is usable as a "look here first" list, not as an automatic quarantine.
- The threshold is per held-out project and is stored in `outputs/lopo_tuning.json`
  (`tuned_threshold_per_project`) so the warm-start experiment can reuse it without leakage.
- Once a repository has its own labels the best threshold depends on whether F1 is pooled or per
  project: see the warm-start ADR for the measured effect.
- `tests/test_generalisation.py::test_run_lopo_with_threshold_tuning_never_trains_on_held_out_rows`
  asserts that none of the 4 fits per held-out project (3 inner + 1 outer) ever sees its rows.

## References

- Saito, T. and Rehmsmeier, M. (2015) 'The precision-recall plot is more informative than the ROC plot when evaluating binary classifiers on imbalanced datasets', PLOS ONE 10(3).
- Cawley, G.C. and Talbot, N.L.C. (2010) 'On over-fitting in model selection and subsequent selection bias in performance evaluation', JMLR 11.
- scikit-learn: `precision_recall_curve`, `GroupKFold` (https://scikit-learn.org/stable/modules/cross_validation.html#group-k-fold).
