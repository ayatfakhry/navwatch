"""Run the detector against each precise product, with the shared and the per-satellite threshold, and compare events."""
import glob
import json
import sys

sys.path.insert(0, "src")
import numpy as np
import pandas as pd

from navwatch import detect

REF_END = "2024-05-14"
COLS = ["sat", "time", "day", "dR", "dA", "dC", "dclk", "sys", "health", "age_h"]
DT = {"sat": "category", "sys": "category", "day": "category", "dR": "float32", "dA": "float32",
      "dC": "float32", "dclk": "float32", "age_h": "float32", "health": "int16"}


def load(pattern):
    fs = sorted(glob.glob(pattern))
    d = pd.concat([pd.read_csv(f, usecols=COLS, dtype=DT) for f in fs], ignore_index=True)
    for c in ("day", "sat", "sys"):
        d[c] = d[c].astype(str)
    return d


def run(name, pattern, epoch_s):
    p = detect.Protocol(epoch_s=epoch_s, min_epochs=2 if epoch_s == 300 else 1,
                        gap_epochs=3 if epoch_s == 300 else 1)
    a = load(pattern)
    cal = detect.calibrate(a[a.day <= REF_END])
    st = detect.sat_thresholds(a[a.day <= REF_END], cal, p)
    d = detect.apply_calibration(a[a.day > REF_END], cal)
    res = {}
    for mode, sthr in (("shared", None), ("per_sat", st)):
        fl = detect.flag_epochs(d, cal, p, sthr)
        ev = detect.events(fl, p)
        ev["source"] = name
        ev["threshold"] = mode
        res[mode] = ev
    med = d.groupby("sys").sisre_c.median().round(3).to_dict()
    return d[["sat", "time", "sisre_c"]], res, cal, st, med


def overlap(a, b, tol=pd.Timedelta(hours=1)):
    n = 0
    for _, r in a.iterrows():
        m = b[(b.sat == r.sat) & (b.start - tol <= r.end) & (b.end + tol >= r.start)]
        n += len(m) > 0
    return n


out = {}
data = {}
evs = []
import glob as g
esa_files = sorted(f for f in g.glob("data/icd/r_*.csv") if not f.endswith("_missing.csv"))
# ESA loader handles two patterns
def load_list(files):
    d = pd.concat([pd.read_csv(f, usecols=COLS, dtype=DT) for f in files], ignore_index=True)
    for c in ("day", "sat", "sys"):
        d[c] = d[c].astype(str)
    return d
load = lambda pat: load_list(esa_files) if pat == "ESA" else load_list(sorted(f for f in g.glob(pat) if not f.endswith("_missing.csv")))
for name, pat, es in (("esa", "ESA", 300), ("gfz", "data/icd_gfz/r_*.csv", 300), ("igs", "data/icd_igs/r_*.csv", 900)):
    sis, res, cal, st, med = run(name, pat, es)
    data[name] = sis
    out[name] = dict(median_sisre=med, epochs=len(sis),
                     events_shared=len(res["shared"]), events_per_sat=len(res["per_sat"]),
                     shared_threshold=({s: round(detect.threshold(cal, s), 2) for s in cal["stats"]}),
                     per_sat_threshold_range=[round(min(st.values()), 2), round(max(st.values()), 2)],
                     per_sat_threshold_above_2m=sorted([k for k, v in st.items() if v > 2.0]))
    evs += [res["shared"], res["per_sat"]]
    del sis
allev = pd.concat(evs, ignore_index=True)
allev.to_csv("results/events_by_source.csv", index=False)

E = {(r.source, r.threshold): r for r in []}
def sel(s, t):
    return allev[(allev.source == s) & (allev.threshold == t)]
cmp = {}
for t in ("shared", "per_sat"):
    esa = sel("esa", t)
    for other in ("gfz", "igs"):
        o = sel(other, t)
        if other == "igs":
            esa_g = esa[esa.sat.str[0] == "G"]
        else:
            esa_g = esa
        cmp[f"{t}:esa_vs_{other}"] = dict(esa_events=len(esa_g), other_events=len(o),
                                          esa_confirmed_by_other=overlap(esa_g, o),
                                          other_confirmed_by_esa=overlap(o, esa_g))
out["event_agreement"] = cmp
# per-epoch SISRE agreement on common epochs
def corr(a, b):
    m = data[a].merge(data[b], on=["sat", "time"], suffixes=("_a", "_b"))
    return dict(common_epochs=len(m), median_abs_diff_m=round(float((m.sisre_c_a - m.sisre_c_b).abs().median()), 3),
                p99_abs_diff_m=round(float((m.sisre_c_a - m.sisre_c_b).abs().quantile(0.99)), 3),
                pearson_r=round(float(m.sisre_c_a.corr(m.sisre_c_b)), 4))
out["epoch_agreement"] = {"esa_vs_gfz": corr("esa", "gfz"), "esa_vs_igs": corr("esa", "igs")}
json.dump(out, open("results/source_comparison.json", "w"), indent=2, default=str)
print(json.dumps(out, indent=1, default=str))
