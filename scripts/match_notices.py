"""Match events to published notices: GPS NANUs (Celestrak) and Galileo NAGUs (GSC archive).

Galileo outage windows are built from the NAGU list: an "unavailable until further notice" notice opens a window that
the next "usable" notice for the same satellite closes; planned outages and manoeuvres use the dates in the subject
(whole days); short-term outage notices cover their start day. E14 and E18 are covered by the standing notice 2021008.
Windows are padded by 3 hours. Output: the events file with columns notice, notice_source added.
"""
import argparse
import re
import sys
from pathlib import Path

import pandas as pd

ap = argparse.ArgumentParser()
ap.add_argument("--events", required=True)
ap.add_argument("--nanu", required=True)
ap.add_argument("--out", required=True)
a = ap.parse_args()
R = Path(__file__).resolve().parents[1] / "results"
PAD = pd.Timedelta(hours=3)
ev = pd.read_csv(a.events, parse_dates=["start", "end"])
nanu = pd.read_csv(a.nanu, parse_dates=["start", "end"])
nag = pd.read_csv(R / "galileo_nagu.csv", parse_dates=["start_utc", "published_utc"])
sv = dict(pd.read_csv(R / "galileo_sat_map.csv").values)
nag["type"] = nag["type"].fillna("")
nag["subject"] = nag["subject"].fillna("")
nag["sat"] = nag.gsat.map(sv)
win = []   # (sat, start, end, nagu, type)
FAR = pd.Timestamp("2100-01-01")
for s, g in nag.dropna(subset=["sat"]).groupby("sat"):
    g = g.sort_values("start_utc")
    for _, r in g.iterrows():
        t = r.type
        if t.startswith("UNPLANNED UNAVAILABLE UNTIL FURTHER NOTICE"):
            later = g[(g.start_utc > r.start_utc) & g.type.str.contains("USABLE")]
            end = later.start_utc.min() if len(later) else FAR
            win.append((s, r.start_utc, end, r.nagu, "unplanned unavailable"))
        elif t.startswith(("PLANNED OUTAGE", "PLANNED MANOEUVRE")) or t.startswith("UNPLANNED") or "SHORT TERM OUTAGE" in t:
            m = re.findall(r"\d{4}-\d{2}-\d{2}", r.subject)
            end = pd.Timestamp(m[-1]) + pd.Timedelta(days=1) if m else r.start_utc + pd.Timedelta(days=1)
            win.append((s, r.start_utc, end, r.nagu, t.lower()))
for s in ("E14", "E18"):
    win.append((s, pd.Timestamp("2021-02-18 09:30"), FAR, 2021008, "standing: unavailable"))
win = pd.DataFrame(win, columns=["sat", "start", "end", "nagu", "type"])
notice, src = [], []
for _, r in ev.iterrows():
    if r.sat[0] == "G":
        o = nanu[(nanu.sat == r.sat) & (nanu.start - PAD <= r.end) & (nanu.end + PAD >= r.start)]
        notice.append(f"NANU {o.nanu.iloc[0]} ({o.type.iloc[0]})" if len(o) else "none found")
        src.append("celestrak.org/GPS/NANU")
    else:
        o = win[(win.sat == r.sat) & (win.start - PAD <= r.end) & (win.end + PAD >= r.start)]
        notice.append(f"NAGU {o.nagu.iloc[0]} ({o.type.iloc[0]})" if len(o) else "none found")
        src.append("gsc-europa.eu NAGU archive")
ev["notice"], ev["notice_source"] = notice, src
ev.to_csv(a.out, index=False)
print(ev.groupby(ev.sat.str[0]).notice.apply(lambda s: s.str.slice(0, 18).value_counts()).to_string())
print(ev[ev.notice == "none found"][["sat", "start", "end", "peak_sisre_m", "health_flag_set"]].to_string())
