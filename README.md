# IOT6000U Assessment 001: FlakeGuard

A 10-minute video pitch: **ML prediction of flaky tests in CI**.

| Folder | Contents |
|---|---|
| `prototype/` | Working Python prototype (data, model, rerun baseline, LLM triage, Streamlit dashboard) |
| `presentation/` | Timed script, references, slide content |

## Run the prototype
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r prototype/requirements.txt
python prototype/data/get_data.py          # FlakeFlagger CSVs from Zenodo (~10 MB)
cd prototype/src
python train.py                            # ~3 min: metrics, predictions, comparison chart
python explain.py                          # feature-importance chart
python baseline.py                         # rerun-vs-predict analysis and chart
ANTHROPIC_API_KEY=... python llm_triage.py # optional: LLM root-cause triage (cached to outputs/triage.json)
cd ../.. && streamlit run prototype/app.py
```
Charts for the slides are written to `prototype/outputs/*.png`.

## Rebuild the slide deck
```bash
cd presentation/deck && npm install
NODE_PATH="$PWD/node_modules" APPLY_THEME=<pptx-skill>/scripts/apply_theme.js node build.js   # -> presentation/FlakeGuard.pptx
```
Speaker notes on each slide are pulled from `presentation/script.md`.
