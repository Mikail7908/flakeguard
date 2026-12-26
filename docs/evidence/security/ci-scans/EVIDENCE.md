# Evidence: CI security scans (secret scanning and dependency audit)

Threat **T9** (a vulnerable or malicious dependency enters the build) and the key-handling part of
**T5** (the pseudonym key is exposed) in the [threat model](../../../design/threat-model.md);
issue [#8](https://github.com/Mikail7908/flakeguard/issues/8). Every fake secret below was created
at runtime in a temporary folder outside the repository and deleted afterwards; none was ever
committed.

## What runs, and where

| Scanner | Version (pinned) | Where | What it checks | On a finding |
|---|---|---|---|---|
| [gitleaks](https://github.com/gitleaks/gitleaks) | 8.30.1, release binary checked against its SHA-256 | CI job `secret scan (gitleaks, full history)` on every push and pull request | Every commit reachable from the build (`fetch-depth: 0`, `--log-opts=HEAD`), not just the latest files, so a secret that was committed and later deleted is still found | Job fails |
| gitleaks via [pre-commit](https://pre-commit.com/) | pre-commit 4.7.0, local gitleaks | Developer machine, before every commit | Staged changes | Commit is refused |
| [pip-audit](https://pypi.org/project/pip-audit/) | 2.10.1 | CI job `dependency audit (pip-audit)` | `requirements-dev.txt` (which includes `requirements.txt`) and all transitive dependencies, against the PyPI advisory database | Job fails (`--strict`) |

All GitHub Actions in [`ci.yml`](../../../../.github/workflows/ci.yml) are pinned to full commit
SHAs, so a moved tag cannot change what runs (T9).

## Risk assessment (same method as the other risks)

- **Identify.** Two supply-chain style failures: a credential (an API key, or the pseudonym key from
  [mitigation 3](../../privacy/EVIDENCE.md)) committed to this public repository; or a dependency
  with a known vulnerability shipped in the pinned requirements.
- **Why relevant.** The repository is public, so anything committed is published and stays in the
  history even after it is deleted. FlakeGuard handles secrets by design (the triage redaction
  fixtures, `ANTHROPIC_API_KEY`, `FLAKEGUARD_PSEUDONYM_KEY`) and depends on about ten direct packages
  with many transitive ones.
- **Likelihood x impact** (threat model scale). T9 before: 3 x 4 = **12 High**: versions were
  pinned but never audited and nothing looked for secrets. After: 2 x 4 = **8 Medium**: known
  vulnerabilities and known secret formats now fail the build, but a zero-day or a secret in an
  unknown format would still get through, so impact is unchanged and likelihood falls by one step.
- **Mitigation.** The three scans above, failing the build on any finding, with exceptions only by
  exact file and written reason.
- **Justification.** Secret scanning over the full history, not just the working tree, matches how
  leaks actually happen (committed, then "removed"). A pre-commit hook stops the secret before it
  exists in history at all, which is the only point where it is cheap to fix; CI is the backstop
  for anyone without the hook. pip-audit is maintained by the Python Packaging Authority and reads
  the same advisory data as PyPI, so it suits a pip-pinned project better than a general container
  scanner. Both tools are free, run in under a minute in CI and need no account or token.

## Results

| File | Shows | Command |
|---|---|---|
| [01_gitleaks_full_history.png](01_gitleaks_full_history.png) / [.txt](01_gitleaks_full_history.txt) | gitleaks 8.30.1 over this branch's full history: **30 commits scanned, no leaks found** | `gitleaks git . --config .gitleaks.toml --log-opts=HEAD --redact` |
| [02_gitleaks_canary_caught.png](02_gitleaks_canary_caught.png) / [.txt](02_gitleaks_canary_caught.txt) | A fake AWS access key and a fake GitHub token, generated at runtime outside the repo: **both caught** (`aws-access-token`, `github-pat`), exit code 1, and the planted values are found **0** times in the repository | `scripts/scan_canaries.sh gitleaks` |
| [03_precommit_hook_blocks_secret.png](03_precommit_hook_blocks_secret.png) / [.txt](03_precommit_hook_blocks_secret.txt) | The hook passes on this repository; in a throwaway repo with the same hook, a commit containing a fake AWS key is **refused** (0 commits created) | `pre-commit run --all-files`; `scripts/scan_canaries.sh pre-commit` |
| [04_pip_audit_requirements.png](04_pip_audit_requirements.png) / [.txt](04_pip_audit_requirements.txt) | pip-audit 2.10.1 on the pinned requirements: **No known vulnerabilities found** | `pip-audit --requirement requirements-dev.txt --strict --desc on` |
| [05_pip_audit_canary_caught.png](05_pip_audit_canary_caught.png) / [.txt](05_pip_audit_canary_caught.txt) | A deliberately old pin (`requests==2.19.0`) in a temporary file: **37 known vulnerabilities in 3 packages** (requests, idna, urllib3), exit code 1 | `scripts/scan_canaries.sh pip-audit` |
| [06_gitleaks_pr1_exceptions.png](06_gitleaks_pr1_exceptions.png) / [.txt](06_gitleaks_pr1_exceptions.txt) | Why the two exceptions exist: on the triage branch (PR #1, 15 commits), the default rules give **8 findings, all in 2 files** of deliberately fake redaction fixtures; with this repository's config the same history gives **0** | `gitleaks git . --config <default rules or .gitleaks.toml> --log-opts=<PR #1 head>` |
| [07_actions_run.png](07_actions_run.png) / [07_actions_run_log_excerpt.txt](07_actions_run_log_excerpt.txt) | [Actions run 50550670462](https://github.com/Mikail7908/flakeguard/actions/runs/50550670462) on commit `074bcfd`: all four jobs green. gitleaks binary checksum OK, **35 commits scanned, no leaks found**; pip-audit **No known vulnerabilities found**; **30 tests passed** on Python 3.12 and 3.13 | `gh run view 50550670462 --log` |

## Findings and exceptions

- **pip-audit exceptions (1, time-limited):** the scan was clean when first added (file 04). On
  22 December 2026 an advisory was published for a package already pinned, and the next build failed,
  which is the control working as intended.

  | | |
  |---|---|
  | Advisory | CVE-2026-137940 ([GHSA-rr9w-vmjp-9cg9](https://github.com/python-pillow/Pillow/security/advisories/GHSA-rr9w-vmjp-9cg9)): Pillow up to 13.0.0, integer overflow in `ImageMath` division and modulo |
  | Why it is not exploitable here | Pillow is an indirect dependency (Streamlit and Matplotlib). A search of the project and of every installed package found `ImageMath` only inside Pillow itself |
  | Worst case | The local process crashes. No data is exposed or changed |
  | Fix available | No. It is merged upstream ([Pillow #10641](https://github.com/python-pillow/Pillow/pull/10641)) but not released; going back to 12.2.0 would bring in more known vulnerabilities |
  | Decision | Risk accepted on 26 December 2026, taking effect when the repository owner merges PR #1. Only this advisory is ignored; any other finding still fails the build |
  | Review by | **31 January 2027**, or the first Pillow release with the fix, whichever is sooner. Tracked in [issue #15](https://github.com/Mikail7908/flakeguard/issues/15) |

  Evidence: [08_pip_audit_exception.png](08_pip_audit_exception.png) / [.txt](08_pip_audit_exception.txt)
  shows the audit failing without the exception and passing with it.
- **gitleaks on this branch:** no findings.
- **gitleaks exceptions (2, both documented in [`.gitleaks.toml`](../../../../.gitleaks.toml)):**
  `tests/fixtures/LeakyConfigTest.java` and `docs/evidence/security/redaction_before_after.txt`
  from the triage work (PR #1, [issue #5](https://github.com/Mikail7908/flakeguard/issues/5)). The
  redaction tests need secret-shaped fake values, or they would prove nothing; the evidence
  transcript shows that fixture before redaction. Each exception names one file; no rule is turned
  off and no pattern is allowlisted, so a real secret anywhere else, including elsewhere in
  `tests/`, still fails the build.

## Limits

- gitleaks finds known secret formats and generic high-entropy assignments; a short, low-entropy
  password in an unusual variable will not be found. The redaction gate in the triage step and code
  review remain necessary.
- pip-audit only knows published advisories; a malicious package with no advisory, or a zero-day,
  passes. Pinned versions and SHA-pinned actions limit how such a package could arrive.
- The pre-commit hook is opt-in per developer; CI is the control that cannot be skipped.
- The run shows 4 annotations: GitHub warns that `actions/checkout` v4 and `actions/setup-python` v5
  target the deprecated Node.js 20 runtime. They still pass; moving the SHA pins to the current
  majors is a follow-up, not a security finding.

## References

- gitleaks (2026) *gitleaks* v8.30.1. <https://github.com/gitleaks/gitleaks>
- Python Packaging Authority (2026) *pip-audit* v2.10.1. <https://pypi.org/project/pip-audit/>
- OWASP (no date) *Top 10 CI/CD Security Risks* (CICD-SEC-3 Dependency Chain Abuse, CICD-SEC-6 Insufficient Credential Hygiene). <https://owasp.org/www-project-top-10-ci-cd-security-risks/>
- OWASP (2024) *LLM03:2025 Supply Chain*. <https://genai.owasp.org/llmrisk/llm032025-supply-chain/>
- GitHub (no date) *Security hardening for GitHub Actions: using third-party actions* (pin to a full-length commit SHA). <https://docs.github.com/en/actions/security-for-github-actions/security-guides/security-hardening-for-github-actions#using-third-party-actions>
- NCSC (no date) *Secure development and deployment guidance*. <https://www.ncsc.gov.uk/collection/developers-collection>
