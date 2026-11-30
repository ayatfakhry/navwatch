"""Post-hoc check for satellites that have no reference-window calibration (a satellite launched or set usable
after the reference window). Their radial offset is taken from their first N days of data, and those days are not
alarmed. Added after the 2025 frozen run showed one such satellite (G21) flooding the event list."""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
import pandas as pd  # noqa: E402

from _load import load_all  # noqa: E402
from navwatch import detect  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--data", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--ref-end", required=True)
ap.add_argument("--days", type=int, default=7)
a = ap.parse_args()
al = load_all(a.data)
cal = detect.calibrate(al[al.day <= a.ref_end])
test = al[al.day > a.ref_end]
new = sorted(set(test.sat) - set(cal["offset"]))
rows = []
for s in new:
    g = test[test.sat == s]
    days = sorted(g.day.unique())
    first = g[g.day.isin(days[:a.days])]
    cal["offset"][s] = float(first.dR.median())
    rest = g[~g.day.isin(days[:a.days])]
    d = detect.apply_calibration(rest, cal)
    fl = detect.flag_epochs(d, cal)
    ev = detect.events(fl)
    ev["calibrated_from"] = f"first {a.days} days from {days[0]}"
    ev["median_sisre_m"] = round(float(d.sisre_c.median()), 3)
    rows.append(ev)
    print(s, "first day", days[0], "events after calibration:", len(ev), "median SISRE", round(float(d.sisre_c.median()), 3))
if rows:
    pd.concat(rows).to_csv(Path(a.out) / "events_late_calibration.csv", index=False)
