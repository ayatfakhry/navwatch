"""How fast does a broadcast GPS orbit go wrong once it is used outside its fit interval? Real data.

Every healthy GPS message in tests/fixtures/brdc1180_8sats.21n (IGS merged broadcast file, 28 April 2021, eight
satellites) is propagated to every 5-minute epoch of the CODE final orbit for 18:00 to 24:00 and compared in 3D,
whatever the message's age. The fit interval of a normal GPS message is toe - 2 h to toe + 2 h. The 3D error
includes the uncorrected antenna offset (about 1 m). Also compares the two message-selection rules over the
same six hours.

Usage: python scripts/age_curve.py   -> results/age_curve.csv (one row per hour bin), results/selection_check.json
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from navwatch import compare  # noqa: E402
from navwatch.kepler import gps_seconds, sat_state  # noqa: E402
from navwatch.rinex_nav import read_nav  # noqa: E402
from navwatch.sp3 import read_sp3  # noqa: E402

FX = ROOT / "tests" / "fixtures"
NAV, SP3 = FX / "brdc1180_8sats.21n", FX / "cod_2021118_18h_8sats.sp3"


def wrap(x):
    return (x + 302400) % 604800 - 302400


def age_curve(nav, sp) -> pd.DataFrame:
    rows = []
    for e in nav:
        if e.p["health"] != 0 or e.sat not in sp:
            continue
        times, pos, _ = sp[e.sat]
        for t, p in zip(times, pos):
            age = wrap(gps_seconds(t)[1] - e.p["toe"]) / 3600
            rows.append(dict(sat=e.sat, age_h=age, err_3d_m=float(np.linalg.norm(sat_state(e, t)[0] - p))))
    a = pd.DataFrame(rows)
    a["hour_bin"] = np.floor(a.age_h).astype(int)
    s = a.groupby("hour_bin").err_3d_m.agg(n="size", median="median", p95=lambda x: np.percentile(x, 95), max="max")
    s["inside_fit_interval"] = [(-2 <= b) and (b + 1 <= 2) for b in s.index]
    return s.reset_index().round(3)


def selection(nav_path, sp3_path) -> dict:
    out = {}
    for rule in compare.RULES:
        df = compare.compare_day(str(nav_path), str(sp3_path), "G", rule)
        ok = df[(df.status == "ok") & (df.health == 0)].copy()
        ok["err_3d_m"] = np.sqrt(ok.dR ** 2 + ok.dA ** 2 + ok.dC ** 2)
        out[rule] = dict(epochs=int(len(ok)), age_h_min=round(float(ok.age_h.min()), 2),
                         age_h_max=round(float(ok.age_h.max()), 2),
                         epochs_beyond_validity=int(ok.beyond_validity.sum()),
                         err_3d_median_m=round(float(ok.err_3d_m.median()), 3),
                         err_3d_max_m=round(float(ok.err_3d_m.max()), 3))
    return out


def main():
    nav, sp = read_nav(str(NAV)), read_sp3(str(SP3), "G")
    curve = age_curve(nav, sp)
    curve.to_csv(ROOT / "results" / "age_curve.csv", index=False)
    sel = dict(data=f"{NAV.name} + {SP3.name} (tests/fixtures/SOURCES.md)", rules=selection(NAV, SP3))
    json.dump(sel, open(ROOT / "results" / "selection_check.json", "w"), indent=1)
    print(curve.to_string(index=False)); print(json.dumps(sel, indent=1))


if __name__ == "__main__":
    main()
