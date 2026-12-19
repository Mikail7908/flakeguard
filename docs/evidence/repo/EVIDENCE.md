# Repository evidence

Supports: Proof of Concept development and process (version control, task tracking, testing).

| File | What it shows | Command or source |
|---|---|---|
| `pytest.txt`, `pytest.png` | 4 smoke tests passing on Python 3.13.0 with the pinned requirements | `pytest -v` |
| `git_log.txt`, `git_log.png` | 001 import commit followed by small foundation commits, up to `6c921aa` | `git log --oneline` |
| `board.png` | GitHub Project "FlakeGuard 002", board view: 4 Todo, 7 In Progress, 0 Done (the two PR cards are below the fold) | https://github.com/users/Mikail7908/projects/4/views/2 |
| `board_report_sections.png` | All 11 items with Status and Report section | https://github.com/users/Mikail7908/projects/4/views/3 |

CI runs the same tests on Python 3.12 and 3.13 (passing on PR #11).

The terminal PNGs are rendered from the captured text files, not photographed. The local home
directory in the pytest output is replaced with `~`. The board images are browser screenshots taken
on 19 December 2026 and show the state at that time.
