"""Audit of the daily broadcast navigation files from the open BKG archive.

Three daily files are published per day: BRDC00IGS (IGS merged), BRD400DLR (DLR multi-GNSS) and BRDC00WRD (WRD).
For a sample of days this counts navigation records per satellite (GPS and Galileo), the number of distinct
messages (same satellite and same issue-of-data), exact duplicates, and which messages one file has and another lacks.
"""
import argparse
import gzip
import re
import sys
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from navwatch import fetch  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--start", required=True)
ap.add_argument("--step", type=int, default=15)
ap.add_argument("--count", type=int, default=24)
ap.add_argument("--out", default=str(ROOT / "results"))
ap.add_argument("--cache", default=str(ROOT / "data" / "cache_audit"))
a = ap.parse_args()
NAMES = {"IGS": "BRDC00IGS", "DLR": "BRD400DLR", "WRD": "BRDC00WRD"}
HDR = re.compile(r"^([GE]\d\d) (\d{4}) (\d\d) (\d\d) (\d\d) (\d\d) (\d\d)")


def parse(path):
    """Return list of (sat, toc, iod, text) for each GPS/Galileo record. iod = IODE (GPS) or IODnav (Galileo)."""
    out, cur, rows = None, None, []
    with gzip.open(path, "rt", errors="replace") as f:
        lines = f.read().splitlines()
    i = 0
    while i < len(lines) and "END OF HEADER" not in lines[i]:
        i += 1
    i += 1
    while i < len(lines):
        m = HDR.match(lines[i])
        if m and m.group(1)[0] in "GE":
            n = 8
            blk = lines[i:i + n]
            toc = "%s-%s-%s %s:%s:%s" % m.groups()[1:7]
            # first orbit line (line 2) column 0 = IODE (GPS) / IODnav (Galileo)
            try:
                iod = int(float(blk[1][4:23].replace("D", "E")))
            except Exception:
                iod = -1
            rows.append((m.group(1), toc, iod, "\n".join(blk)))
            i += n
        else:
            i += 1
    return rows


def fetch_one(d, key):
    y, n = d.year, fetch.doy(d)
    name = NAMES[key]
    for suffix in ("R", "S"):
        u = f"{fetch.BKG}/BRDC/{y}/{n:03d}/{name}_{suffix}_{y}{n:03d}0000_01D_MN.rnx.gz"
        r = fetch._get([u], a.cache)
        if r:
            return r
    return None


rows = []
d = date.fromisoformat(a.start)
for _ in range(a.count):
    recs = {}
    for k in NAMES:
        p = fetch_one(d, k)
        recs[k] = parse(p) if p else None
    for k, rr in recs.items():
        if rr is None:
            rows.append(dict(day=d, file=k, available=False))
            continue
        keys = [(s, t, iod) for s, t, iod, _ in rr]
        uniq = set(keys)
        others = [set((s, t, iod) for s, t, iod, _ in recs[o]) for o in NAMES if o != k and recs[o] is not None]
        rows.append(dict(
            day=d, file=k, available=True,
            gps_records=sum(1 for s, *_ in rr if s[0] == "G"), gal_records=sum(1 for s, *_ in rr if s[0] == "E"),
            gps_sats=len({s for s, *_ in rr if s[0] == "G"}), gal_sats=len({s for s, *_ in rr if s[0] == "E"}),
            duplicates=len(keys) - len(uniq),
            only_in_this_file=len(uniq - set.union(*others)) if others else None,
            missing_vs_union=len(set.union(*[set((s, t, iod) for s, t, iod, _ in recs[o]) for o in NAMES if recs[o] is not None]) - uniq)))
    d += timedelta(days=a.step)
    print(d, flush=True)
df = pd.DataFrame(rows)
Path(a.out).mkdir(exist_ok=True)
df.to_csv(Path(a.out) / "nav_audit.csv", index=False)
av = df[df.available == True]  # noqa: E712
print(av.groupby("file")[["gps_records", "gal_records", "gps_sats", "gal_sats", "duplicates", "only_in_this_file", "missing_vs_union"]].mean().round(1))
print("days with a file missing:", df[df.available == False].groupby("file").size().to_dict())  # noqa: E712
