# Evidence: developer personal data in CI history (mitigation 3)

Threats **T3** (developer identities in CI history are stored or displayed) and **T5** (the pseudonym
key is exposed) in the [threat model](../../design/threat-model.md); requirements **FR-10** and
**NFR-4** in the [requirements](../../design/requirements.md); issue
[#7](https://github.com/Mikail7908/flakeguard/issues/7). Design decision:
[ADR](../../decisions/2026-12-19-hmac-pseudonymisation-of-ci-identities.md).

All data here is **synthetic** ([data/sample_ci/](../../../data/sample_ci/README.md)): six invented
developers named `<First> Example`, emails `dev-<first>@example.com`. No real person appears in any
file or screenshot.

**Method** (the same for every risk in this project): identify, why it is relevant, likelihood x
impact before and after, mitigation, justification, evidence that it works. Scale and bands are the
threat model's: likelihood 1 rare to 5 almost certain, impact 1 negligible to 5 severe;
15 to 25 Critical, 10 to 14 High, 5 to 9 Medium, 1 to 4 Low.

| Threat | Before | After | Main controls |
|---|---|---|---|
| T3 identities in CI history stored or displayed | 4 x 4 = **16 Critical** | 2 x 3 = **6 Medium** | Keyed pseudonyms at ingestion; field-by-field minimisation; no identity or pseudonym downstream of the history store; no per-developer view |
| T5 pseudonym key exposed | 2 x 4 = **8 Medium** | 1 x 4 = **4 Low** | Key from env or git-ignored `.env` only; fail closed; gitleaks in CI and pre-commit; rotation procedure |

## 1. Identify

Real CI history links people to failures. A CI export carries the commit author's name and email,
the user who triggered the build, branch names (`alice/feature-3`), exact timestamps, and JUnit
reports whose properties, hostname and output contain usernames and home-directory paths
([01_before_raw_ci_records.txt](01_before_raw_ci_records.txt)). Commit SHAs identify people
indirectly, because `git log` maps each one to an author. If FlakeGuard stored or displayed this,
anyone with the dashboard could rank developers by "flaky failures caused".

## 2. Why it is relevant here

- FlakeGuard's own value depends on CI history: run-to-run outcome changes on the same commit are the
  strongest flakiness signal. Moving from the research dataset to a team's real CI (FR-1, FR-4)
  brings this personal data in by default.
- It is personal data under UK GDPR, and per-developer failure counts are the raw material of
  worker monitoring. The ICO lists "monitoring that may result in financial loss (such as
  performance management)" among its examples of high-risk processing that needs a DPIA, and warns
  against monitoring "in ways workers do not understand and would not reasonably expect".
- Prediction does not need any of it. Keeping it would breach data minimisation (Art. 5(1)(c)) and
  data protection by design (Art. 25).

## 3. Likelihood x impact

- **T3 before: 4 x 4 = 16 (Critical).** Likely (4): a naive ingester copies every column, and the
  JUnit files leak identities even where the CSV does not. Major impact (4): an identifiable failure
  history of named employees, possible misuse for performance management, a reportable breach if
  exposed.
- **T3 after: 2 x 3 = 6 (Medium).** Unlikely (2): identities are replaced at the first read and
  tests check every output; re-identification needs the history store, the separately held key, or
  a laborious match of run dates against `git log`. Moderate impact (3): what remains is
  pseudonymous and coarse (date, not time), and nothing downstream of the history store holds even a
  pseudonym. It stays Medium, not Low, because pseudonymised data is still personal data and the key
  holder can re-identify (row 3b of the demo).
- **T5 before: 2 x 4 = 8 (Medium)**, as scored in the threat model. **After: 1 x 4 = 4 (Low).** The
  key has no default, cannot be committed without gitleaks failing the build and the pre-commit
  hook, and is rotated; the impact if it does leak is unchanged (full re-identification of the
  history), so only likelihood falls.

## 4. Mitigation

Built in [`src/pseudonymise.py`](../../../src/pseudonymise.py) and
[`src/ingest_ci.py`](../../../src/ingest_ci.py):

1. **Keyed pseudonyms at ingestion.** `HMAC-SHA256(key, "<kind>:<value>")`, truncated to 64 bits:
   `dev_…` for author emails, `usr_…` for triggering users, `c_…` for commit SHAs.
2. **Fail closed.** No key, a short key, a non-hex key or the `.env.example` placeholder stops
   ingestion with exit code 2 before anything is written.
3. **Data minimisation, field by field.** Author name, branch, hostname, JUnit properties, system
   output and failure text are never stored; timestamps are cut to the date plus a run number.
4. **Two tiers.** The pseudonymised history (`outputs/ci_history.csv`, store D1) is git-ignored.
   Features, model inputs, model files and the dashboard carry **no identity and no pseudonym**: one
   row per test, counts and rates only.
5. **No per-developer view.** The dashboard reads features through an allow-list
   (`ingest_ci.dashboard_view`).
6. **Key management.** Key from `FLAKEGUARD_PSEUDONYM_KEY` or a git-ignored `.env`, never committed,
   recorded only as an 8-character fingerprint (`key_id`); storage and rotation in
   [docs/privacy/key-rotation.md](../../privacy/key-rotation.md).
7. **Rights requests still work.** With the key, the controller can find a person's rows
   (`ingest_ci.find_subject`) without storing their email.

## 5. Justification

- **Why keyed, not hashed.** The ICO warns that hashing without "additional data … (eg a salt,
  pepper or encryption key)" is "vulnerable to brute force identification attacks". Emails follow a
  known format, so the candidate space is small: the demo reverses every plain SHA-256 in under
  0.1 s, and a fixed salt in public code makes no difference. HMAC with a secret key is the
  "pepper" the ICO describes: stored separately, it leaves a dictionary attack nothing to compute.
