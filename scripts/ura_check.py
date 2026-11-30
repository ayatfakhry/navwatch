"""Does the real error stay inside the accuracy value each satellite broadcasts (URA for GPS, SISA for Galileo)?

For every epoch: ratio = calibrated SISRE / broadcast accuracy value. Healthy epochs only (health flag 0).
Reports the share of epochs with ratio above 1, 3 and 4.42 (the 4.42 sigma bound used for 1e-5 integrity risk).
"""
import argparse
import glob
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from navwatch import detect  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--data", required=True)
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
d = detect.apply_calibration(al[(al.day > a.ref_end) & (al.sat.isin(cal["offset"]))], cal)
d = d[(d.health == 0) & (d.accuracy > 0)]
d["ratio"] = d.sisre_c / d.accuracy
out = {}
for s, g in d.groupby("sys"):
    out[s] = dict(epochs=int(len(g)), accuracy_median_m=round(float(g.accuracy.median()), 2),
                  accuracy_values=sorted(set(round(float(x), 2) for x in g.accuracy.unique()))[:12],
                  sisre_median_m=round(float(g.sisre_c.median()), 3), ratio_median=round(float(g.ratio.median()), 3),
                  ratio_p99=round(float(g.ratio.quantile(0.99)), 3),
                  share_above_1=float((g.ratio > 1).mean()), share_above_3=float((g.ratio > 3).mean()),
                  share_above_4_42=float((g.ratio > 4.42).mean()), epochs_above_4_42=int((g.ratio > 4.42).sum()),
                  sats_with_above_4_42=sorted(g[g.ratio > 4.42].sat.unique())[:20])
Path(a.out).mkdir(exist_ok=True)
json.dump(out, open(Path(a.out) / "ura_check.json", "w"), indent=1)
print(json.dumps(out, indent=1))
