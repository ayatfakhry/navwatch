"""Fault-injection sweep on the first 31 test days. Usage: python scripts/run_injection.py [--protocol v0.2|v0.1]
Writes results/injection_sweep.csv (step and ramp faults, 392 of each size)."""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
import pandas as pd  # noqa: E402

from _load import load_all, protocol  # noqa: E402
from navwatch import detect, inject  # noqa: E402

ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument("--data", default=str(ROOT / "data"))
ap.add_argument("--out", default=str(ROOT / "results" / "injection_sweep.csv"))
ap.add_argument("--ref-end", default="2024-05-14")
ap.add_argument("--test-end", default="2024-06-14")       # 31 days keeps memory low
ap.add_argument("--protocol", choices=("v0.2", "v0.1"), default="v0.2")
a = ap.parse_args()
allres = load_all(a.data)
cal = detect.calibrate(allres[allres.day <= a.ref_end])
d = detect.apply_calibration(allres[(allres.day > a.ref_end) & (allres.day <= a.test_end)], cal)
res = pd.concat([inject.sweep(d, cal, kinds=(k,), p=protocol(a.protocol)) for k in ("step", "ramp")], ignore_index=True)
res.to_csv(a.out, index=False)
print(res.round(3).to_string())
