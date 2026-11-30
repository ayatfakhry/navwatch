"""Compare the radial offset removed per satellite from the reference window (median subtraction) with the offset
the ANTEX file predicts (ionosphere-free z offset). If both agree, the antenna calibration is a valid replacement for
the median subtraction and, unlike it, needs no reference window.
usage: antex_check.py --data data/icd --ref-end 2024-05-14 --date 2024-05-07 --out results
"""
import argparse
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
import antex  # noqa: E402
from _load import load_all  # noqa: E402
from navwatch import detect  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--data", required=True)
ap.add_argument("--ref-end", required=True)
ap.add_argument("--date", required=True)
ap.add_argument("--atx", default=str(ROOT / "data" / "igs20.atx"))
ap.add_argument("--out", required=True)
a = ap.parse_args()
when = datetime.fromisoformat(a.date)
meta = (ROOT / "data" / "igs_satellite_metadata.snx").read_text().splitlines()
i = next(k for k, l in enumerate(meta) if l.startswith("+SATELLITE/PRN"))
svn_of = {}
for l in meta[i + 1:]:
    if l.startswith("-"):
        break
    if l.startswith("*"):
        continue
    p = l.split()

    def d(s):
        y, n = int(s[:4]), int(s[5:8])
        return datetime(y, 1, 1) + pd.Timedelta(days=n - 1) if 0 < y < 2100 else datetime(2100, 1, 1)
    if d(p[1]) <= when < d(p[2]):
        svn_of[p[3]] = p[0]
atx = antex.read_atx(a.atx)
al = load_all(a.data)
cal = detect.calibrate(al[al.day <= a.ref_end])
rows = []
for sat, off in cal["offset"].items():
    svn = svn_of.get(sat)
    fr = antex.lookup(atx, svn, when) if svn else None
    z = antex.z_if(fr, sat[0]) if fr else None
    rows.append(dict(sat=sat, svn=svn, median_offset_m=round(float(off), 3), antex_z_if_m=None if z is None else round(z, 3)))
t = pd.DataFrame(rows)
t["difference_m"] = (t.median_offset_m - t.antex_z_if_m).round(3)
t.to_csv(Path(a.out) / "antex_vs_median_offset.csv", index=False)
print(t.to_string())
ok = t.dropna()
for s in "GE":
    q = ok[ok.sat.str[0] == s]
    print(s, len(q), "corr", round(np.corrcoef(q.median_offset_m, q.antex_z_if_m)[0, 1], 3),
          "mean diff", round(q.difference_m.mean(), 3), "sd", round(q.difference_m.std(), 3))
