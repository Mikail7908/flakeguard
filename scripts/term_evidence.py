#!/usr/bin/env python3
"""Run a command and save report evidence: the raw transcript (.txt) and a terminal-style PNG.

The PNG is rendered from the captured output of a real run (headless Chrome, no network);
the .txt next to it is the same transcript byte for byte, so every screenshot can be checked.

    python scripts/term_evidence.py docs/evidence/security/pytest_redaction -- python -m pytest -v tests/test_redact.py
    python scripts/term_evidence.py docs/evidence/x/demo -- "cat a.java ;; python src/llm_triage.py --show-prompt a.java"
"""
from __future__ import annotations

import html
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHROME = os.environ.get("CHROME_BIN", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
WIDTH = 1200


def colour(line: str) -> str:
    esc = html.escape(line)
    if line.startswith("$ "):
        return f'<span class="cmd">{esc}</span>'
    if any(w in line for w in ("FAILED", "Error", "✗", "leaked")):
        return f'<span class="bad">{esc}</span>'
    if any(w in line for w in ("⚠", "needs-human-review", "REJECTED", "WITHHELD")):
        return f'<span class="warn">{esc}</span>'
    if any(w in line for w in (" PASSED", " passed", "✓", "[REDACTED_")):
        return f'<span class="ok">{esc}</span>'
    return esc


def render(transcript: str, title: str, png: Path) -> None:
    lines = transcript.rstrip("\n").splitlines()
    body = "\n".join(colour(line) for line in lines)
    rows = sum(max(1, -(-len(line) // 136)) for line in lines)  # long lines wrap at ~138 characters
    height = 90 + 19 * max(rows, 4)
    page = f"""<!doctype html><meta charset="utf-8"><style>
    body {{ margin:0; background:#1e1e1e; }}
    .bar {{ background:#3a3a3a; color:#ccc; font:13px -apple-system,sans-serif; padding:8px 12px; }}
    .dot {{ display:inline-block; width:12px; height:12px; border-radius:6px; margin-right:6px; }}
    pre {{ margin:0; padding:12px 16px; color:#d4d4d4; font:14px/19px Menlo,monospace;
           white-space:pre-wrap; word-break:break-all; }}
    .cmd {{ color:#9cdcfe; font-weight:bold; }} .ok {{ color:#6a9955; }} .bad {{ color:#f48771; }}
    .warn {{ color:#dcdcaa; }}
    </style><div class="bar"><span class="dot" style="background:#ff5f56"></span><span class="dot"
    style="background:#ffbd2e"></span><span class="dot" style="background:#27c93f"></span>&nbsp; {html.escape(title)}</div>
    <pre>{body}</pre>"""
    with tempfile.TemporaryDirectory() as tmp:
        page_path = Path(tmp) / "t.html"
        page_path.write_text(page)
        subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={tmp}/p",
                        f"--window-size={WIDTH},{height}", f"--screenshot={png}", page_path.as_uri()],
                       check=True, capture_output=True, timeout=120)


def main() -> int:
    if "--" not in sys.argv or sys.argv.index("--") != 2:
        print(__doc__)
        return 2
    out = Path(sys.argv[1])
    args = sys.argv[3:]
    # One argv command, or several shell commands in one string separated by " ;; "
    commands = args[0].split(" ;; ") if len(args) == 1 else [args]
    env = {**os.environ, "PYTHONUNBUFFERED": "1", "COLUMNS": "110", "TERM": "dumb"}
    transcript, returncode = "", 0
    for cmd in commands:
        shell = isinstance(cmd, str)
        shown = cmd if shell else " ".join(cmd)
        proc = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True, shell=shell)
        transcript += f"$ {shown}\n{proc.stdout}{proc.stderr}"
        if proc.returncode:
            transcript += f"[exit code {proc.returncode}]\n"
            returncode = proc.returncode
    # keep local paths (user name, folder names) out of public evidence
    transcript = transcript.replace(str(ROOT), "flakeguard").replace(str(Path.home()), "~")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_name(out.name + ".txt").write_text(transcript)
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    if shutil.which(CHROME) or Path(CHROME).exists():
        render(transcript, f"flakeguard  ·  {stamp}  ·  {out.name}", out.with_name(out.name + ".png"))
    print(transcript, end="")
    return returncode


if __name__ == "__main__":
    sys.exit(main())
