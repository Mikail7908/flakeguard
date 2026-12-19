# Design changelog: v1 to v2

v1 is the design pitched in Assessment 001 (November 2026). v2 is the design for Assessment 002. The v1 diagrams and [requirements](requirements-v1.md) were drawn up during 002, reconstructed from the pitch and the imported prototype.

![Architecture v1](images/architecture-v1.png)

![Architecture v2](images/architecture-v2.png)

Data flows: [v1](images/dfd-level1-v1.png) and [v2](images/dfd-level1.png).

## Triggers

**001 review feedback** (paraphrased)

- **F1.** Asked for direct evidence of code running.
- **F2.** Suggested smaller coding-focused models for triage.
- **F3.** Mitigations were applied inconsistently.

**Prototype finding (R1).** The random forest scores F1 0.71 under 10-fold cross-validation but 0.05 when a whole project is left out ([`outputs/metrics.json`](../../outputs/metrics.json)).

**Security review (S).** STRIDE per element and the OWASP Top 10 for LLM Applications 2025 ([threat-model.md](threat-model.md)).

## Changes

| # | Area | v1 | v2 | Trigger | Requirements |
|---|---|---|---|---|---|
| C1 | Triage model | Frontier model through a third-party API | `qwen2.5-coder:3b` run locally with Ollama; frontier path optional and off by default | F2 | FR-6, NFR-8 |
| C2 | Data boundary | CI data in-house, flagged test source sent out | Default configuration sends nothing outside the organisation | F2, S (T1) | NFR-3 |
| C3 | Prompt input | Test source sent as written | Redaction gate removes secrets and personal data first, for any model | S (T1) | FR-7 |
| C4 | Model output | Trusted once it matched the response format | Source passed as delimited data; output validated; failures go to human review | S (T2) | FR-8 |
| C5 | Developer data | Not considered | Identities pseudonymised with a keyed hash at ingestion | S (T3) | FR-10, NFR-4 |
| C6 | Training | "Trains on each organisation's own CI history", untested | Warm start on public corpus plus k% of own labelled tests, measured at several values of k | R1 | FR-4, NFR-2 |
| C7 | Threshold | Fixed at 0.5 | Chosen from validation predictions only | R1 | FR-3 |
| C8 | Human control | Quarantine is recommended, tests keep running | Same, extended to fixes: nothing is auto-applied, and review decisions feed back as labels | S (T2, T13) | FR-9 |
| C9 | Risk method | Likelihood and impact register (ISO 31000) for selected obstacles | One method for every threat: likelihood x impact on a 5 x 5 scale, mitigation, evidence | F3 | NFR-5 |
| C10 | Evidence | Results shown on slides | Each number has a command and a saved output in the repository | F1 | NFR-11 |
| C11 | Accessibility | No stated standard | WCAG 2.2 AA as the dashboard target | S (design review) | NFR-9 |

## Considered and not changed

| Option | Decision |
|---|---|
| Replace the random forest | Kept. It clearly beat logistic regression and a hand-written rule on known projects. The weakness is transfer between projects, addressed by C6 and C7. |
| Code language model as the predictor (Flakify style) | Future work: it needs test source for training and more compute than the target machine offers. |
| Let FlakeGuard open fix pull requests | Rejected: it would give model output write access to code (OWASP LLM06, Excessive Agency). |
