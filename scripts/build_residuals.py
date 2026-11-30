"""Download data and write broadcast-minus-precise residuals for a date range to a CSV file."""
import argparse
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from navwatch import compare  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("start")
ap.add_argument("end")
ap.add_argument("out")
ap.add_argument("--cache", default="data/cache")
ap.add_argument("--source", default="esa")
ap.add_argument("--systems", default="GE")
ap.add_argument("--selection", choices=compare.RULES, default="icd")
a = ap.parse_args()
d0, d1 = date.fromisoformat(a.start), date.fromisoformat(a.end)
days = [d0 + timedelta(n) for n in range((d1 - d0).days + 1)]
frames, missing = [], []
for d in days:
    df, miss = compare.run_days([d], a.cache, a.systems, a.source, a.selection)
    if len(df):
        frames.append(df)
        missing.append(miss)
        print(d, len(df), len(miss), flush=True)
import pandas as pd  # noqa: E402

pd.concat(frames, ignore_index=True).to_csv(a.out, index=False)
pd.concat(missing, ignore_index=True).to_csv(a.out.replace(".csv", "_missing.csv"), index=False)
