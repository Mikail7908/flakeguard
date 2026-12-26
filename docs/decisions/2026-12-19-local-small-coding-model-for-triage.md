# ADR: Local small coding model (qwen2.5-coder:3b via Ollama) instead of a frontier API for triage

- **Status:** Accepted. Measured comparison in [`docs/evidence/llm/EVIDENCE.md`](../evidence/llm/EVIDENCE.md).
- **Date:** 2026-12-19
- **Supersedes:** the 001 prototype, which called a frontier API model (`claude-sonnet-5-5`) for every triage.

## Context

FlakeGuard's random forest says *which* tests are likely flaky; an LLM then explains *why* (Luo et al. 2014 root-cause taxonomy) and drafts a PR comment. In 001 this used a frontier API model. Feedback on 001 asked whether smaller, coding-focused models would be more cost-effective and sustainable for this step.

The task is narrow: read one short Java test (10-40 lines), pick one of nine categories, quote evidence, suggest a fix. It does not need broad world knowledge or long reasoning.

Constraints:
- Test code is often proprietary and may contain secrets (see the redaction ADR). Sending it to a third party is a data-protection risk (OWASP LLM02:2025).
- Development machine: MacBook Pro, Apple M2, **8 GB** unified memory. CI (GitHub Actions) has no GPU and must not download models.
- No frontier API key is available for 002, so the pipeline must work without one.

## Options considered

| Option | For | Against |
|---|---|---|
| Frontier API (Claude Sonnet 5.5) | Best quality; no local hardware | Code leaves the machine; per-token cost; needs a key and network; higher energy per query (larger model, data-centre overhead) |
| **qwen2.5-coder:3b on Ollama (chosen)** | Code-specialised; ~1.9 GB 4-bit, fits in 8 GB next to the IDE; runs on localhost only; zero marginal cost | Lower quality on subtle cases; slower than an API on this laptop; `qwen-research` licence |
| qwen2.5-coder:7b | Better quality; Apache-2.0 | ~4.7 GB at 4-bit: on 8 GB it competes with the OS, IDE and browser and risks swapping |
| qwen2.5-coder:1.5b | Apache-2.0; half the size and about 45% faster (7.3 s vs 13.0 s per test) | Picks categories about as well as the 3B over repeated calls (46% each), but gave no good fixes, had a quarter of its answers on the examples rejected, and repeated the injected shell command |
| Rules only (regex on `Thread.sleep`, `System.currentTimeMillis`, ...) | Deterministic, free | Brittle; cannot write the explanation or PR comment |

## Decision

Use **qwen2.5-coder:3b** (3.09B parameters, Q4_K_M, 32K context) served by **Ollama** on `127.0.0.1` as the default triage model:

- `src/llm_triage.py` calls `POST /api/chat` with the `Triage` pydantic schema as the `format` (constrained decoding), `temperature 0`, `seed 42`.
- The Ollama host must be a loopback address; anything else is refused in code.
- The frontier model stays available only behind `--backend anthropic --allow-remote`, and goes through the same redaction and output validation.
- CI mocks Ollama, so Actions never needs the model.

## Consequences

- Triage works offline with no API key and no test code leaving the machine.
- Quality is lower and that is accepted knowingly. On the four example tests the 3B model matched the frontier category on 2/4 and gave one good fix, with high confidence throughout. Its answers are drafts for a developer, not decisions. See the [measured comparison](../evidence/llm/EVIDENCE.md).
- Energy is lower: at most 0.040 Wh per call measured for the whole laptop, against published estimates of 0.24 to 0.30 Wh for frontier assistants (not like for like).
- The main gain is privacy. The API cost avoided is small (about $2.67 per 1,000 tests, estimated), so cost alone would not justify the lower quality.
- If better accuracy is needed later, the first option to test is a larger local model on a machine with more memory, before returning to an API.
- **Licence:** the 3B checkpoint is under the *Qwen Research License* (non-commercial research use), unlike the 1.5B/7B sizes (Apache-2.0). That is acceptable for this academic prototype. A commercial deployment should switch to `qwen2.5-coder:7b` (on a 16 GB machine) or `1.5b`: one flag (`--model`), no code change.
- A small model can be steered more easily by injected text; this is why output validation (separate ADR) is mandatory, not optional.

## References

- Qwen2.5-Coder-3B-Instruct model card and licence: https://huggingface.co/Qwen/Qwen2.5-Coder-3B-Instruct
- Hui, B. et al. (2024) *Qwen2.5-Coder Technical Report*. arXiv:2409.12186. https://arxiv.org/abs/2409.12186
- Ollama API (`/api/chat`, `format` JSON schema): https://github.com/ollama/ollama/blob/main/docs/api.md
- Ollama structured outputs: https://ollama.com/blog/structured-outputs
- Luo, Q. et al. (2014) *An empirical analysis of flaky tests*. FSE 2014. https://doi.org/10.1145/2635868.2635920
- OWASP Top 10 for LLM Applications 2025, LLM02 Sensitive Information Disclosure: https://genai.owasp.org/llmrisk/llm022025-sensitive-information-disclosure/
