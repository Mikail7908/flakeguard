# FlakeGuard threat model

Scope: the v2 design. Method: STRIDE applied to each element of the level 1 data-flow diagram (Shostack, 2014; Microsoft), with LLM-specific threats mapped to the OWASP Top 10 for LLM Applications 2025.

![Data-flow diagram, level 1](images/dfd-level1.png)

## Method

STRIDE-per-element considers only the categories that apply to each kind of element:

| Element type | S | T | R | I | D | E |
|---|---|---|---|---|---|---|
| External entity (E1 to E3) | yes | | yes | | | |
| Process (P1 to P6) | yes | yes | yes | yes | yes | yes |
| Data store (D1 to D4) | | yes | if it is a log | yes | yes | |
| Data flow (F1 to F16) | | yes | | yes | yes | |

S spoofing, T tampering, R repudiation, I information disclosure, D denial of service, E elevation of privilege.

**Scoring.** Likelihood (1 rare to 5 almost certain) multiplied by impact (1 negligible to 5 severe), before mitigation. 15 to 25 Critical, 10 to 14 High, 5 to 9 Medium, 1 to 4 Low. The scores are the author's judgement for a single-organisation self-hosted deployment.

**Status.** *Designed*: in the v2 design, not yet built. *In progress*: being built, with the linked issue holding the evidence. *Mitigated*: built and evidenced. *Accepted*: residual risk knowingly carried.

## Priority risks

| | Risk | Likelihood x impact | Why it matters here | Mitigation | Evidence that it works |
|---|---|---|---|---|---|
| **T1** | Proprietary code or secrets leak to a language model | 4 x 5 = **20** (Critical) | Test code often carries fixtures, tokens and connection strings, and v1 sent it to a third party | Redaction gate before every prompt; local model by default | Fake-secret fixture, automated test on the outgoing prompt |
| **T2** | Prompt injection through test code or comments | 4 x 4 = **16** (Critical) | Anyone who can commit a test can write text the model reads | Source passed as delimited data; strict output validation; no auto-apply | Hostile fixture run against the real model, validator tests |
| **T3** | Developer personal data exposed through CI history | 4 x 4 = **16** (Critical) | History links names and emails to failures, inviting performance monitoring | Keyed-hash pseudonymisation at ingestion; identities not used as features | Automated test that no identity survives ingestion |

No single control is complete: pattern-based redaction misses unfamiliar secret formats, injection cannot be fully prevented by instructions to the model, and pseudonymised data remains personal data.

## Threat register

