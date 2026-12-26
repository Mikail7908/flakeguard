# ADR: Redact secrets and personal data before any prompt is built

- **Status:** Accepted
- **Date:** 2026-12-19
- **Risk addressed:** OWASP LLM02:2025 Sensitive Information Disclosure

## Context

Test files routinely contain credentials (fixture database URLs with passwords, API tokens, keys copied from a developer's environment) and personal data (real email addresses or names in test data, internal IP addresses). FlakeGuard sends test code to an LLM. If that LLM is a third-party API, those values leave the organisation, can be logged or retained by the provider, and may appear in model output (PR comments) where more people see them. Under UK GDPR, sending personal data to a processor needs a lawful basis and data minimisation (Art. 5(1)(c)).

Running the model locally (separate ADR) removes the third party, but not the second path: model output is posted where colleagues read it, and the cached triage JSON is committed. So redaction is needed even with a local model.

## Options considered

| Option | For | Against |
|---|---|---|
| No redaction, rely on the local model | Simple | Secrets still reach outputs, logs and PR comments; no protection if the frontier path is enabled |
| `detect-secrets` (Yelp) library | Mature plugin set, entropy detectors | Built to *report* findings in files, not to rewrite text; extra dependency; does not cover emails or IP addresses |
| Presidio (Microsoft) | Strong PII coverage | Heavy (spaCy models, hundreds of MB): unsuitable for an 8 GB laptop and fast CI |
| **Own regex rules adapted from gitleaks / detect-secrets + entropy check (chosen)** | No dependency; one small auditable file; covers secrets *and* personal data; deterministic and fast | Must be maintained; regexes miss unusual formats |

## Decision

`src/redact.py` runs on every test file before `guard.build_prompt` is called, for every backend:

- **Specific patterns** (from gitleaks' default rules and detect-secrets plugins): private-key blocks, connection strings with credentials (`scheme://user:pass@host`, JDBC `password=`), AWS key ids, GitHub / Slack / Stripe / Google / Anthropic-or-OpenAI key formats, JWTs, `Bearer` tokens.
- **Personal data:** email addresses, IPv4 and IPv6 addresses.
- **Named secrets:** string literals assigned to names containing `password`, `secret`, `token`, `apiKey`, `credential`, ... (the name is kept, the value replaced).
- **Unknown formats:** a Shannon-entropy check (> 4.0 bits/char, 20+ chars) on string literals, as detect-secrets does, catches random-looking keys with no known prefix.
- Values become **typed, numbered placeholders** (`[REDACTED_EMAIL_1]`). The same value always maps to the same placeholder. The model still sees that a credential or address was there, which matters for root causes such as "depends on a real database"; the system prompt tells it not to guess them. This is pseudonymisation in the ICO's sense: the mapping is never stored or sent.
- The triage output stores **only the redacted source**, so committed results and the dashboard never hold the original values.

## Consequences

- Evidence: `tests/test_redact.py` plants 12 fake sensitive strings in `tests/fixtures/LeakyConfigTest.java` and asserts none appear in what is sent to the model; the four real examples come through unchanged (no over-redaction of ordinary tests). See `docs/evidence/security/`.
- **False positives are accepted on purpose:** e.g. `tokenCount = "12345"` is redacted because the name contains `token`. Over-redaction costs a little context; under-redaction leaks a secret. Fail safe.
- **Residual risk:** regexes cannot recognise every secret (e.g. a short custom password in a variable called `x`) or personal data such as names in free text. Mitigated further by the local-model default and by human review of every suggestion. Organisations should still run a secret scanner (gitleaks) in CI, which is the right place to *remove* secrets from code.

## References

- OWASP Top 10 for LLM Applications 2025, LLM02:2025 Sensitive Information Disclosure: https://genai.owasp.org/llmrisk/llm022025-sensitive-information-disclosure/
- gitleaks default rules: https://github.com/gitleaks/gitleaks/blob/master/config/gitleaks.toml
- Yelp detect-secrets (plugins, entropy thresholds): https://github.com/Yelp/detect-secrets
- ICO, *Pseudonymisation* (UK GDPR guidance): https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/data-sharing/anonymisation/pseudonymisation/
- UK GDPR Article 5(1)(c), data minimisation: https://www.legislation.gov.uk/eur/2016/679/article/5
