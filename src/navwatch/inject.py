"""Synthetic fault injection into residual series to measure detection probability and delay."""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import detect


def inject(d: pd.DataFrame, magnitude_m: float, kind: str, seed: int = 1,
           block_days: int = 5, duration_epochs: int = 24) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Add one fault per satellite per block of days. Returns (modified frame, fault table).

    kind "step": a clock offset of `magnitude_m` metres for `duration_epochs` epochs (2 h by default).
    kind "ramp": the offset grows linearly to `magnitude_m` over 6 epochs and then stays.
    Faults start at random epochs and are placed only where the satellite has data.
    """
    rng = np.random.default_rng(seed)
    out = d.copy()
    out["time"] = pd.to_datetime(out["time"])
    out["dclk"] = out["dclk"].astype("float64")   # residual files are loaded as float32
    t0 = out.time.min().normalize()
    out["block"] = ((out.time - t0).dt.days // block_days).astype(int)
    faults = []
    for (sat, blk), g in out.groupby(["sat", "block"]):
        g = g.sort_values("time")
        if len(g) < 3 * duration_epochs:
            continue
        i = int(rng.integers(duration_epochs, len(g) - 2 * duration_epochs))
        idx = g.index[i : i + duration_epochs]
        start = g.time.iloc[i]
        if kind == "step":
            shape = np.ones(len(idx))
        elif kind == "ramp":
            shape = np.clip(np.arange(1, len(idx) + 1) / 6.0, 0, 1)
        else:
            raise ValueError(kind)
        out.loc[idx, "dclk"] = out.loc[idx, "dclk"] + magnitude_m * shape
        faults.append(dict(sat=sat, start=start, end=g.time.iloc[i + duration_epochs - 1],
                           magnitude_m=magnitude_m, kind=kind))
    return out.drop(columns="block"), pd.DataFrame(faults)


def score(flagged: pd.DataFrame, faults: pd.DataFrame, epoch_s: int = 300) -> dict:
    """Detection probability and delay (minutes) for each injected fault."""
    flagged = flagged.copy()
    flagged["time"] = pd.to_datetime(flagged["time"])
    hit, delays = 0, []
    for _, f in faults.iterrows():
        w = flagged[(flagged.sat == f.sat) & (flagged.time >= f.start) & (flagged.time <= f.end)
                    & flagged.alarm]
        if len(w):
            hit += 1
            delays.append((w.time.min() - f.start).total_seconds() / 60)
    n = len(faults)
    return dict(n=n, detected=hit, prob=hit / n if n else np.nan,
                median_delay_min=float(np.median(delays)) if delays else np.nan,
                p90_delay_min=float(np.percentile(delays, 90)) if delays else np.nan)


def sweep(d: pd.DataFrame, cal: dict, magnitudes=(0.5, 1, 2, 3, 5, 10, 20), kinds=("step", "ramp"),
          p: detect.Protocol = detect.PROTOCOL) -> pd.DataFrame:
    rows = []
    for kind in kinds:
        for m in magnitudes:
            mod, faults = inject(d, m, kind)
            fl = detect.flag_epochs(detect.apply_calibration(mod, cal), cal, p)
            r = score(fl, faults)
            r.update(kind=kind, magnitude_m=m)
            rows.append(r)
    return pd.DataFrame(rows)
