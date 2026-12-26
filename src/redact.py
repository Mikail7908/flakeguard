"""Mitigation 1 (OWASP LLM02:2025 Sensitive Information Disclosure): redact before prompting.

Every prompt FlakeGuard builds goes through `redact()` first, whichever model is used.
Secrets, credentials and personal data in test code are replaced with typed placeholders
(e.g. ``[REDACTED_EMAIL_1]``) so the model still sees *that* a value was there, which is
often relevant to the root cause, but never the value itself.

Patterns are adapted from well-known open-source secret scanners (gitleaks default rules,
Yelp detect-secrets plugins) plus a Shannon-entropy check for long random-looking string
literals, which catches keys that have no recognisable prefix.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field

# Order matters: multi-line and most specific patterns run first, so a private key block is
# removed whole before the entropy check or the password rule can match fragments of it.
PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("PRIVATE_KEY", re.compile(
        r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?(?:-----END [A-Z0-9 ]*PRIVATE KEY-----|$)", re.S)),
    # scheme://user:password@host  (JDBC, Postgres, MySQL, MongoDB, Redis, AMQP, HTTP basic auth)
    ("CONNECTION_STRING", re.compile(
        r"\b(?:jdbc:)?[a-z][a-z0-9+.\-]*://[^\s:/@\"'`]+:[^\s@\"'`]+@[^\s\"'`]+", re.I)),
    # JDBC-style credentials in the query string: ...?user=admin&password=hunter2
    ("CONNECTION_STRING", re.compile(r"\bjdbc:[^\s\"'`]*(?:password|pwd)=[^\s\"'`]+", re.I)),
    ("AWS_ACCESS_KEY", re.compile(r"\b(?:AKIA|ASIA|ABIA|ACCA)[0-9A-Z]{16}\b")),
    ("GITHUB_TOKEN", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{60,})\b")),
    ("SLACK_TOKEN", re.compile(r"\bxox[abposr]-[A-Za-z0-9-]{10,}\b")),
    ("STRIPE_KEY", re.compile(r"\b(?:sk|rk|pk)_(?:live|test)_[A-Za-z0-9]{16,}\b")),
    ("GOOGLE_API_KEY", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b")),
    ("ANTHROPIC_OR_OPENAI_KEY", re.compile(r"\bsk-(?:ant-|proj-)?[A-Za-z0-9_\-]{20,}\b")),
    ("JWT", re.compile(r"\beyJ[A-Za-z0-9_\-]{8,}\.eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\b")),
    ("BEARER_TOKEN", re.compile(r"(?<=Bearer )[A-Za-z0-9_\-.=+/]{16,}")),
    ("EMAIL", re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")),
    ("IP_ADDRESS", re.compile(
        r"\b(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)\b")),
    ("IP_ADDRESS", re.compile(r"\b(?:[0-9a-f]{1,4}:){7}[0-9a-f]{1,4}\b", re.I)),
]

# password = "..." / apiKey: '...' / .setSecret("...") : redact the string literal, keep the name.
SECRET_ASSIGNMENT = re.compile(
    r"(?P<name>(?<![A-Za-z0-9_])(?:[A-Za-z_][A-Za-z0-9_.]*?)?(?:password|passwd|pwd|secret|token|api_?key|apikey|"
    r"access_?key|private_?key|credential|auth)[A-Za-z0-9_]*)"
    r"(?P<sep>\s*(?:=|:|\(|,)\s*)(?P<q>[\"'])(?P<value>[^\"'\n]{4,})(?P=q)",
    re.I,
)

STRING_LITERAL = re.compile(r"(?P<q>[\"'])(?P<value>[A-Za-z0-9+/=_\-]{20,})(?P=q)")
ENTROPY_THRESHOLD = 4.0  # bits per char; detect-secrets uses 4.5 for base64, 3.0 for hex


def shannon_entropy(s: str) -> float:
    counts = Counter(s)
    return -sum(c / len(s) * math.log2(c / len(s)) for c in counts.values())


@dataclass
class Redaction:
    text: str
    counts: dict[str, int] = field(default_factory=dict)

    @property
    def total(self) -> int:
        return sum(self.counts.values())

    def summary(self) -> str:
        if not self.total:
            return "nothing to redact"
        return ", ".join(f"{n} {kind.lower().replace('_', ' ')}" for kind, n in sorted(self.counts.items()))


def redact(text: str) -> Redaction:
    """Return `text` with secrets and personal data replaced by numbered placeholders.

    The same value always maps to the same placeholder, so the model can still reason about
    repeated use (e.g. one email asserted twice) without seeing it.
    """
    seen: dict[tuple[str, str], str] = {}
    counts: Counter[str] = Counter()

    def placeholder(kind: str, value: str) -> str:
        key = (kind, value)
        if key not in seen:
            counts[kind] += 1
            seen[key] = f"[REDACTED_{kind}_{counts[kind]}]"
        return seen[key]

    for kind, pattern in PATTERNS:
        text = pattern.sub(lambda m, k=kind: placeholder(k, m.group(0)), text)

    def _assignment(m: re.Match[str]) -> str:
        if m.group("value").startswith("[REDACTED_"):
            return m.group(0)
        return f"{m.group('name')}{m.group('sep')}{m.group('q')}{placeholder('SECRET', m.group('value'))}{m.group('q')}"

    text = SECRET_ASSIGNMENT.sub(_assignment, text)

    def _entropy(m: re.Match[str]) -> str:
        value = m.group("value")
        if value.startswith("REDACTED_") or shannon_entropy(value) < ENTROPY_THRESHOLD:
            return m.group(0)
        return f"{m.group('q')}{placeholder('HIGH_ENTROPY_STRING', value)}{m.group('q')}"

    text = STRING_LITERAL.sub(_entropy, text)
    return Redaction(text=text, counts=dict(counts))
