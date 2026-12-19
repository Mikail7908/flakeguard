# FlakeGuard requirements, version 1 (reconstructed)

The 001 pitch did not include a formal requirements document. This list was written during 002 from what the pitch and its prototype stated, so that the change to [version 2](requirements.md) can be traced. IDs match version 2; IDs missing here were added in v2.

| ID | v1 requirement or position |
|---|---|
| FR-1 | Use data CI already produces: test duration, coverage, code churn and test smells. |
| FR-2 | A random forest scores every test for flakiness risk. |
| FR-3 | Flag tests scoring 0.5 or higher. |
| FR-4 | Each organisation's model trains on its own CI history (stated, not tested). |
| FR-5 | A generative-AI step explains the likely cause and drafts a fix in the pull request. |
| FR-6 | Use a frontier model through an enterprise agreement; a self-hosted model was mentioned as an alternative. |
| FR-9 | Quarantine is only recommended, and quarantined tests keep running. |
| FR-11 | A dashboard shows risky tests, why they were flagged and the AI triage. |
| FR-12 | Compare with rerun-based detection and estimate business value. |
| NFR-1 | At least 70% precision on the organisation's own code. |
| NFR-3 | Keep CI data in-house; require supplier terms that forbid training on the code. |
| NFR-10 | Every flag is explained. |

Also in the pitch: a two-week data collection phase, and a 30% reduction in time spent investigating flaky failures as a pilot go/no-go measure.
