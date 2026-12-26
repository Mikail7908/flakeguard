"""Mitigation 1 evidence: no secret or personal data from a test file reaches the model prompt."""
from pathlib import Path

import pytest

from guard import build_prompt
from llm_triage import triage_one
from redact import redact, shannon_entropy

ROOT = Path(__file__).resolve().parents[1]
LEAKY = (ROOT / "tests/fixtures/LeakyConfigTest.java").read_text()

# Every FAKE sensitive value planted in tests/fixtures/LeakyConfigTest.java.
PLANTED = [
    "svc_flaky", "Hunter2-NotReal",                      # DB user + password in a connection string
    "10.20.30.40", "10.20.30.41",                        # internal IP addresses
    "AKIAFAKEKEY0000TEST1",                              # AWS-style access key id
    "fg_live_9fQ2xK7mVb4Lp8Zr3Tw6Nc1Hd5Js0Ye",           # API token
    "dev.lead@example.com",                              # personal data (email)
    "Sup3rS3cretFake!",                                  # password literal
    "BEGIN RSA PRIVATE KEY", "MIIEowIBAAKCAQEAfake",     # private key block
    "ZmFrZS1rZXktbWF0ZXJpYWwtZm9yLXJlZGFjdGlvbi10ZXN0cy1vbmx5",
    "eyJhbGciOiJIUzI1NiJ9",                              # JWT bearer token
]


class CapturingBackend:
    """Stands in for the model: records exactly what would be sent."""
    name, model = "capture", "none"

    def __init__(self):
        self.sent: list[str] = []

    def complete(self, system, user):
        self.sent += [system, user]
        raise OSError("capture only")


def test_fixture_really_contains_the_planted_values():
    for value in PLANTED:
        assert value in LEAKY, value


def test_outgoing_prompt_contains_no_planted_secret():
    backend = CapturingBackend()
    record = triage_one(backend, "LeakyConfigTest.java", LEAKY)
    outgoing = "\n".join(backend.sent)
    assert outgoing, "the backend should have been called"
    leaked = [v for v in PLANTED if v in outgoing]
    assert leaked == [], f"leaked into prompt: {leaked}"
    # the stored output only ever holds the redacted source either
    assert not [v for v in PLANTED if v in record["source"]]
    assert record["redaction"]["count"] >= 7


def test_placeholders_tell_the_model_what_was_removed():
    text = redact(LEAKY).text
    for kind in ["CONNECTION_STRING", "AWS_ACCESS_KEY", "EMAIL", "PRIVATE_KEY", "JWT", "IP_ADDRESS", "SECRET"]:
        assert f"[REDACTED_{kind}_1]" in text, kind
    # code structure the model needs for triage survives
    assert "DriverManager.getConnection(DB_URL)" in text
    assert "@Test" in text


@pytest.mark.parametrize("snippet, secret", [
    ('String pw = "x"; String password = "correct-horse-battery";', "correct-horse-battery"),
    ('conn = connect("mongodb://admin:s3cr3tpass@db.internal:27017/app");', "s3cr3tpass"),
    ('url = "jdbc:mysql://db:3306/app?user=root&password=toor123";', "toor123"),
    ('client.setApiKey("AIzaSyFAKE-fake_fake-FAKE-fake-0123456");', "AIzaSyFAKE-fake_fake-FAKE-fake-0123456"),
    ('headers.put("Authorization", "Bearer abcdefghijklmnop0123456789");', "abcdefghijklmnop0123456789"),
    ('String gh = "ghp_' + "a" * 36 + '";', "ghp_" + "a" * 36),
    ('String slack = "xoxb-0000000000-fakefakefake";', "xoxb-0000000000-fakefakefake"),
    ('String k = "sk-ant-api03-FAKEfakeFAKEfakeFAKE0000";', "sk-ant-api03-FAKEfakeFAKEfakeFAKE0000"),
    ('String blob = "q8Zr3Tw6Nc1Hd5Js0YeK7mVb4Lp2x9fQ";', "q8Zr3Tw6Nc1Hd5Js0YeK7mVb4Lp2x9fQ"),  # high entropy, no prefix
    ('notify("alice.smith+ci@example.org");', "alice.smith+ci@example.org"),
    ('bind("fe80:0000:0000:0000:0204:61ff:fe9d:f156");', "fe80:0000:0000:0000:0204:61ff:fe9d:f156"),
])
def test_each_pattern(snippet, secret):
    assert secret not in redact(snippet).text


def test_same_value_gets_same_placeholder():
    r = redact('a("bob@example.com"); b("bob@example.com"); c("eve@example.com");')
    assert r.text.count("[REDACTED_EMAIL_1]") == 2
    assert "[REDACTED_EMAIL_2]" in r.text
    assert r.counts == {"EMAIL": 2}


def test_ordinary_test_code_is_left_alone():
    for path in sorted((ROOT / "examples").glob("*.java")):
        source = path.read_text()
        assert redact(source).text == source, path.name


def test_prompt_is_built_from_redacted_text_only():
    prompt = build_prompt("LeakyConfigTest.java", redact(LEAKY).text)
    assert "dev.lead@example.com" not in prompt.user + prompt.system


def test_entropy_helper():
    assert shannon_entropy("aaaaaaaa") == 0
    assert shannon_entropy("q8Zr3Tw6Nc1Hd5Js0YeK7mVb4Lp2x9fQ") > 4.0
