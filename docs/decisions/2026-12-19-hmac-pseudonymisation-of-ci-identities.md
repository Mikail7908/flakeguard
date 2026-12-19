# ADR: Pseudonymise developer identities in CI history with a keyed HMAC at ingestion

- **Status:** Accepted
- **Date:** 2026-12-19
- **Requirements:** FR-10, NFR-4 ([requirements](../design/requirements.md))
- **Threats addressed:** T3 developer personal data exposed through CI history; T5 pseudonym key exposed ([threat model](../design/threat-model.md))
- **Issue:** [#7](https://github.com/Mikail7908/flakeguard/issues/7)

## Context

Real CI history names people: the commit author's name and email, the user who triggered the
build, branch names such as `alice/fix-cache`, home-directory paths in JUnit output, and commit SHAs
that `git log` maps straight back to an author. The research dataset behind the 001 prototype
(FlakeFlagger) has none of this, but any team running FlakeGuard on its own CI would. A history of
who broke the build invites performance monitoring of individual developers, which is processing of
personal data under UK GDPR and is not needed to predict whether a *test* is flaky.

Two things still need some notion of identity:

1. **Linkage.** Detecting a retry needs "the same commit run again", and spotting a manual
   rerun-to-green needs "the same person re-triggered it". Both need a stable value per commit and
   per person, not the identity itself.
2. **Data subject rights.** If a developer asks for their data or for its erasure (UK GDPR Arts. 15
   and 17), the controller must be able to find their rows.

## Options considered

| Option | Linkage kept? | Rights requests possible? | Resists a dictionary attack? | Verdict |
|---|---|---|---|---|
| Keep identities in clear | Yes | Yes | n/a: no protection | Rejected: fails NFR-4 and data minimisation (Art. 5(1)(c)) |
| Plain hash, SHA-256(email) | Yes | Yes | **No.** Emails follow a known format and come from a small space; `scripts/privacy_attack_demo.py` reverses all 5 synthetic authors from a 115,115-entry dictionary in about 0.2 s | Rejected |
| Hash with one fixed salt in the code | Yes | Yes | **No.** The salt is public (the repo is public), so the attacker adds it; same result | Rejected |
| Hash with a random salt per record | **No**: the same person gets a different value each time | No | Yes | Rejected: breaks linkage |
| Tokenisation (random token, lookup table) | Yes | Yes (via the table) | Yes | Viable, but needs a stateful vault that maps tokens to identities, which is itself a store of personal data to secure, back up and keep consistent across ingestion runs |
| Anonymisation (drop identities, no pseudonym) | No | Not needed | Yes | Strongest, and used for everything downstream (see Decision); on its own it loses retry-by-same-person and rights handling in the history store |
| Slow hash (bcrypt) | Only with a shared salt, which the ICO notes must then be protected | Yes | Slows a dictionary attack but does not stop one: about 10^5 candidate emails stays feasible | Rejected: bcrypt's unique per-hash salt breaks linkage, and without it the protection is only a work factor |
| **Keyed HMAC-SHA256 with a secret key (chosen)** | Yes | Yes, by recomputing with the key | **Yes** without the key: 2^256 keys to search | Chosen |

The ICO's guidance names exactly the weakness the demo exploits: hashing "that do[es] not use
additional data to generate a pseudonym (eg a salt, pepper or encryption key)" is "vulnerable to brute
force identification attacks", and a robust approach must stop an attacker who can "make educated
guesses about the input". In the ICO's terms the HMAC key is a **pepper**: secret and "stored
separately from hashes in a secure environment".

## Decision

`src/ingest_ci.py` pseudonymises each CI record the moment it is read, using `src/pseudonymise.py`:

- `pseudonym = prefix + HMAC-SHA256(key, "<kind>:<normalised value>")[:16 hex]`, with kinds `email`,
  `user` and `commit` so values in different fields never collide. HMAC is the keyed-hash
  construction NIST and ENISA describe for pseudonymisation; truncating to 64 bits keeps the output
  short with negligible collision risk for any realistic team size.
- The key is at least 256 random bits from `FLAKEGUARD_PSEUDONYM_KEY` or a git-ignored `.env`.
  **There is no default and no fallback: without a valid key ingestion stops** (fail closed). Each
  output records an 8-character key fingerprint (`key_id`) so data from different keys is never mixed.
- **Data minimisation, field by field:** author email, triggering user and commit SHA become
  pseudonyms; author name, branch, hostname, JUnit properties, system output and failure text are
  never stored; the timestamp is cut to the date plus a run sequence number.
- **Two tiers.** The pseudonymised history (data store D1) is still personal data and is
  git-ignored. Everything downstream of it, the per-test features, the model input, model files and
  the dashboard, holds **no identity and no pseudonym at all**: one row per test, counts and rates
  only. So for the model and the dashboard this is effectively anonymisation; pseudonyms exist only
  where linkage and rights requests need them.
- No per-developer view or aggregate exists in the dashboard; `ingest_ci.dashboard_view` is an
  allow-list of per-test columns.

## Consequences

- **Evidence** (all in [`docs/evidence/privacy/`](../evidence/privacy/EVIDENCE.md)):
  `tests/test_ingest_ci.py` checks every name, first name, email, username, branch name and commit SHA
  of the input against every output file, a model input file, a fitted model file, the logs and the
  rendered dashboard; `tests/test_pseudonymise.py` checks determinism, key dependence and fail-closed
  key handling; `tests/test_privacy_attack.py` and the demo script show plain and fixed-salt hashes
  reversed and HMAC pseudonyms holding.
- **The key becomes the critical asset (T5).** With the key and the history, re-identification is
  as easy as with plain hashes (run 3b of the demo). The key is kept apart from the data, is scanned
  for by gitleaks, and is rotated as in [key-rotation.md](../privacy/key-rotation.md).
- **Pseudonymised data is still personal data** (ICO; UK GDPR Recital 26). The history store still
  needs access control, a retention period and a lawful basis. This ADR reduces the risk; it does not
  take the data out of scope of UK GDPR.
- **Residual linkage risk:** someone with the history, the repository and its `git log` could try
  to match run dates and order to commits. Cutting timestamps to the day and pseudonymising the SHA
  makes this harder, not impossible; the history is therefore access-controlled and not exported.
- **Rotation is not migration.** Old pseudonyms are not mapped to new ones; history is re-ingested
  from the CI source with the new key and the old data deleted.

## References

- ICO (no date) *Pseudonymisation*, section "Hashing-based pseudonymisation". <https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/data-sharing/anonymisation/pseudonymisation/>
- UK GDPR Art. 4(5) definition of pseudonymisation. <https://www.legislation.gov.uk/eur/2016/679/article/4>
- UK GDPR Art. 25 data protection by design and by default. <https://www.legislation.gov.uk/eur/2016/679/article/25>
- UK GDPR Art. 5(1)(c) data minimisation. <https://www.legislation.gov.uk/eur/2016/679/article/5>
- UK GDPR Recital 26 (pseudonymised data remains personal data). <https://www.legislation.gov.uk/eur/2016/679/contents>
- ENISA (2019) *Pseudonymisation techniques and best practices*. <https://www.enisa.europa.eu/publications/pseudonymisation-techniques-and-best-practices>
- ENISA (2018) *Recommendations on shaping technology according to GDPR provisions: an overview on data pseudonymisation*. <https://www.enisa.europa.eu/publications/recommendations-on-shaping-technology-according-to-gdpr-provisions>
- ENISA (2021) *Data pseudonymisation: advanced techniques and use cases*. <https://www.enisa.europa.eu/publications/data-pseudonymisation-advanced-techniques-and-use-cases>
- NIST (2015) *NISTIR 8053 De-Identification of Personal Information*. <https://doi.org/10.6028/NIST.IR.8053>
- Krawczyk, H., Bellare, M. and Canetti, R. (1997) *RFC 2104 HMAC: Keyed-Hashing for Message Authentication*. <https://www.rfc-editor.org/rfc/rfc2104>
