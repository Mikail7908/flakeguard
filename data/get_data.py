"""Download the FlakeFlagger dataset CSVs from Zenodo (record 4450723, BSD licence).

Alshammari, A., Morris, C., Hilton, M. and Bell, J. (2021) 'FlakeFlagger: Predicting
Flakiness Without Rerunning Tests', ICSE 2021. Only the three small summary CSVs are
fetched; the multi-GB per-project build logs are not needed.
"""
from pathlib import Path
import urllib.request

RECORD = "https://zenodo.org/api/records/4450723/files/{name}/content"
FILES = ["test_features.csv", "test_results.csv", "Project_Info.csv"]
RAW = Path(__file__).resolve().parent / "raw"


def main() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        dest = RAW / name
        if dest.exists() and dest.stat().st_size > 0:
            print(f"✓ {name} already present")
            continue
        print(f"↓ downloading {name} ...")
        urllib.request.urlretrieve(RECORD.format(name=name), dest)
        print(f"✓ {name} ({dest.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
