#!/usr/bin/env python3
"""Why FlakeGuard uses a keyed HMAC rather than a plain hash of developer emails.

A dictionary attack on the SYNTHETIC sample in data/sample_ci/:
  1. plain SHA-256(email): the attacker guesses likely emails, hashes them and matches;
  2. SHA-256(salt + email) with one fixed salt: the salt sits in the (public) source code, so
     the attacker simply adds it, and the attack is unchanged;
  3. HMAC-SHA256(key, email) as in src/pseudonymise.py: the same dictionary is useless without
     the 256-bit key; with the key (key compromise, threat T5) it works, which is why the key is
     kept in a secret store apart from the data.

The attacker's dictionary is built only from public knowledge: the organisation's email format
(here dev-<first>@example.com) and a list of common first names, each with suffixes 0 to 999.

    python scripts/privacy_attack_demo.py
"""
from __future__ import annotations

import hashlib
import math
import secrets
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ingest_ci import SAMPLE, read_runs  # noqa: E402
from pseudonymise import Pseudonymiser, normalise  # noqa: E402

FIXED_SALT = "flakeguard-2026"  # what a "salted hash" in public code looks like
FIRST_NAMES = """aaron abigail adam adrian aisha alex alice amelia amir amy andrew anna arjun ben
bob caleb carl carol charlie chloe chris claire dan daniel david deepa diana dylan ed elena eli
ella emily emma erin ethan eva faith fatima femi finn fiona frank gabriel george grace hamza
hannah harry helen henry holly ian imran isaac isla jack jacob jade james jane jason jess john
jordan josh julia kai karen kate kevin laura leo liam lily lucy luke maria mark mary matt maya
mia michael mohammed molly nadia nathan nina noah olivia omar oscar paul priya rachel raj rebecca
riya rob rosie ryan sam sara sean sophie stella tom tyler uma victor will yusuf zara zoe""".split()


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def dictionary() -> list[str]:
    names = FIRST_NAMES
    return [f"dev-{n}{s}@example.com" for n in names for s in ["", *map(str, range(1000))]]


def attack(released: dict[str, str], candidates: list[str], scheme) -> tuple[dict, float]:
    start = time.perf_counter()
    table = {scheme(normalise("email", c)): c for c in candidates}
    found = {h: table[h] for h in released if h in table}
    return found, (time.perf_counter() - start) * 1000


def show(title: str, released: dict[str, str], found: dict, ms: float, n: int) -> None:
    print(f"\n== {title}")
    print(f"   dictionary: {n:,} candidate emails hashed and matched in {ms:,.0f} ms")
    print(f"   re-identified: {len(found)} of {len(released)} developers")
    for h, email in list(found.items())[:6]:
        print(f"     {h[:20]}...  ->  {email}")


def main() -> None:
    emails = sorted({r["commit_author_email"] for r in read_runs(SAMPLE)})
    candidates = dictionary()
    n = len(candidates)
    print(f"SYNTHETIC sample: {len(emails)} invented commit authors in {SAMPLE.relative_to(ROOT)}/runs.csv")
    print(f"Attacker knows the email format and {len(FIRST_NAMES)} common first names; "
          "suffixes 0-999 widen the dictionary.")

    plain = {sha256(normalise("email", e)): e for e in emails}
    found, ms = attack(plain, candidates, sha256)
    show("1. Plain SHA-256(email)   [what a naive 'anonymised' export looks like]", plain, found, ms, n)

    salted = {sha256(FIXED_SALT + normalise("email", e)): e for e in emails}
    found, ms = attack(salted, candidates, lambda c: sha256(FIXED_SALT + c))
    show(f"2. SHA-256('{FIXED_SALT}' + email)   [fixed salt, visible in public code]",
         salted, found, ms, n)

    key = secrets.token_bytes(32)  # the controller's secret, never shown or stored here
    pseudo = Pseudonymiser(key)
    keyed = {pseudo("email", e): e for e in emails}
    guesses, total_found, start = 5, 0, time.perf_counter()
    for _ in range(guesses):
        guess = Pseudonymiser(secrets.token_bytes(32))
        total_found += len(attack(keyed, candidates, lambda c, g=guess: g("email", c))[0])
    ms = (time.perf_counter() - start) * 1000
    print("\n== 3. HMAC-SHA256(secret key, email)   [FlakeGuard, src/pseudonymise.py]")
    print(f"   same dictionary x {guesses} guessed keys: {guesses * n:,} HMACs in {ms:,.0f} ms")
    print(f"   re-identified: {total_found} of {len(emails)} developers")
    rate = guesses * n / (ms / 1000)
    years = 2**256 / 2 / rate / 3.15e7
    print(f"   brute-forcing the 256-bit key, even for an insider who knows one email and its pseudonym\n"
          f"   (one HMAC per guess at {rate:,.0f}/s): about 10^{math.floor(math.log10(years))} years on average")

    found, ms = attack(keyed, candidates, lambda c: pseudo("email", c))
    print("\n== 3b. Same attack WITH the real key (insider or key leak, threat T5)")
    print(f"   re-identified: {len(found)} of {len(emails)} developers in {ms:,.0f} ms")
    print("   -> the key is the only thing standing between pseudonyms and people: keep it in a "
          "secret store,\n      apart from the CI history, and rotate it (docs/privacy/key-rotation.md).")


if __name__ == "__main__":
    main()
