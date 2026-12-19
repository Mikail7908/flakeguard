# FlakeGuard user stories

Priority uses MoSCoW: **Must** (the proof of concept fails without it), **Should**, **Could**, **Won't** (not in this release). Requirement IDs refer to [requirements.md](requirements.md). The criteria below are the definition of done, not a record of what has passed. The version column shows whether the need was already in the 001 pitch (*v1*, reconstructed) or added in *v2*.

| ID | Role | Priority | Requirements | Version |
|---|---|---|---|---|
| US-1 | Developer | Must | FR-2, FR-3, FR-11 | v1 |
| US-2 | Developer | Must | FR-5, FR-8, FR-9 | v1, criteria tightened in v2 |
| US-3 | Tech lead | Must | FR-9, FR-11 | v1 |
| US-4 | Tech lead | Should | FR-12 | v1 |
| US-5 | Platform engineer | Must | FR-4, NFR-2 | v1 intent, measured in v2 |
| US-6 | Platform engineer | Must | FR-6, NFR-7, NFR-8 | v2 |
| US-7 | Security reviewer | Must | FR-7, FR-8, NFR-3, NFR-5 | v2 |
| US-8 | Security reviewer | Should | FR-10, NFR-4 | v2 |

## US-1: See which tests are risky

As a **developer**, I want the tests in my repository ranked by flakiness risk, so that I can tell a likely flaky failure from a real one.

- Given a scored repository, tests are listed from highest to lowest risk with their score.
- Tests at or above the threshold are marked in words, not by colour or icon alone.
- No score comes from a model that was trained on that same test.

## US-2: Understand and fix a flagged test

As a **developer**, I want a likely cause and a suggested fix for a flagged test, so that I can repair it without reproducing an intermittent failure first.

- Each result shows a category, confidence, the evidence in the code and a suggested fix.
- A result that fails validation is shown as "needs human review" with no suggested fix.
- Nothing is applied to the code without a person doing it.

## US-3: Decide on quarantine

As a **tech lead**, I want quarantine to be a recommendation that I approve, so that a real defect is not silently ignored.

- FlakeGuard shows the recommendation with its evidence and waits for a decision.
- An approved quarantine keeps the test running and reporting, without blocking the build.
- The decision and date are recorded.

## US-4: Judge whether it is worth it

As a **tech lead**, I want to estimate the saving for my team from my own figures, so that I can decide whether to run a pilot.

- Failure volume, time lost, hourly cost and pipeline length are editable.
- The formula and the false-alarm review cost are shown next to the result.
- Defaults are labelled as illustrative.

## US-5: Adapt the model to our codebase

As a **platform engineer**, I want the model to learn from our own labelled tests, so that it works on projects unlike the public training data.

- Results are reported for 0, 5, 10, 20 and 40% of a project's tests labelled.
- Rows used for evaluation never appear in training, and an automated test checks this.
- The decision threshold is chosen without using evaluation rows.

## US-6: Run triage on our own hardware

As a **platform engineer**, I want triage to run on a small local model, so that it needs no API key and no code leaves our network.

- Triage completes with the network disconnected, once the model is downloaded.
- Model name, latency and token count are recorded for each result.
- CI tests replace the model with a stub, so the build does not depend on it.

## US-7: Verify what reaches the model

As a **security reviewer**, I want proof that secrets are removed and injected instructions are contained, so that I can approve use on internal code.

- A test file holding fake secrets produces a prompt that contains none of them.
- A test file holding hostile instructions cannot produce accepted output containing a URL or shell command.
- Both are covered by automated tests that run in CI.

## US-8: Protect developers' personal data

As a **security reviewer**, I want developer identities pseudonymised at ingestion, so that the tool cannot be used to rank or monitor individuals.

- Identities are replaced by a keyed hash before anything is stored.
- The key is held outside the repository and the dataset.
- The dashboard offers no per-developer view.

## Not in this release (Won't)

Automatic code changes, per-developer reporting, and live integration with a particular CI vendor.
