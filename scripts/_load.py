"""Load the residual files written by build_residuals.py (data/r_1.csv, data/r_2.csv, ... by default)."""
import glob
import os
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
COLS = ["sat", "time", "day", "dR", "dA", "dC", "dclk", "sys", "health", "age_h"]
DTYPES = {"sat": "category", "sys": "category", "day": "category", "dR": "float32", "dA": "float32",
          "dC": "float32", "dclk": "float32", "age_h": "float32", "health": "int16", "accuracy": "float32"}


def load_all(data_dir: str | os.PathLike = ROOT / "data") -> pd.DataFrame:
    files = sorted(glob.glob(os.path.join(data_dir, "r_*.csv")))
    files = [f for f in files if not f.endswith("_missing.csv")]
    if not files:
        raise FileNotFoundError(f"no residual files r_*.csv in {data_dir}; run scripts/reproduce.sh first")
    extra = ["beyond_validity", "accuracy"]
    parts = []
    for f in files:
        head = pd.read_csv(f, nrows=0).columns
        parts.append(pd.read_csv(f, usecols=COLS + [c for c in extra if c in head], dtype=DTYPES))
    d = pd.concat(parts, ignore_index=True)
    for c in ("day", "sat", "sys"):
        d[c] = d[c].astype(str)
    return d


def protocol(name: str):
    """v0.2 = current detector; v0.1 = the published v0.1.0 run (persistence counted rows)."""
    import sys
    sys.path.insert(0, str(ROOT / "src"))
    from navwatch import detect
    return detect.PROTOCOL if name == "v0.2" else detect.Protocol(contiguous=False)