| ID | STRIDE | Threat | Element | L | I | Score | Mitigation | Status |
|---|---|---|---|---|---|---|---|---|
| T1 | I | Secrets, code or personal data in a prompt reach a model or its logs (OWASP LLM02) | P3, F7 | 4 | 5 | 20 | Redaction gate; local model; prompts not logged in raw form | Mitigated, residual 2 x 3 = 6 ([#5](https://github.com/Mikail7908/flakeguard/issues/5), [evidence](../evidence/security/EVIDENCE.md)) |
| T2 | T, E | Instructions hidden in test code steer the model (OWASP LLM01) | P4, F7 | 4 | 4 | 16 | Delimited data; system prompt; schema, length and content validation; input injection signals force review | Mitigated, residual 4 x 2 = 8 ([#6](https://github.com/Mikail7908/flakeguard/issues/6), [evidence](../evidence/security/EVIDENCE.md)) |
| T3 | I | Developer identities in CI history are stored or displayed | F1, P1, D1 | 4 | 4 | 16 | Pseudonymise at ingestion; data minimisation; no per-developer view | Mitigated ([#7](https://github.com/Mikail7908/flakeguard/issues/7), [evidence](../evidence/privacy/EVIDENCE.md)) |
| T4 | E | Model output is executed or applied as trusted content (OWASP LLM05, LLM06) | P5, F10 | 3 | 5 | 15 | No tool use or write access; URLs and commands rejected; fixes never applied automatically | Mitigated ([#6](https://github.com/Mikail7908/flakeguard/issues/6), [evidence](../evidence/security/EVIDENCE.md)) |
| T5 | I | The pseudonym key is exposed, allowing identities to be re-linked | D4 | 2 | 4 | 8 | Key kept in a secret store, apart from D1; rotated; never committed | Mitigated ([#7](https://github.com/Mikail7908/flakeguard/issues/7), [evidence](../evidence/privacy/EVIDENCE.md)) |
| T6 | S | A false CI runner submits fabricated test history | E1, F1 | 2 | 4 | 8 | Authenticate runners; accept data only from the organisation's pipeline | Designed |
| T7 | T | History or labels are altered to hide or fake flakiness (training data poisoning, OWASP LLM04 by analogy) | D1, F3 | 2 | 4 | 8 | Restricted write access; dataset hash recorded with each model | Designed |
| T8 | T | A tampered or substituted model file is loaded | D2, F8, E3 | 2 | 5 | 10 | Models from named sources with recorded digests; never load untrusted `joblib` files (OWASP LLM03) | Designed |
| T9 | T | A vulnerable or malicious dependency enters the build | P1 to P6 | 3 | 4 | 12 | Pinned versions; dependency audit and secret scan in CI | Mitigated ([#8](https://github.com/Mikail7908/flakeguard/issues/8), [evidence](../evidence/security/ci-scans/EVIDENCE.md)) |
| T10 | I | The dashboard is reachable by people who should not see code or results | P6, F12 | 3 | 4 | 12 | Bind to localhost in the proof of concept; single sign-on before shared use | Designed |
| T11 | I | The local model endpoint is exposed to the network | TB3, F7, F9 | 2 | 4 | 8 | Keep Ollama on its default loopback address ([Ollama FAQ](https://docs.ollama.com/faq)); triage refuses non-loopback hosts in code | Mitigated ([#4](https://github.com/Mikail7908/flakeguard/issues/4)) |
| T12 | D | Very large or numerous test files exhaust the local model (OWASP LLM10) | P4 | 3 | 2 | 6 | Cap input size and output tokens; request timeout; triage flagged tests only | Mitigated ([#4](https://github.com/Mikail7908/flakeguard/issues/4)) |
| T13 | T | A plausible but wrong cause or fix is accepted (OWASP LLM09) | P6, E2 | 4 | 3 | 12 | Show confidence and evidence; label as suggestion; human review | In progress ([#6](https://github.com/Mikail7908/flakeguard/issues/6)) |
| T14 | R | A quarantine decision cannot be traced to who made it | E2, F13 | 3 | 3 | 9 | Record decision, pseudonymous reviewer and time | Designed |
| T15 | R | No record of which model and inputs produced a result | P5, D3 | 3 | 2 | 6 | Store model name, version and redaction and validation status with each result | Mitigated ([#4](https://github.com/Mikail7908/flakeguard/issues/4)) |
| T16 | S | A user is impersonated to approve a quarantine | E2 | 2 | 3 | 6 | Single sign-on and roles before shared use | Designed |
| T17 | D | Ingestion or scoring fails and stale scores are trusted | P1, P2, D2 | 2 | 2 | 4 | Show the data date; fail visibly | Accepted |

A false "safe" or "flaky" verdict from the classifier is a model quality risk rather than a STRIDE threat; it is handled by NFR-1, NFR-2 and the rule that quarantined tests keep running.

## References

- Shostack, A. (2014) *Threat Modeling: Designing for Security*. Indianapolis: Wiley. Book (not free); publisher-independent companion page: <https://shostack.org/books/threat-modeling-book>
- Microsoft (no date) *Microsoft Threat Modeling Tool threats* (STRIDE model). Free: <https://learn.microsoft.com/en-us/azure/security/develop/threat-modeling-tool-threats>
- OWASP (no date) *Threat Modeling Cheat Sheet*. Free: <https://cheatsheetseries.owasp.org/cheatsheets/Threat_Modeling_Cheat_Sheet.html>
- OWASP (2024) *Top 10 for LLM Applications 2025*. Free: <https://genai.owasp.org/resource/owasp-top-10-for-llm-applications-2025/>
  - [LLM01 Prompt Injection](https://genai.owasp.org/llmrisk/llm01-prompt-injection/)
  - [LLM02 Sensitive Information Disclosure](https://genai.owasp.org/llmrisk/llm022025-sensitive-information-disclosure/)
  - [LLM03 Supply Chain](https://genai.owasp.org/llmrisk/llm032025-supply-chain/)
  - [LLM04 Data and Model Poisoning](https://genai.owasp.org/llmrisk/llm042025-data-and-model-poisoning/)
  - [LLM05 Improper Output Handling](https://genai.owasp.org/llmrisk/llm052025-improper-output-handling/)
  - [LLM06 Excessive Agency](https://genai.owasp.org/llmrisk/llm062025-excessive-agency/)
  - [LLM09 Misinformation](https://genai.owasp.org/llmrisk/llm092025-misinformation/)
  - [LLM10 Unbounded Consumption](https://genai.owasp.org/llmrisk/llm102025-unbounded-consumption/)
- ICO (no date) *Pseudonymisation*. Free: <https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/data-sharing/anonymisation/pseudonymisation/>
