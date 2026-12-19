"""Ingest CI run history, pseudonymise it at the door, and derive per-test history features.

Input (as a CI system exports it, see data/sample_ci/README.md):
  runs.csv            one row per run: run_id, started_at, commit_sha, branch,
                      commit_author_name, commit_author_email, triggered_by, junit_file
  junit/<run>.xml     JUnit-style results for that run

Output:
  outputs/ci_history.csv       D1, minimised and pseudonymised, one row per test per run.
                               Still personal data (ICO), so it is git-ignored.
  outputs/ci_features.csv      one row per test, counts and rates only: no identity or pseudonym.
                               This is what the model and the dashboard read.
  outputs/ci_ingest_meta.json  counts and the key fingerprint, nothing personal.

Data minimisation (UK GDPR Art. 5(1)(c)), field by field:
  commit_author_email -> author_ref   (keyed pseudonym; kept for rights requests and audit)
  triggered_by        -> trigger_ref  (keyed pseudonym; tells a retry by the same person)
  commit_sha          -> commit_ref   (keyed: a raw SHA re-identifies the author via `git log`)
  started_at          -> run_date + run_seq (date and order only; exact times aid linkage)
  commit_author_name, branch, hostname, <properties>, <system-out>, failure text -> dropped

    FLAKEGUARD_PSEUDONYM_KEY=... python src/ingest_ci.py [SOURCE_DIR [OUTPUT_DIR]]
"""
from __future__ import annotations

import csv
import json
import logging
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pandas as pd

from pseudonymise import Pseudonymiser, PseudonymKeyError, load_key

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "data" / "sample_ci"
OUT = ROOT / "outputs"
log = logging.getLogger("flakeguard.ingest_ci")

HISTORY_COLUMNS = ["key_id", "run_seq", "run_date", "commit_ref", "author_ref", "trigger_ref",
                   "test_id", "outcome", "duration_s"]
# The only columns that leave the history store: per-test counts and rates.
FEATURE_COLUMNS = ["test_id", "runs", "failures", "fail_rate", "flip_rate", "commits_seen",
                   "same_commit_flips", "passed_on_retry", "mean_duration_s", "duration_cv",
                   "last_run_date", "history_flaky"]
IDENTITY_FIELDS = ["commit_author_name", "commit_author_email", "triggered_by", "branch"]


def read_runs(src: Path) -> list[dict]:
    with (src / "runs.csv").open(newline="") as f:
        return list(csv.DictReader(line for line in f if not line.startswith("#")))


def read_junit(path: Path) -> list[dict]:
    """Read only test name, outcome and duration. Properties, hostname, system-out and
    failure messages are never read, because they can carry names, paths and usernames."""
    cases = []
    for case in ET.parse(path).getroot().iter("testcase"):
        if case.find("failure") is not None or case.find("error") is not None:
            outcome = "fail"
        elif case.find("skipped") is not None:
            outcome = "skip"
        else:
            outcome = "pass"
        cases.append({"test_id": f"{case.get('classname')}#{case.get('name')}",
                      "outcome": outcome, "duration_s": float(case.get("time") or 0)})
    return cases


def pseudonymise_runs(runs: list[dict], src: Path, pseudo: Pseudonymiser) -> pd.DataFrame:
    rows = []
    ordered = sorted(runs, key=lambda r: r["started_at"])
    for seq, run in enumerate(ordered, start=1):
        base = {
            "key_id": pseudo.key_id,
            "run_seq": seq,
            "run_date": run["started_at"][:10],
            "commit_ref": pseudo("commit", run["commit_sha"]),
            "author_ref": pseudo("email", run["commit_author_email"]),
            "trigger_ref": pseudo("user", run["triggered_by"]),
        }
        for case in read_junit(src / run["junit_file"]):
            rows.append({**base, **case})
        for field in IDENTITY_FIELDS:  # drop the raw identities as soon as they are used
            run.pop(field, None)
    return pd.DataFrame(rows, columns=HISTORY_COLUMNS)


def features(history: pd.DataFrame) -> pd.DataFrame:
    """Per-test history features. Identities are only used to spot retries and are not output."""
    h = history[history.outcome != "skip"].sort_values("run_seq")
    first_seq = h.groupby("commit_ref").run_seq.transform("min")
    h = h.assign(failed=(h.outcome == "fail").astype(int), retry=h.run_seq > first_seq)
    out = []
    for test_id, g in h.groupby("test_id", sort=True):
        flips = int((g.failed.diff().abs() == 1).sum())
        per_commit = g.groupby("commit_ref").failed.agg(["min", "max"])
        same_commit_flips = int(((per_commit["min"] == 0) & (per_commit["max"] == 1)).sum())
        # passed on a retry of a commit on which it had already failed: "rerun to green"
        failed_earlier = g.groupby("commit_ref").failed.transform(lambda s: s.cummax().shift(fill_value=0))
        passed_on_retry = int(((g.failed == 0) & g.retry & (failed_earlier == 1)).sum())
        mean = g.duration_s.mean()
        out.append({
            "test_id": test_id, "runs": len(g), "failures": int(g.failed.sum()),
            "fail_rate": round(g.failed.mean(), 4),
            "flip_rate": round(flips / max(len(g) - 1, 1), 4),
            "commits_seen": int(g.commit_ref.nunique()),
            "same_commit_flips": same_commit_flips, "passed_on_retry": passed_on_retry,
            "mean_duration_s": round(mean, 4),
            "duration_cv": round(g.duration_s.std(ddof=0) / mean, 4) if mean else 0.0,
            "last_run_date": g.run_date.iloc[-1],
            # weak label: passed and failed on the same code, the usual definition of flaky
            "history_flaky": int(same_commit_flips > 0),
        })
    return pd.DataFrame(out, columns=FEATURE_COLUMNS)


def dashboard_view(feats: pd.DataFrame) -> pd.DataFrame:
    """Allow-list of what the dashboard may show: per-test only, never per developer."""
    return feats[FEATURE_COLUMNS].copy()


def ingest(src: Path = SAMPLE, out: Path = OUT, key: bytes | None = None) -> dict:
    pseudo = Pseudonymiser(load_key() if key is None else key)
    runs = read_runs(src)
    history = pseudonymise_runs(runs, src, pseudo)
    feats = features(history)
    out.mkdir(parents=True, exist_ok=True)
    history.to_csv(out / "ci_history.csv", index=False)
    feats.to_csv(out / "ci_features.csv", index=False)
    meta = {"key_id": pseudo.key_id, "runs": len(runs), "tests": len(feats),
            "results": len(history), "history_flaky": int(feats.history_flaky.sum()),
            "dropped_fields": IDENTITY_FIELDS + ["hostname", "properties", "system-out",
                                                 "failure text", "exact time"]}
    (out / "ci_ingest_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    log.info("ingested %d runs, %d results, %d tests (key_id=%s)",
             meta["runs"], meta["results"], meta["tests"], pseudo.key_id)
    return meta


def find_subject(history: pd.DataFrame, email: str, key: bytes) -> pd.DataFrame:
    """For a data-subject access or erasure request: with the key, the controller can find a
    person's rows without storing their email. Without the key nobody can."""
    return history[history.author_ref == Pseudonymiser(key)("email", email)]


def main(argv: list[str]) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    src = Path(argv[0]) if argv else SAMPLE
    out = Path(argv[1]) if len(argv) > 1 else OUT
    try:
        meta = ingest(src, out)
    except PseudonymKeyError as e:
        log.error("%s", e)
        return 2
    print(json.dumps(meta, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
