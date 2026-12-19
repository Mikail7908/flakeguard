"""Render a captured terminal session (command + output text) as a terminal-style PNG.

Usage:  python tools/terminal_png.py docs/evidence/ml/01_reproduce_001.txt [out.png] [--title "..."]

The text file is produced by running the real command with its output redirected, e.g.
  { echo "$ python train.py"; python train.py; } > run.txt 2>&1
Absolute paths to the local checkout are shortened to <repo> so no local username is published.
"""
import argparse
import textwrap
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

REPO = Path(__file__).resolve().parents[1]
BG, FG, PROMPT, BAR = "#1e1e1e", "#d4d4d4", "#6cc070", "#3c3c3c"
WIDTH = 118


def redact(text: str) -> str:
    return text.replace(str(REPO), "<repo>").replace(str(Path.home()), "~")


def render(src: Path, dest: Path, title: str) -> None:
    lines = []
    for raw in redact(src.read_text()).rstrip("\n").splitlines():
        lines.extend(textwrap.wrap(raw, WIDTH, replace_whitespace=False, drop_whitespace=False) or [""])
    h = 0.62 + 0.165 * len(lines)
    fig = plt.figure(figsize=(12.5, h), dpi=150)
    fig.patch.set_facecolor(BG)
    bar = 0.42 / h
    fig.add_artist(plt.Rectangle((0, 1 - bar), 1, bar, color=BAR, transform=fig.transFigure))
    for i, c in enumerate(["#ff5f57", "#febc2e", "#28c840"]):
        fig.add_artist(plt.Circle((0.015 + i * 0.016, 1 - bar / 2), 0.0055, color=c, transform=fig.transFigure))
    fig.text(0.5, 1 - bar / 2, title, color="#bbbbbb", ha="center", va="center", fontsize=9, family="monospace")
    top = 1 - bar - 0.12 / h
    step = 0.165 / h
    for i, line in enumerate(lines):
        color = PROMPT if line.startswith("$ ") else FG
        fig.text(0.012, top - i * step, line, color=color, fontsize=8.2, family="monospace", va="top",
                 weight="bold" if line.startswith("$ ") else "normal")
    fig.savefig(dest, facecolor=BG)
    plt.close(fig)
    print(f"wrote {dest}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("src", type=Path)
    ap.add_argument("dest", type=Path, nargs="?")
    ap.add_argument("--title", default="flakeguard — zsh")
    a = ap.parse_args()
    render(a.src, a.dest or a.src.with_suffix(".png"), a.title)
