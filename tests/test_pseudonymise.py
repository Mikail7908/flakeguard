"""Keyed pseudonyms: deterministic, keyed, and no ingestion without a valid key (FR-10, T5)."""
import pytest

from pseudonymise import ENV_VAR, PLACEHOLDER, Pseudonymiser, PseudonymKeyError, load_key

KEY = bytes(range(32))         # test-only keys, built at runtime
OTHER_KEY = bytes(range(1, 33))


def test_same_input_same_pseudonym():
    p = Pseudonymiser(KEY)
    assert p("email", "dev-alice@example.com") == p("email", "dev-alice@example.com")
    assert p("email", " Dev-Alice@Example.COM ") == p("email", "dev-alice@example.com")


def test_different_people_different_pseudonyms():
    p = Pseudonymiser(KEY)
    assert p("email", "dev-alice@example.com") != p("email", "dev-bob@example.com")


def test_pseudonym_depends_on_key():
    assert Pseudonymiser(KEY)("email", "dev-alice@example.com") != \
        Pseudonymiser(OTHER_KEY)("email", "dev-alice@example.com")


def test_kinds_are_domain_separated():
    p = Pseudonymiser(KEY)
    assert p("email", "x")[4:] != p("user", "x")[4:]


def test_pseudonym_shape_and_no_identity():
    value = Pseudonymiser(KEY)("email", "dev-alice@example.com")
    assert value.startswith("dev_") and len(value) == 4 + 16
    assert "alice" not in value


def test_key_never_shown():
    p = Pseudonymiser(KEY)
    assert KEY.hex() not in repr(p) and KEY.hex() not in str(vars(p).get("key_id"))


@pytest.mark.parametrize("value", [None, "", PLACEHOLDER, "not-hex", "ab" * 16])
def test_fails_closed_without_a_usable_key(value, tmp_path):
    env = {} if value is None else {ENV_VAR: value}
    with pytest.raises(PseudonymKeyError) as err:
        load_key(env=env, dotenv=tmp_path / ".env")
    if value:
        assert value not in str(err.value) or value == PLACEHOLDER


def test_key_from_env_and_dotenv(tmp_path):
    assert load_key(env={ENV_VAR: KEY.hex()}, dotenv=tmp_path / ".env") == KEY
    (tmp_path / ".env").write_text(f"OTHER=1\n{ENV_VAR}={OTHER_KEY.hex()}\n")
    assert load_key(env={}, dotenv=tmp_path / ".env") == OTHER_KEY
