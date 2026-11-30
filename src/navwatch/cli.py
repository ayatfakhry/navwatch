"""Command line entry point: python -m navwatch --start 2024-05-01 --end 2024-06-14"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from datetime import date, timedelta

import pandas as pd

from . import __version__, compare, detect, plots


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="navwatch", description=__doc__)
    ap.add_argument("--start", required=True, help="first day, YYYY-MM-DD")
    ap.add_argument("--end", required=True, help="last day, YYYY-MM-DD")
    ap.add_argument("--reference-days", type=int, default=14,
                    help="days at the start used only to calibrate noise levels (default 14)")
    ap.add_argument("--cache", default="data/cache")
    ap.add_argument("--out", default="results")
    ap.add_argument("--selection", choices=compare.RULES, default="icd",
                    help="broadcast message selection: icd (default, v0.2.0) or legacy (v0.1.0, for comparison)")
    ap.add_argument("--source", default="esa", help="precise products: esa (default), gfz or igs (GPS only)")
    a = ap.parse_args(argv)
    d0, d1 = date.fromisoformat(a.start), date.fromisoformat(a.end)
    days = [d0 + timedelta(n) for n in range((d1 - d0).days + 1)]
    ok, miss = compare.run_days(days, a.cache, source=a.source, rule=a.selection)
    cut = (d0 + timedelta(a.reference_days - 1)).isoformat()
    ref = ok[ok.day <= cut]
    cal = detect.calibrate(ref)
    d = detect.apply_calibration(ok[ok.day > cut], cal)
    fl = detect.flag_epochs(d, cal)
    ev = detect.events(fl)
    os.makedirs(a.out, exist_ok=True)
    ev.to_csv(os.path.join(a.out, "events.csv"), index=False)
    thr = {s: detect.threshold(cal, s) for s in cal["stats"]}
    files = sorted({f for v in ok.get("nav_file", pd.Series(dtype=str)).unique() for f in str(v).split(";")}
                   | set(ok.get("sp3_file", pd.Series(dtype=str))))
    manifest = {f: _sha256(os.path.join(a.cache, f)) for f in files if os.path.exists(os.path.join(a.cache, f))}
    summary = dict(version=__version__, selection=a.selection, source=a.source, protocol=detect.protocol_dict(),
                   reference_end=cut, calibration=cal["stats"], thresholds_m=thr, test_epochs=int(len(d)),
                   events=int(len(ev)), satellites=int(d.sat.nunique()), missing_epochs=int(len(miss)),
                   beyond_validity_epochs=int(d["beyond_validity"].sum()) if "beyond_validity" in d else None)
    with open(os.path.join(a.out, "manifest.json"), "w") as fh:
        json.dump(dict(version=__version__, files_sha256=manifest), fh, indent=1)
    with open(os.path.join(a.out, "summary.json"), "w") as fh:
        json.dump(summary, fh, indent=2)
    plots.summary_figure(fl, ev, os.path.join(a.out, "summary.png"), thr)
    print(json.dumps(summary, indent=2))
    return 0


def _sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


if __name__ == "__main__":
    raise SystemExit(main())
