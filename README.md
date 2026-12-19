# FlakeGuard

[![CI](https://github.com/Mikail7908/flakeguard/actions/workflows/ci.yml/badge.svg)](https://github.com/Mikail7908/flakeguard/actions/workflows/ci.yml)

A flaky test passes and fails on the same code. Finding them by rerunning the suite is slow and
expensive, so FlakeGuard estimates each test's flakiness risk from features of the test and the code
it covers, then asks a language model to suggest a likely root cause for the risky ones.

**Status: prototype.** It works reasonably on projects it has history for and poorly on projects it
has never seen (see [Results](#results)).

## Architecture

```mermaid
flowchart LR
    Z[(Zenodo: FlakeFlagger CSVs)] --> G[data/get_data.py]
    G --> C[src/common.py<br/>join features and rerun labels]
    C --> T[src/train.py<br/>random forest and comparisons]
    C --> E[src/explain.py<br/>permutation importance]
    T --> B[src/baseline.py<br/>rerun vs predict]
    J[examples/*.java] --> R[src/redact.py<br/>remove secrets and PII]
    R --> L[src/llm_triage.py<br/>local LLM triage via Ollama]
    L --> V[src/guard.py<br/>validate output]
    T --> O[(outputs/)]
    E --> O
    B --> O
    V --> O
    O --> A[app.py<br/>Streamlit dashboard]
```

- **Model:** random forest (400 trees, balanced class weights). Every risk score shown in the
  dashboard is out-of-fold, meaning the model did not train on that test.
- **Labels:** a test counts as flaky if iDFlakies or DeFlaker flagged it, or if it both passed and
  failed across 10,000 reruns.
- **Triage:** runs on a small local coding model, `qwen2.5-coder:3b` served by
  [Ollama](https://ollama.com) on `127.0.0.1`, so test code never leaves the machine and no API key
  is needed. Secrets and personal data are redacted before the prompt is built (`src/redact.py`), the
  code is passed as fenced data, and every answer is validated against a fixed schema with no URLs or
  shell commands allowed (`src/guard.py`). Anything that fails goes to human review, and suggestions
  are never applied automatically. A hosted frontier model is still available as an opt-in
  (`--backend anthropic --allow-remote`). `outputs/triage.json` holds the cached 001 results from the
  hosted model; the four Java tests in `examples/` were written for this prototype. Design decisions
  are in [`docs/decisions/`](docs/decisions/). Note: the 3B model is under the Qwen Research
  License (non-commercial); the 1.5B and 7B sizes are Apache-2.0.

## Quick start

Needs Python 3.12 or 3.13.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

streamlit run app.py          # dashboard, using the committed results
```

To reproduce the results from the raw data:

```bash
python data/get_data.py       # downloads three CSVs from Zenodo (about 10 MB)
python src/train.py           # a few minutes: metrics, predictions, model, comparison chart
python src/explain.py         # feature-importance chart
python src/baseline.py        # rerun-vs-predict analysis
ollama serve &                                   # local LLM server (https://ollama.com)
ollama pull qwen2.5-coder:3b                     # ~1.9 GB, once
python src/llm_triage.py                         # triage examples/ -> outputs/triage_local.json
python src/llm_triage.py --show-prompt tests/fixtures/LeakyConfigTest.java   # see what the model is sent
```

To run the tests (no dataset, model or API key needed; Ollama is mocked):

```bash
pip install -r requirements-dev.txt
pytest
```

### CI history and developer privacy

Real CI history names the people who commit and trigger builds. `src/ingest_ci.py` reads a CI
export (a runs CSV plus JUnit XML), replaces developer identities with keyed HMAC-SHA256 pseudonyms
as it reads them, drops everything prediction does not need, and writes per-test history features
that contain no identity at all. It refuses to run without a key.

```bash
cp .env.example .env    # then put the output of the next command in it (never commit .env)
python src/pseudonymise.py --new-key
python src/ingest_ci.py data/sample_ci            # SYNTHETIC sample: invented developers only
python scripts/privacy_attack_demo.py             # why a plain hash of emails is not enough
```

`data/sample_ci/` is synthetic (`dev-alice@example.com` and so on). Design and evidence:
[ADR](docs/decisions/2026-12-19-hmac-pseudonymisation-of-ci-identities.md),
[evidence](docs/evidence/privacy/EVIDENCE.md), [key rotation](docs/privacy/key-rotation.md).

### Security scans

CI runs [gitleaks](https://github.com/gitleaks/gitleaks) over the full git history and
[pip-audit](https://pypi.org/project/pip-audit/) over the pinned requirements on every push and
pull request; a finding fails the build. To scan locally before each commit:

```bash
brew install gitleaks                          # 8.30.1, as pinned in CI
pip install pre-commit==4.7.0 && pre-commit install
```

Evidence, including planted canaries being caught: [docs/evidence/security/ci-scans](docs/evidence/security/ci-scans/EVIDENCE.md).

## Results

26,619 tests from 27 Java projects, 968 of them labelled flaky (3.6%). Values come from
[`outputs/metrics.json`](outputs/metrics.json), at a 0.5 decision threshold.

**Known projects (stratified 10-fold cross-validation)**

| Approach | Precision | Recall | F1 | ROC AUC | PR AUC |
|---|---|---|---|---|---|
| Rule-based test smells | 0.11 | 0.36 | 0.17 | n/a | n/a |
| Logistic regression | 0.11 | 0.60 | 0.19 | 0.81 | 0.18 |
| **Random forest** | **0.78** | **0.65** | **0.71** | **0.97** | **0.78** |

**Unseen projects (leave-one-project-out)**

| Approach | Precision | Recall | F1 | ROC AUC | PR AUC |
|---|---|---|---|---|---|
| Rule-based test smells | 0.11 | 0.36 | 0.17 | n/a | n/a |
| Logistic regression | 0.05 | 0.46 | 0.09 | 0.55 | 0.06 |
| Random forest | 0.18 | 0.03 | 0.05 | 0.68 | 0.10 |

The second table is the main weakness: on a brand-new project the forest misses almost every flaky
test, and even the simple rules do better on F1.

**Compared with rerunning** ([`outputs/baseline.json`](outputs/baseline.json)): matching the model's
recall on known projects would take about 1,536 reruns of every suite, roughly 10,900 CPU-hours. The
median flaky test (among those that failed at all) fails about once in 141 runs.

## Project structure

```
app.py               Streamlit dashboard
data/get_data.py     dataset download (CSVs are not committed)
data/sample_ci/      SYNTHETIC CI history (invented developers) for the ingestion and privacy demo
src/                 loading, training, explanation, baseline, triage, CI ingestion and pseudonymisation
scripts/             evidence capture, sample generator, privacy attack demo, scanner canaries
examples/            illustrative flaky Java tests used for triage
outputs/             committed metrics, predictions, charts and triage results
tests/               pytest smoke tests
docs/evidence/       terminal captures showing the code running
```

## Data and attribution

This project uses the dataset published with FlakeFlagger:

> Alshammari, A., Morris, C., Hilton, M. and Bell, J. (2021) *Flaky Test Dataset to Accompany
> "FlakeFlagger: Predicting Flakiness Without Rerunning Tests"*. Zenodo.
> [doi:10.5281/zenodo.4450723](https://doi.org/10.5281/zenodo.4450723).
> Licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

The raw CSVs are not redistributed here. Files in `outputs/` are derived from them (for example,
`predictions.csv` includes test names, labels, failure rates and execution times, with FlakeGuard's
risk scores added).

The root-cause categories follow Luo, Q., Hariri, F., Eloussi, L. and Marinov, D. (2014) *An
empirical analysis of flaky tests*, FSE 2014.

## AI assistance

The code in this repository was developed with Claude Code (Anthropic), used as an agentic coding
assistant under the direction of the repository owner, who reviews and merges the changes. Commits
made with its help after the initial prototype import carry a `Co-Authored-By: Claude` trailer. The
prototype in that first commit was also built with Claude Code.

## About this document

This README is project documentation. It is not the coursework report.

## Licence

Code: [MIT](LICENSE). The dataset keeps its own licence (above).
