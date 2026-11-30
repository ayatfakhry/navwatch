"""BeiDou (BDS-2/BDS-3 MEO and IGSO) broadcast vs precise: experimental extension, not part of the default pipeline.

Differences to GPS and Galileo: time scale BDT (14 s behind GPST), own Earth rotation rate, ephemeris valid 1 h around toe
(one message per hour), B1I/B3I legacy (D1) messages from the merged BKG file. GEO satellites (C01-C05, C59-C63) are left out:
their orbit formula needs an extra rotation that is not implemented. Residuals are compared with the ESA multi-GNSS final product.
Per-satellite median radial and clock offsets are taken from the first two days (clock datum/signal bias per satellite are not known
from the files) and removed, so this measures stability, not absolute accuracy.
usage: beidou.py 2024-05-01 2024-05-12 --out results
"""
import argparse
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from navwatch import fetch  # noqa: E402
from navwatch.compare import TTX_UNKNOWN, _rac, _wrap  # noqa: E402
from navwatch.kepler import C, gps_seconds, sat_state  # noqa: E402
from navwatch.rinex_nav import read_nav  # noqa: E402
from navwatch.sp3 import read_sp3  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("start")
ap.add_argument("end")
ap.add_argument("--out", default=str(ROOT / "results"))
ap.add_argument("--cache", default=str(ROOT / "data" / "cache"))
ap.add_argument("--ref-days", type=int, default=2)
a = ap.parse_args()
GEO = {f"C{n:02d}" for n in (1, 2, 3, 4, 5, 59, 60, 61, 62, 63)}
HALF = 3600.0 + 300.0          # one hour validity plus a 5 minute margin


def day_rows(d):
    navs = [fetch.get_nav(d + timedelta(k), a.cache) for k in (-1, 0, 1)]
    s = fetch.get_sp3(d, a.cache, "esa")
    if not navs[1] or not s:
        return []
    eph = {}
    for n in navs:
        if n:
            for e in read_nav(n, "C"):
                if e.sat not in GEO and e.p.get("sqrta", 0) > 0:
                    eph.setdefault(e.sat, []).append(e)
    rows = []
    for sat, (times, pos, clk) in read_sp3(s, "C").items():
        if sat not in eph or len(times) < 5:
            continue
        vel = np.gradient(pos, axis=0) / ((times[2] - times[0]).total_seconds() / 2)
        for k, t in enumerate(times):
            _, tow = gps_seconds(t)
            tow_b = (tow - 14.0) % 604800.0
            best = None
            for e in eph[sat]:
                age = _wrap(tow_b - e.p["toe"])
                if abs(age) > HALF:
                    continue
                ttx = e.p.get("ttx", 0.0)
                known = 0.0 <= ttx < TTX_UNKNOWN
                since = _wrap(tow_b - ttx) if known else age
                if since < 0:
                    continue
                key = (since, -e.p["toe"])
                if best is None or key < best[0]:
                    best = (key, e, age)
            if best is None:
                continue
            _, e, age = best
            bp, bc = sat_state(e, t)
            dR, dA, dC = _rac(pos[k], vel[k], bp - pos[k])
            if np.isfinite(clk[k]):
                rows.append(dict(sat=sat, time=t, day=d.isoformat(), dR=dR, dA=dA, dC=dC, dclk_raw=(bc - clk[k]) * C,
                                 age_h=age / 3600.0, health=int(e.p.get("health", 0))))
    return rows


rows = []
d, end = date.fromisoformat(a.start), date.fromisoformat(a.end)
while d <= end:
    rows += day_rows(d)
    print(d, len(rows), flush=True)
    d += timedelta(1)
df = pd.DataFrame(rows)
df.to_csv(Path(a.out) / "beidou_residuals_sample.csv", index=False)
