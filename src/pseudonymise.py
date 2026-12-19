"""Keyed pseudonymisation of developer identities (FR-10, NFR-4; threats T3 and T5).

A pseudonym is HMAC-SHA256(key, "<kind>:<normalised value>"), truncated to 64 bits:

* deterministic, so the same developer gets the same pseudonym and history can still be linked;
* keyed, so nobody without the key can recompute it from a list of likely emails (a plain or
  publicly salted SHA-256 can be reversed that way: see scripts/privacy_attack_demo.py);
* domain-separated by ``kind`` so an email and a commit hash never share a pseudonym space.

The key is a secret held apart from the data (ICO: "additional information kept separately").
It comes from the environment variable FLAKEGUARD_PSEUDONYM_KEY or a git-ignored ``.env`` file,
and there is no default: without a valid key ingestion stops (fails closed).

    python src/pseudonymise.py --new-key      # print a fresh 256-bit key for your secret store
"""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import sys
from pathlib import Path

ENV_VAR = "FLAKEGUARD_PSEUDONYM_KEY"
ROOT = Path(__file__).resolve().parents[1]
MIN_KEY_BYTES = 32
PSEUDONYM_HEX = 16  # 64 bits: collisions are negligible for any realistic number of developers
PREFIX = {"email": "dev_", "user": "usr_", "commit": "c_"}
PLACEHOLDER = "replace-with-output-of-python-src-pseudonymise.py---new-key"


class PseudonymKeyError(RuntimeError):
    """Raised when no usable key is configured. Messages never include the key."""


def _read_dotenv(path: Path) -> str | None:
    if not path.is_file():
        return None
    for line in path.read_text().splitlines():
        name, sep, value = line.strip().partition("=")
        if sep and name.strip() == ENV_VAR:
            return value.strip().strip("'\"")
    return None


def load_key(env: dict | None = None, dotenv: Path | None = None) -> bytes:
    """Return the key from the environment, else from ``dotenv`` (default: the repo's .env).
    Raise PseudonymKeyError if there is no usable key."""
    env = os.environ if env is None else env
    raw = env.get(ENV_VAR) or _read_dotenv(dotenv or ROOT / ".env")
    if not raw:
        raise PseudonymKeyError(
            f"{ENV_VAR} is not set. Refusing to ingest CI history without a pseudonymisation key. "
            "Generate one with `python src/pseudonymise.py --new-key` and keep it in a secret store "
            "or a git-ignored .env file.")
    if raw == PLACEHOLDER:
        raise PseudonymKeyError(f"{ENV_VAR} still holds the placeholder from .env.example.")
    try:
        key = bytes.fromhex(raw)
    except ValueError:
        raise PseudonymKeyError(f"{ENV_VAR} must be hex (64+ characters).") from None
    if len(key) < MIN_KEY_BYTES:
        raise PseudonymKeyError(f"{ENV_VAR} must be at least {MIN_KEY_BYTES} bytes "
                                f"({2 * MIN_KEY_BYTES} hex characters).")
    return key


def normalise(kind: str, value: str) -> str:
    value = value.strip()
    return value.lower() if kind in ("email", "user") else value


class Pseudonymiser:
    def __init__(self, key: bytes):
        if len(key) < MIN_KEY_BYTES:
            raise PseudonymKeyError(f"key must be at least {MIN_KEY_BYTES} bytes")
        self._key = key
        # A public fingerprint of the key, stored with the data so pseudonyms made with
        # different keys are never mixed. It does not help recover the key.
        self.key_id = hmac.new(key, b"flakeguard:key-id", hashlib.sha256).hexdigest()[:8]

    def __repr__(self) -> str:  # never show the key in logs or tracebacks
        return f"Pseudonymiser(key_id={self.key_id})"

    def __call__(self, kind: str, value: str) -> str:
        if kind not in PREFIX:
            raise ValueError(f"unknown identifier kind: {kind}")
        msg = f"{kind}:{normalise(kind, value)}".encode()
        return PREFIX[kind] + hmac.new(self._key, msg, hashlib.sha256).hexdigest()[:PSEUDONYM_HEX]


def new_key() -> str:
    return secrets.token_hex(MIN_KEY_BYTES)


if __name__ == "__main__":
    if sys.argv[1:] == ["--new-key"]:
        print(new_key())
    else:
        print(__doc__)
