"""Download the FlakeFlagger dataset CSVs from Zenodo (record 4450723, BSD licence).

Alshammari, A., Morris, C., Hilton, M. and Bell, J. (2021) 'FlakeFlagger: Predicting
Flakiness Without Rerunning Tests', ICSE 2021. Only the three small summary CSVs are
fetched; the multi-GB per-project build logs are not needed.
"""
from pathlib import Path
import time
import urllib.error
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
        part = dest.with_suffix(".part")          # never leave a truncated CSV that looks complete
        for attempt in range(1, 6):
            try:
                urllib.request.urlretrieve(RECORD.format(name=name), part)
                break
            except (urllib.error.URLError, ConnectionError, TimeoutError) as err:
                part.unlink(missing_ok=True)
                if attempt == 5:
                    raise
                print(f"  retry {attempt} after {err.__class__.__name__}")
                time.sleep(5 * attempt)
        part.rename(dest)
        print(f"✓ {name} ({dest.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
