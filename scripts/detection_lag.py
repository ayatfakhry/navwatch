"""For each event: how long did the satellite keep sending a wrong message before it said so itself?

Declared = health bits not zero, or no accuracy prediction (Galileo SISA = NAPA, URA index 15 for GPS; both stored as
a negative or very large accuracy value). Lag = first declared epoch minus first alarmed epoch, searched from 1 h
before the event start to 3 h after its end. Negative means the satellite declared the problem before our alarm.
"""
import argparse
import glob
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from navwatch import detect  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--data", required=True)
ap.add_argument("--events", required=True)
ap.add_argument("--ref-end", required=True)
ap.add_argument("--out", required=True)
a = ap.parse_args()
cols = ["sat", "time", "day", "dR", "dA", "dC", "dclk", "sys", "health", "age_h", "accuracy"]
dt = {"sat": "category", "sys": "category", "day": "category", "dR": "float32", "dA": "float32", "dC": "float32",
      "dclk": "float32", "age_h": "float32", "health": "int16", "accuracy": "float32"}
files = [f for f in sorted(glob.glob(a.data + "/r_*.csv")) if not f.endswith("_missing.csv")]
al = pd.concat([pd.read_csv(f, usecols=cols, dtype=dt) for f in files], ignore_index=True)
for c in ("day", "sat", "sys"):
    al[c] = al[c].astype(str)
cal = detect.calibrate(al[al.day <= a.ref_end])
d = detect.apply_calibration(al[(al.day > a.ref_end)], cal)
ev = pd.read_csv(a.events, parse_dates=["start", "end"])
rows = []
for _, e in ev.iterrows():
    g = d[(d.sat == e.sat) & (d.time >= e.start - pd.Timedelta(hours=1)) & (d.time <= e.end + pd.Timedelta(hours=3))]
    decl = g[(g.health != 0) | (g.accuracy < 0) | (g.accuracy >= 1000)]
    first_decl = decl.time.min() if len(decl) else pd.NaT
    lag = (first_decl - e.start).total_seconds() / 60 if len(decl) else np.nan
    pre = g[(g.time >= e.start) & ((g.time < first_decl) if len(decl) else True)]
    kind = "NAPA/accuracy flag" if len(decl) and (decl.accuracy < 0).any() and (decl.health == 0).all() else (
        "health flag" if len(decl) else "never declared")
    if len(decl) and lag <= -59:
        kind = "already declared before the alarm"
    rows.append(dict(sat=e.sat, system=e.sat[0], start=e.start, end=e.end, peak_sisre_m=e.peak_sisre_m,
                     first_declared=first_decl, lag_min=lag, declared_by=kind,
                     error_before_declared_m=round(float(pre.sisre_c.max()), 2) if len(pre) else np.nan))
r = pd.DataFrame(rows)
r.to_csv(a.out, index=False)
print(r.groupby(["system", "declared_by"]).agg(n=("sat", "size"), median_lag_min=("lag_min", "median"),
                                               max_err_before=("error_before_declared_m", "max")))
print(r[r.declared_by != "health flag"].to_string())
