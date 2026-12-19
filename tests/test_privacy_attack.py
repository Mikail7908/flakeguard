"""The dictionary attack in scripts/privacy_attack_demo.py: plain hashes fall, HMAC pseudonyms hold."""
import importlib.util
import secrets
from pathlib import Path

from pseudonymise import Pseudonymiser

spec = importlib.util.spec_from_file_location(
    "privacy_attack_demo", Path(__file__).resolve().parents[1] / "scripts" / "privacy_attack_demo.py")
demo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(demo)

EMAILS = sorted({r["commit_author_email"] for r in demo.read_runs(demo.SAMPLE)})
CANDIDATES = [f"dev-{n}@example.com" for n in demo.FIRST_NAMES]  # small and fast


def test_plain_and_fixed_salt_hashes_are_reversed():
    plain = {demo.sha256(e): e for e in EMAILS}
    salted = {demo.sha256(demo.FIXED_SALT + e): e for e in EMAILS}
    assert len(demo.attack(plain, CANDIDATES, demo.sha256)[0]) == len(EMAILS)
    assert len(demo.attack(salted, CANDIDATES, lambda c: demo.sha256(demo.FIXED_SALT + c))[0]) == len(EMAILS)


def test_hmac_pseudonyms_resist_the_same_attack_without_the_key():
    real = Pseudonymiser(secrets.token_bytes(32))
    keyed = {real("email", e): e for e in EMAILS}
    wrong = Pseudonymiser(secrets.token_bytes(32))
    assert demo.attack(keyed, CANDIDATES, lambda c: wrong("email", c))[0] == {}
    # and with the key it works, which is why the key is the asset to protect (T5)
    assert len(demo.attack(keyed, CANDIDATES, lambda c: real("email", c))[0]) == len(EMAILS)
