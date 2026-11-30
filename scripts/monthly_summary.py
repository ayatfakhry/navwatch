"""Monthly per-satellite summary of a run: median, 95th percentile, maximum SISRE and number of events.
usage: monthly_summary.py --data data/icd --ref-end 2024-05-14 --events results/events.csv --out results/monthly_per_satellite.csv"""
import argparse
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from _load import load_all  # noqa: E402
from navwatch import detect  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--data", required=True)
ap.add_argument("--ref-end", required=True)
ap.add_argument("--events", required=True)
ap.add_argument("--out", required=True)
a = ap.parse_args()
al = load_all(a.data)
cal = detect.calibrate(al[al.day <= a.ref_end])
d = detect.apply_calibration(al[(al.day > a.ref_end) & al.sat.isin(cal["offset"])], cal)
d["month"] = d.time.dt.strftime("%Y-%m")
g = d.groupby(["sat", "month"]).sisre_c
t = pd.DataFrame(dict(epochs=g.size(), median_m=g.median().round(3), p95_m=g.quantile(.95).round(3), max_m=g.max().round(2))).reset_index()
ev = pd.read_csv(a.events, parse_dates=["start"])
ev["month"] = ev.start.dt.strftime("%Y-%m")
t = t.merge(ev.groupby(["sat", "month"]).size().rename("events").reset_index(), how="left", on=["sat", "month"])
t["events"] = t.events.fillna(0).astype(int)
t.to_csv(a.out, index=False)
print(len(t), t.events.sum())
