"""Summary and events for BeiDou MEO/IGSO from data/beidou_residuals.csv (see beidou.py). Same detector settings as GPS/Galileo."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from navwatch import detect  # noqa: E402

REF_END = "2024-05-14"
d = pd.read_csv(ROOT / "data" / "beidou_residuals.csv", parse_dates=["time"])
d["sys"] = "C"
d["dclk"] = d.dclk_raw - d.groupby("time").dclk_raw.transform("median")        # system clock datum, as for GPS/Galileo
ref = d[d.day <= REF_END]
off_r = ref.groupby("sat").dR.median()
off_c = ref.groupby("sat").dclk.median()
d["dRc"] = d.dR - d.sat.map(off_r)
d["dclk"] = d.dclk - d.sat.map(off_c)           # per-satellite clock/signal bias (not known from the files)
d = d.dropna(subset=["dRc"])
d["sisre_c"] = np.sqrt((0.98 * d.dRc - d.dclk) ** 2 + (d.dA ** 2 + d.dC ** 2) / 49.0)
test = d[d.day > REF_END].copy()
p = detect.PROTOCOL
cal_ref = d[d.day <= REF_END]
med, sig = float(cal_ref.sisre_c.median()), detect.robust_sigma(cal_ref.sisre_c)
thr = max(p.floor_m, med + p.k_sigma * sig)
test["thr"] = thr
test["over"] = test.sisre_c > thr
test = test.sort_values(["sat", "time"]).reset_index(drop=True)
test = detect.flag_epochs(test.drop(columns=["thr", "over"]), dict(stats={"C": dict(median=med, sigma=sig)}), p)
ev = detect.events(test, p)
ev.to_csv(ROOT / "results" / "beidou_events.csv", index=False)
GEN = lambda s: "IGSO/MEO BDS-2" if int(s[1:]) <= 16 else "BDS-3"   # PRN split by constellation generation
per = test.groupby("sat").sisre_c.agg(median="median", p95=lambda x: x.quantile(.95), p99_9=lambda x: x.quantile(.999), max="max").round(3)
per["epochs"] = test.groupby("sat").size()
per.to_csv(ROOT / "results" / "beidou_per_satellite.csv")
summary = dict(reference="2024-05-01..2024-05-14", test="2024-05-15..2024-09-30", satellites=int(test.sat.nunique()), test_epochs=int(len(test)),
               median_sisre_m=round(float(test.sisre_c.median()), 3), threshold_m=round(thr, 3), events=int(len(ev)),
               median_by_prn_group={k: round(float(v), 3) for k, v in test.groupby(test.sat.map(GEN)).sisre_c.median().items()},
               median_clock_bias_removed_m=round(float(off_c.abs().median()), 2))
(ROOT / "results" / "beidou_summary.json").write_text(json.dumps(summary, indent=1))
print(json.dumps(summary, indent=1))
print(ev.head(30).to_string())
print(per.sort_values("max", ascending=False).head(8))
