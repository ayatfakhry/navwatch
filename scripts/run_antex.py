"""Detector run with ANTEX antenna offsets instead of the median radial offset from a reference window (post-hoc variant).
usage: run_antex.py --data data/icd --ref-end 2024-05-14 --date 2024-07-31 --out results"""
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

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
ap.add_argument("--out", required=True)
a = ap.parse_args()
when = datetime.fromisoformat(a.date)
chk = pd.read_csv(Path(a.out) / "antex_vs_median_offset.csv").dropna(subset=["antex_z_if_m"])
off = {r.sat: -r.antex_z_if_m for r in chk.itertuples()}
al = load_all(a.data)
ref, test = al[al.day <= a.ref_end], al[al.day > a.ref_end]
res = {}
for name, cal in (("median_offset", detect.calibrate(ref)), ("antex_offset", detect.calibrate(ref, off))):
    d = detect.apply_calibration(test[test.sat.isin(cal["offset"])], cal)
    ev = detect.events(detect.flag_epochs(d, cal))
    res[name] = dict(events=len(ev), event_list=[f"{r.sat} {r.start}" for r in ev.itertuples()],
                     median_sisre_m={s: round(float(g.sisre_c.median()), 3) for s, g in d.groupby("sys")},
                     thresholds_m={s: round(detect.threshold(cal, s), 3) for s in cal["stats"]})
a_, b_ = set(res["median_offset"]["event_list"]), set(res["antex_offset"]["event_list"])
res["common_events"] = len(a_ & b_)
res["only_median"] = sorted(a_ - b_)
res["only_antex"] = sorted(b_ - a_)
(Path(a.out) / "antex_run.json").write_text(json.dumps({k: ({kk: vv for kk, vv in v.items() if kk != "event_list"} if isinstance(v, dict) else v) for k, v in res.items()}, indent=1))
print(json.dumps({k: (v if not isinstance(v, dict) else {kk: vv for kk, vv in v.items() if kk != "event_list"}) for k, v in res.items()}, indent=1))
