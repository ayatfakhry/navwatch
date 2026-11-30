"""Calibrate on the reference window, run the detector on the test window, write results/."""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
import pandas as pd  # noqa: E402

from _load import load_all, protocol  # noqa: E402
from navwatch import __version__, detect, plots  # noqa: E402

ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument("--data", default=str(ROOT / "data"))
ap.add_argument("--out", default=str(ROOT / "results"))
ap.add_argument("--ref-end", default="2024-05-14")
ap.add_argument("--protocol", choices=("v0.2", "v0.1"), default="v0.2")
ap.add_argument("--nanu", default="results/gps_nanu_outages_2024.csv")
ap.add_argument("--selection", default="icd", help="rule used when the residuals were built (recorded only)")
a = ap.parse_args()
REF_END, OUT, P = a.ref_end, Path(a.out), protocol(a.protocol)
OUT.mkdir(parents=True, exist_ok=True)

allres = load_all(a.data)
cal = detect.calibrate(allres[allres.day <= REF_END])
d = detect.apply_calibration(allres[allres.day > REF_END], cal)
fl = detect.flag_epochs(d, cal, P)
ev = detect.events(fl, P)
thr = {s: detect.threshold(cal, s) for s in cal["stats"]}
out = pd.read_csv(ROOT / a.nanu, parse_dates=["start", "end"])
GAL_UNUSABLE = {"E14": "GSAT0202", "E18": "GSAT0201"}  # NOT USABLE since NAGU 2021008 (GSC constellation page)
PAD = pd.Timedelta(hours=3)


def reference(r):
    if r.sat not in cal["offset"]:
        return "satellite not in the reference window: no radial offset calibration (alarms not interpretable)"
    if r.sat in GAL_UNUSABLE:
        return "declared not usable by the Galileo service (NAGU 2021008)"
    if r.sat[0] == "G":
        o = out[(out.sat == r.sat) & (out.start - PAD <= r.end) & (out.end + PAD >= r.start)]
        if len(o):
            return "NANU " + str(o.nanu.iloc[0]) + " (" + o.type.iloc[0] + ")"
    return "no matching notice found"


ev["reference"] = [reference(r) for _, r in ev.iterrows()]
# constellation-wide clusters: 5 or more satellites of one system alarming within 6 hours
ev["cluster"] = False
for i, r in ev.iterrows():
    near = ev[(ev.sat.str[0] == r.sat[0]) & (abs(ev.start - r.start) <= pd.Timedelta(hours=6))]
    if near.sat.nunique() >= 5:
        ev.loc[i, "cluster"] = True
ev.to_csv(OUT / "events.csv", index=False)
days = sorted(d.day.unique())
json.dump(dict(version=__version__, selection=a.selection, detector_protocol=a.protocol, protocol=detect.protocol_dict(P),
               reference_days=f"{min(allres.day)}..{REF_END}", test_days=f"{days[0]}..{days[-1]}",
               calibration=cal["stats"], thresholds_m=thr, test_epochs=len(d), test_days_count=len(days),
               satellites=int(d.sat.nunique()), events=len(ev)),
          open(OUT / "summary.json", "w"), indent=2)
plots.summary_figure(fl, ev, str(OUT / "summary.png"), thr)
print(ev.reference.str.slice(0, 12).value_counts(), "\ncluster events:", int(ev.cluster.sum()))
