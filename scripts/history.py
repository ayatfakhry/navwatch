"""Broadcast quality by satellite generation, 2020-2025 (one 12-day sample window per year, early May).

Block per PRN and date comes from the IGS satellite metadata file (data/igs_satellite_metadata.snx).
Error is SISRE (m) after the same median offset removal per satellite used elsewhere in the project.
Samples are short windows, not full years: this compares typical error levels, it does not count yearly events.
"""
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from _load import load_all  # noqa: E402

meta = (ROOT / "data" / "igs_satellite_metadata.snx").read_text().splitlines()


def section(name):
    i = meta.index(next(l for l in meta if l.startswith("+" + name)))
    out = []
    for l in meta[i + 1:]:
        if l.startswith("-"):
            break
        if not l.startswith("*"):
            out.append(l)
    return out


block = {l.split()[0]: l.split()[3] for l in section("SATELLITE/IDENTIFIER") if len(l.split()) > 3}
prn = []
for l in section("SATELLITE/PRN"):
    p = l.split()
    def d(s):
        y, n = int(s[:4]), int(s[5:8])
        return datetime(y, 1, 1) + pd.Timedelta(days=n - 1) if y < 2100 and y > 0 else datetime(2100, 1, 1)
    prn.append((p[0], d(p[1]), d(p[2]) if p[2][:4] != "0000" else datetime(2100, 1, 1), p[3]))


def block_of(sat, when):
    for svn, a, b, pr in prn:
        if pr == sat and a <= when < b:
            return block.get(svn, "?")
    return "?"


from navwatch import detect  # noqa: E402

rows = []
for y in range(2020, 2026):
    path = {2024: "data/icd", 2025: "data/y2025"}.get(y, f"data/hist/y{y}")
    df = load_all(str(ROOT / path))
    df = df[(df.day >= f"{y}-05-01") & (df.day <= f"{y}-05-12")]
    cal = detect.calibrate(df[df.day <= f"{y}-05-02"])
    df = detect.apply_calibration(df[df.day > f"{y}-05-02"], cal)
    when = datetime(y, 5, 7)
    df = df.copy()
    df["block"] = [block_of(s, when) for s in df.sat]
    df = df[np.isfinite(df.sisre_c) & (df.health == 0)]
    for (b, s), g in df.groupby(["block", "sat"]):
        r = g.sisre_c.to_numpy()
        # remove the per-satellite median like the main pipeline (sisre in the CSV already carries it for 2024/2025)
        rows.append(dict(year=y, block=b, sat=s, n=len(r), median_m=np.median(r), p95_m=np.percentile(r, 95), p99_9_m=np.percentile(r, 99.9), max_m=r.max(),
                         share_over_2m=float((r > 2).mean())))
t = pd.DataFrame(rows)
t.to_csv(ROOT / "results" / "history_by_satellite.csv", index=False)
agg = t.groupby(["year", "block"]).agg(sats=("sat", "nunique"), median_m=("median_m", "median"), p95_m=("p95_m", "median"),
                                       worst_sat_p99_9_m=("p99_9_m", "max"), share_over_2m=("share_over_2m", "mean")).round(3).reset_index()
agg.to_csv(ROOT / "results" / "history_by_generation.csv", index=False)
print(agg.to_string())
