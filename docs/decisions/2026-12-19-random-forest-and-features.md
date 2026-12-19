# ADR: Keep the random forest on raw FlakeFlagger features

- **Status:** Accepted (re-evaluated for 002)
- **Date:** 2026-12-19
- **Issue:** #3 (cross-project generalisation)
- **Evidence:** `docs/evidence/ml/` (`02_lopo_tuning.png`, `outputs/lopo_tuning.json`, `01_reproduce_001.png`)

## Context

001 chose a random forest (RF) because FlakeFlagger (Alshammari et al., 2021) did, and it beat a
logistic regression and a rule-based heuristic under 10-fold cross-validation. 001 also showed the
weakness: on a project the model has never seen (leave-one-project-out, LOPO) F1 fell from 0.71 to
0.05. For 002 the question is whether a different model family, or a different feature
representation, generalises better to unseen projects. Every option below was scored with the same
LOPO protocol over all 27 projects and the same leakage-free threshold procedure (see the threshold ADR).

## Options considered (LOPO, 27 projects, 26,619 tests, 968 flaky)

| Option | F1 @ 0.5 | F1 @ nested threshold | PR-AUC | Notes |
|---|---|---|---|---|
| **RF, class_weight balanced_subsample, raw features (001, chosen)** | 0.048 | **0.211** | **0.099** | best ranking of unseen tests |
| RF, no class weighting, raw | 0.032 | 0.178 | 0.103 | same ranking quality, weaker F1 |
| Histogram gradient boosting, balanced | 0.162 | 0.164 | 0.074 | better default threshold, worse ranking |
| Logistic regression, balanced | 0.093 | 0.144 | 0.063 | close to chance on ranking |
| RF on per-project percentile ranks | 0.000 | 0.086 | 0.063 | normalisation hurts unseen projects |
| RF on per-project z-scores | 0.002 | 0.091 | 0.059 | |
| RF on raw + per-project ranks | 0.000 | 0.099 | 0.086 | |
| Rule-based heuristic (001) | 0.169 | n/a | n/a | no learning, fixed recall 0.36, precision 0.11 |
| Code language model (Flakify-style, CodeBERT) | not run | | | see "Not done" |

Chance PR-AUC is the flaky rate, 0.036.

## Decision

Keep the 001 random forest and its raw features. It ranks unseen projects' tests best (PR-AUC 0.099,
2.7x chance) and, with a nested threshold, gives the best F1 (0.211). Gradient boosting looks better
at the default threshold only because its scores happen to be better calibrated around 0.5; once
both thresholds are chosen properly the RF wins on F1 and on PR-AUC.

**Per-project normalisation is rejected.** The idea was that projects differ in scale (a "slow" test
in one repo is fast in another), so ranking each feature within its own project should transfer
better. It did the opposite on unseen projects (PR-AUC 0.099 -> 0.063) while helping slightly on
known projects (10-fold CV F1 0.709 -> 0.724, PR-AUC 0.776 -> 0.790). The absolute values carry
signal that transfers (for example, absolute execution time and coverage size); ranking inside a
project throws it away. No feature is constant inside every project, so the RF is not simply
memorising project identity through a constant column.

## Consequences

- The model stays simple, fast (the full nested LOPO run, 108 forest fits, takes ~6.5 min on an 8 GB M2) and explainable
  with the 001 feature-importance chart.
- Cold-start quality on a new repository stays low whatever the model; the real lever is the
  repository's own labelled history (warm-start ADR).
- Selection caveat: the 27 projects were used both to compare these options and to report them. The
  configuration was picked on inner-validation F1 (training projects only), and that choice agreed
  with the held-out result, but the table is still one dataset.

## Not done: code language model (Flakify-style)

Flakify (Fatima, Ghaleb and Briand, 2023) fine-tunes CodeBERT on test source code. The FlakeFlagger CSVs used here
contain features only, no source. The source is inside 24 per-project archives on the same Zenodo
record totalling **34.4 GB**, and fine-tuning a 125M-parameter transformer on ~26k test methods is
not practical on an 8 GB Apple M2 without a GPU in the time available. Recorded as future work: a
smaller code model (e.g. a distilled CodeBERT or embeddings from the local qwen2.5-coder used for
triage) fed into the same LOPO and warm-start protocol.

## References

- Alshammari, A., Morris, C., Hilton, M. and Bell, J. (2021) 'FlakeFlagger: Predicting flakiness without rerunning tests', ICSE 2021. Data: Zenodo record 4450723 (CC BY 4.0).
- Fatima, S., Ghaleb, T.A. and Briand, L. (2023) 'Flakify: A black-box, language model-based predictor for flaky tests', IEEE Transactions on Software Engineering, 49(4), pp. 1912-1927.
- Breiman, L. (2001) 'Random forests', Machine Learning 45(1).
