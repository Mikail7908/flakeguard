# FlakeGuard requirements

Version 2 of the requirements. Version 1 is what was pitched in Assessment 001; version 2 records what changed for 002 and why. Version 1, reconstructed from the pitch, is in [requirements-v1.md](requirements-v1.md). The reasoning behind each change is traced in [CHANGELOG-design.md](CHANGELOG-design.md).

**Source key**

| Key | Meaning |
|---|---|
| P | 001 pitch |
| F | 001 review feedback |
| R | Prototype finding (results in [`outputs/`](../../outputs)) |
| S | Security review ([threat-model.md](threat-model.md)) |

**Version key:** *v1* unchanged from the pitch, *v2 changed* reworded or tightened, *v2 new* added.

**Status key:** *Prototype* exists in the imported 001 code, *002* is delivered or tracked by a 002 work item, *Future* is out of scope for the proof of concept. A status of *002* is a commitment, not a claim that the work is finished; the linked issue holds the current state.

## Functional requirements

| ID | Requirement | Source | Version | What changed and why | Status |
|---|---|---|---|---|---|
| FR-1 | Ingest per-test data that CI already produces: duration, coverage, code churn and test smells. | P | v1 | | Prototype (FlakeFlagger CSVs); live CI ingestion is Future |
| FR-2 | Score every test for flakiness risk with a random forest, without rerunning it. | P | v1 | | Prototype |
| FR-3 | Flag tests whose score passes a decision threshold chosen from validation data only, never from the data being scored. | R | v2 changed | v1 used a fixed 0.5. On unseen projects that threshold catches almost nothing (recall 0.03). | 002, delivered: nested threshold, LOPO F1 0.05 to 0.21 ([#3](https://github.com/Mikail7908/flakeguard/issues/3), [ADR](../decisions/2026-12-19-decision-threshold-and-class-weighting.md)) |
| FR-4 | Train each organisation's model on the public corpus plus that organisation's own labelled tests (warm start). | P, R | v2 changed | v1 stated this as an intention. Leave-one-project-out F1 of 0.05 makes it a requirement that must be measured. | 002, measured: see NFR-2 ([#3](https://github.com/Mikail7908/flakeguard/issues/3), [ADR](../decisions/2026-12-19-warm-start-on-own-history.md)) |
| FR-5 | For each flagged test, give a likely root-cause category, the evidence in the code, a suggested fix and a draft pull-request comment. | P | v1 | | Prototype |
| FR-6 | Run triage on a self-hosted small code model. A hosted frontier model is optional and off by default. | F | v2 changed | v1 assumed a frontier model. A small coding model costs less, uses less energy and keeps code in-house. | 002 ([#4](https://github.com/Mikail7908/flakeguard/issues/4)) |
| FR-7 | Remove secrets and personal data from test source before any prompt is built. | S | v2 new | v1 relied on supplier terms or self-hosting and had no redaction step. | 002 ([#5](https://github.com/Mikail7908/flakeguard/issues/5)) |
| FR-8 | Accept model output only if it matches the schema; mark anything else "needs human review". | S | v2 new | Test code is untrusted input to the model and can carry instructions. | 002 ([#6](https://github.com/Mikail7908/flakeguard/issues/6)) |
| FR-9 | Recommend quarantine for a person to decide. FlakeGuard never disables a test or applies a fix itself, and quarantined tests keep running. | P, S | v2 changed | v1 covered quarantine only; v2 extends the rule to generated fixes. | 002 ([#6](https://github.com/Mikail7908/flakeguard/issues/6)) |
| FR-10 | Replace developer identities in CI history with keyed pseudonyms at ingestion. | S | v2 new | CI history names the people who commit and trigger builds; prediction does not need them. | 002 ([#7](https://github.com/Mikail7908/flakeguard/issues/7)) |
| FR-11 | Show risk, evidence, triage result, model used and redaction and validation status on a dashboard. | P, F | v2 changed | The last three were added so a reviewer can verify what happened to each result. | Prototype (risk and triage); 002 (provenance) ([#4](https://github.com/Mikail7908/flakeguard/issues/4)) |
| FR-12 | Compare prediction with rerun-based detection and estimate the value to a team from editable assumptions. | P | v1 | | Prototype |

## Non-functional requirements

| ID | Category | Requirement and measure | Source | Version | What changed and why | Status |
|---|---|---|---|---|---|---|
| NFR-1 | Accuracy (known projects) | Precision of at least 0.70 on the organisation's own code. Current 10-fold cross-validation: precision 0.78, recall 0.65, F1 0.71. | P, R | v1 | This is the pilot's go/no-go gate. | Prototype |
| NFR-2 | Accuracy (new projects) | Report leave-one-project-out and warm-start precision, recall and F1. Provisional target: F1 of at least 0.25 with no more than 20% of a project's tests labelled, against 0.05 cold start. A miss is reported, not hidden. | R | v2 new | v1 had no measure for unseen projects. | 002, measured ([#3](https://github.com/Mikail7908/flakeguard/issues/3)). Cold start (0%): **not met**, pooled F1 0.21 with a nested threshold. 5% and 10% labelled: met on pooled F1 (0.41, 0.49), per-project median borderline (0.252 met, 0.247 just missed). **20% labelled: met** on both views, pooled F1 0.59, median per-project F1 0.32 over the 18 projects with at least 5 flaky tests. Across all 25 projects with any flaky test the median stays below 0.25 (0.22 at 20%). Evidence: [docs/evidence/ml/EVIDENCE.md](../evidence/ml/EVIDENCE.md) |
| NFR-3 | Privacy | No source code, secret or personal data leaves the organisation in the default configuration. | P, F, S | v2 changed | v1 kept CI data in-house but sent flagged test source to a third-party model. | 002 ([#4](https://github.com/Mikail7908/flakeguard/issues/4), [#5](https://github.com/Mikail7908/flakeguard/issues/5)) |
| NFR-4 | Privacy | No developer name, email or username appears in features, model files, logs or the dashboard. Pseudonymised data is still treated as personal data ([ICO guidance](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/data-sharing/anonymisation/pseudonymisation/)). | S | v2 new | | 002 ([#7](https://github.com/Mikail7908/flakeguard/issues/7)) |
| NFR-5 | Security | Each High or Critical threat in the threat model has a mitigation with a repeatable test. | S | v2 new | 001 feedback found mitigations were treated inconsistently. | 002 ([#5](https://github.com/Mikail7908/flakeguard/issues/5), [#6](https://github.com/Mikail7908/flakeguard/issues/6), [#7](https://github.com/Mikail7908/flakeguard/issues/7)) |
| NFR-6 | Security | The triage service listens on localhost only and holds no credentials to change source code or CI. | S | v2 new | | 002 ([#4](https://github.com/Mikail7908/flakeguard/issues/4)) |
| NFR-7 | Latency | Scoring a repository takes under 1 minute after training; local triage takes under 60 seconds per flagged test on an 8 GB Apple M2. Targets, to be measured. | F | v2 new | A local model trades speed for privacy and cost, so the trade must be measured. | 002 ([#4](https://github.com/Mikail7908/flakeguard/issues/4)) |
| NFR-8 | Sustainability and cost | Triage runs on a model of about 3 billion parameters on existing hardware. Tokens, latency and an energy and cost estimate are recorded and compared with a frontier model. | F | v2 new | Direct response to feedback on model choice. | 002 ([#4](https://github.com/Mikail7908/flakeguard/issues/4)) |
| NFR-9 | Accessibility | The dashboard aims for [WCAG 2.2](https://www.w3.org/TR/WCAG22/) level AA: text contrast of 4.5:1, keyboard operation, meaning never carried by colour or icon alone, and a text equivalent for every chart. | S | v2 new | v1 did not state an accessibility standard. Not yet audited. | 002 (partial) ([#9](https://github.com/Mikail7908/flakeguard/issues/9)) |
| NFR-10 | Explainability | Every flag shows the signals or code evidence behind it. | P | v1 | | Prototype |
| NFR-11 | Verifiability | Every reported number is reproducible from a documented command, with its output saved in the repository. | F | v2 new | Feedback asked for direct evidence of code running. | 002 ([#10](https://github.com/Mikail7908/flakeguard/issues/10)) |
