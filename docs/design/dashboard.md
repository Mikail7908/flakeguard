# Dashboard: annotated screenshots

Screenshots of the v1 prototype dashboard (the imported 001 code), captured headless with [`capture_dashboard.py`](capture_dashboard.py). All data shown comes from the public [FlakeFlagger dataset](https://zenodo.org/records/4450723) (Alshammari et al., 2021; CC BY 4.0) and the illustrative example tests in [`examples/`](../../examples).

## Risky tests view

![Dashboard: risky tests view with numbered callouts](images/dashboard-risk.png)

| # | Element | Purpose | Requirements |
|---|---|---|---|
| 1 | Headline metrics | Model quality from 10-fold cross-validation, and the reruns needed to match it | FR-12, NFR-1 |
| 2 | View tabs | Separate the ranked list, explanation, comparison, triage and value views | FR-11 |
| 3 | Repository selector | Scope the list to one project | FR-11 |
| 4 | Ranked test table | Risk score, flag, confirmed label and observed failure rate | FR-2, FR-3 |

## Triage view

![Dashboard: triage view with numbered callouts](images/dashboard-triage.png)

| # | Element | Purpose | Requirements |
|---|---|---|---|
| 1 | Flagged test selector | Choose a test to inspect | FR-11 |
| 2 | Test source | The code the model was given | NFR-10 |
| 3 | Root cause, evidence and fix | A suggestion for a developer to check | FR-5, FR-9 |
| 4 | Draft pull-request comment | Text a developer can post; nothing is posted automatically | FR-5, FR-9 |

## Planned for v2

| Change | Requirements |
|---|---|
| Show the model used, latency, and redaction and validation status with each triage result | FR-11 |
| Show a clear "needs human review" state when validation fails | FR-8 |
| Add a generalisation view with the warm-start results | FR-4, NFR-2 |
| Record a reviewer's quarantine decision | FR-9 |
| Accessibility audit: the current tabs and flags lean on emoji, and charts are images without a text equivalent | NFR-9 |