- **Why pseudonymise, not delete.** Retry detection needs a stable value per commit and per person,
  and data subject access and erasure requests need the controller to find a person's rows. Random
  per-record salts or full anonymisation would lose both; a tokenisation vault would add a second
  store of identities to protect. Downstream of the history store FlakeGuard keeps no pseudonym at
  all, so for the model and dashboard the data is effectively anonymous.
- **Why it is not the whole answer.** Pseudonymised data is still personal data (ICO; UK GDPR
  Recital 26). The history store still needs access control, retention and a lawful basis, and the
  key becomes the asset to protect (T5).

## 6. Evidence that it works

| File | Shows | Command |
|---|---|---|
| [01_before_raw_ci_records.png](01_before_raw_ci_records.png) / [.txt](01_before_raw_ci_records.txt) | The synthetic input: names, emails, usernames, branch, SHA and exact time in `runs.csv`; author, username, hostname and home path in the JUnit XML | `head -n 4 data/sample_ci/runs.csv`; `grep -n 'dev-' data/sample_ci/junit/run-0001.xml` |
| [02_after_ingestion.png](02_after_ingestion.png) / [.txt](02_after_ingestion.txt) | Ingestion of 40 runs, 480 results, 12 tests. History rows hold only pseudonyms and the date; features hold no identity or pseudonym; `grep` finds **0** identity strings in all three outputs | `python src/ingest_ci.py data/sample_ci` (with a key set) |
| [03_fails_closed_without_key.png](03_fails_closed_without_key.png) / [.txt](03_fails_closed_without_key.txt) | With no key in the environment and no `.env`, ingestion exits with code 2 and writes nothing | `python src/ingest_ci.py data/sample_ci outputs/failclosed_demo` |
| [04_dictionary_attack_demo.png](04_dictionary_attack_demo.png) / [.txt](04_dictionary_attack_demo.txt) | Plain SHA-256: **5 of 5** authors re-identified from a 115,115-entry dictionary in **94 ms**. Fixed salt: **5 of 5** in **96 ms**. HMAC without the key: **0 of 5** after 575,575 HMACs; brute-forcing the key would take about **10^63 years**. HMAC with the real key: **5 of 5**, which is why the key is protected (T5) | `python scripts/privacy_attack_demo.py` |
| [05_pytest_privacy.png](05_pytest_privacy.png) / [.txt](05_pytest_privacy.txt) | **26 tests pass**, including: no name, first name, email, username, branch or commit SHA from the input in any output file, a saved model input, a fitted model file, the logs and stdout, or the rendered dashboard; same input gives the same pseudonym; a different key gives a different one; fail-closed key handling; the attack test | `python -m pytest -v tests/test_pseudonymise.py tests/test_ingest_ci.py tests/test_privacy_attack.py` |
| [06_dashboard_ci_history.png](06_dashboard_ci_history.png) | The dashboard section: one row per test, no developer column | `python docs/evidence/privacy/capture_ci_dashboard.py` (app on port 8599) |

Timings vary from run to run; the counts do not. History features also behave as intended: the five
intermittently failing tests are marked `history_flaky = 1`, and the genuine regression
(`InvoiceFormatterTest#roundsHalfEven`, 6 failures, all on the broken commits) is not.

To reproduce:

```bash
export FLAKEGUARD_PSEUDONYM_KEY=$(python src/pseudonymise.py --new-key)
python scripts/term_evidence.py docs/evidence/privacy/02_after_ingestion -- "python src/ingest_ci.py data/sample_ci"
```

**Residual risk.** Someone holding the history store and the repository could try to match run dates
and order against `git log`; the date-only timestamps and pseudonymised SHAs make this harder, not
impossible. The key holder can re-identify by design. Neither is removed by this mitigation; both are
handled by access control on the history store and by key management.

## References

- ICO (no date) *Pseudonymisation*. <https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/data-sharing/anonymisation/pseudonymisation/>
- ICO (2023) *Employment practices and data protection: monitoring workers*. <https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/employment/monitoring-workers/data-protection-and-monitoring-workers/>
- UK GDPR Art. 4(5) (definition of pseudonymisation). <https://www.legislation.gov.uk/eur/2016/679/article/4>
- UK GDPR Art. 5(1)(c) (data minimisation). <https://www.legislation.gov.uk/eur/2016/679/article/5>
- UK GDPR Art. 25 (data protection by design and by default). <https://www.legislation.gov.uk/eur/2016/679/article/25>
- UK GDPR Recital 26 (pseudonymised data remains personal data). <https://www.legislation.gov.uk/eur/2016/679/contents>
- ENISA (2019) *Pseudonymisation techniques and best practices*. <https://www.enisa.europa.eu/publications/pseudonymisation-techniques-and-best-practices>
- ENISA (2021) *Data pseudonymisation: advanced techniques and use cases*. <https://www.enisa.europa.eu/publications/data-pseudonymisation-advanced-techniques-and-use-cases>
- NIST (2015) *NISTIR 8053 De-Identification of Personal Information*. <https://doi.org/10.6028/NIST.IR.8053>
- Krawczyk, H., Bellare, M. and Canetti, R. (1997) *RFC 2104 HMAC: Keyed-Hashing for Message Authentication*. <https://www.rfc-editor.org/rfc/rfc2104>
- Eastlake, D. and Panitz, A. (1999) *RFC 2606 Reserved Top Level DNS Names* (why `example.com`). <https://www.rfc-editor.org/rfc/rfc2606>
