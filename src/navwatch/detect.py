"""Fault detection on broadcast-minus-precise residuals.

Parameters are fixed in PROTOCOL below and were chosen before looking at the test period, except
`contiguous` (added in v0.2.0 after a review found that persistence counted rows, not epochs).
"""
from __future__ import annotations

from dataclasses import dataclass, asdict

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class Protocol:
    k_sigma: float = 8.0          # threshold = median + k * robust sigma of the reference window
    floor_m: float = 2.0          # never alarm below this SISRE (metres)
    min_epochs: int = 2           # consecutive 5-minute epochs required
    gap_epochs: int = 3           # merge alarms separated by up to this many epochs
    epoch_s: int = 300
    contiguous: bool = True       # v0.2.0: "consecutive" means consecutive in time (v0.1.0 counted rows)


PROTOCOL = Protocol()


def robust_sigma(x: pd.Series) -> float:
    x = x.dropna()
    return float(1.4826 * np.median(np.abs(x - np.median(x)))) if len(x) else np.nan


def calibrate(ref: pd.DataFrame, offsets: dict | None = None) -> dict:
    """Per-satellite radial offset (antenna phase centre vs centre of mass) and per-system noise level.

    The offset is the median radial difference in the reference window, or `offsets` when given (for example
    minus the ANTEX z offset, see scripts/antex.py); the noise level is then measured with those offsets."""
    off = dict(offsets) if offsets is not None else ref.groupby("sat")["dR"].median().to_dict()
    r = ref.copy()
    r["dRc"] = r.dR - r.sat.map(off)
    wr = r.sys.map({"G": 0.98, "E": 0.98})
    wac2 = r.sys.map({"G": 1 / 49.0, "E": 1 / 61.0})
    r["sisre_c"] = np.sqrt((wr * r.dRc - r.dclk) ** 2 + wac2 * (r.dA**2 + r.dC**2))
    stats = {}
    for s, g in r.groupby("sys"):
        stats[s] = dict(median=float(g.sisre_c.median()), sigma=robust_sigma(g.sisre_c),
                        clk_sigma=robust_sigma(g.dclk))
    return dict(offset=off, stats=stats)


def apply_calibration(df: pd.DataFrame, cal: dict) -> pd.DataFrame:
    d = df.copy()
    d["dRc"] = d.dR - d.sat.map(cal["offset"]).fillna(0.0)
    wr = d.sys.map({"G": 0.98, "E": 0.98})
    wac2 = d.sys.map({"G": 1 / 49.0, "E": 1 / 61.0})
    d["sisre_c"] = np.sqrt((wr * d.dRc - d.dclk) ** 2 + wac2 * (d.dA**2 + d.dC**2))
    d["time"] = pd.to_datetime(d["time"])
    return d.sort_values(["sat", "time"]).reset_index(drop=True)


def threshold(cal: dict, sys_: str, p: Protocol = PROTOCOL) -> float:
    s = cal["stats"][sys_]
    return max(p.floor_m, s["median"] + p.k_sigma * s["sigma"])


def sat_thresholds(ref: pd.DataFrame, cal: dict, p: Protocol = PROTOCOL) -> dict:
    """Per-satellite threshold from the reference window: max(floor, median + k * robust sigma) of that satellite.

    Computed after the test results were known, so it is reported as a post-hoc variant next to the shared threshold.
    """
    r = apply_calibration(ref, cal)
    out = {}
    for sat, g in r.groupby("sat"):
        if len(g) < 500:
            continue
        out[sat] = max(p.floor_m, float(g.sisre_c.median()) + p.k_sigma * robust_sigma(g.sisre_c))
    return out


def flag_epochs(d: pd.DataFrame, cal: dict, p: Protocol = PROTOCOL, sat_thr: dict | None = None) -> pd.DataFrame:
    """Add boolean columns: over (instantaneous threshold) and alarm (threshold exceeded for min_epochs in a row)."""
    d = d.copy()
    d["thr"] = d.sys.map({s: threshold(cal, s, p) for s in cal["stats"]})
    if sat_thr is not None:
        d["thr"] = d.sat.map(sat_thr).fillna(d["thr"])
    d["over"] = d.sisre_c > d.thr
    if p.contiguous:
        # a new run starts after any time gap longer than one epoch, so data gaps cannot join two exceedances
        gap = d.groupby("sat")["time"].diff().dt.total_seconds().fillna(np.inf) > 1.5 * p.epoch_s
        seg = gap.groupby(d.sat).cumsum()
        key = [d.sat, seg]
    else:
        key = [d.sat]
    # persistence on the threshold rule, per satellite (and per contiguous segment)
    run = d.groupby(key)["over"].transform(
        lambda s: s.rolling(p.min_epochs, min_periods=p.min_epochs).sum() == p.min_epochs)
    pers = run.fillna(False).astype(bool)
    # mark the whole run, not only its last epoch
    d["alarm"] = pers
    for k in range(1, p.min_epochs):
        d["alarm"] |= pers.groupby(key).shift(-k, fill_value=False)
    d["alarm"] &= d["over"]
    return d


def events(d: pd.DataFrame, p: Protocol = PROTOCOL) -> pd.DataFrame:
    """Merge flagged epochs into events and classify them."""
    rows = []
    d = d.copy()
    d["bad_health"] = d.health != 0
    d["flag"] = d.alarm
    for sat, g in d.groupby("sat"):
        g = g.sort_values("time")
        f = g[g.flag]
        if f.empty:
            continue
        start = prev = None
        buf = []
        for _, r in f.iterrows():
            if start is not None and (r.time - prev).total_seconds() / p.epoch_s > p.gap_epochs + 1:
                rows.append(_summ(sat, buf))
                buf = []
            buf.append(r)
            start, prev = (start or r.time), r.time
        rows.append(_summ(sat, buf))
    ev = pd.DataFrame(rows)
    if not ev.empty:
        ev = ev.sort_values("start").reset_index(drop=True)
    return ev


def _summ(sat: str, buf: list) -> dict:
    df = pd.DataFrame(buf)
    hb = df[df.health != 0]
    first_health = hb.time.min() if len(hb) else pd.NaT
    lead_min = (first_health - df.time.min()).total_seconds() / 60 if len(hb) else np.nan
    declared = bool((df.health != 0).any())
    return dict(sat=sat, start=df.time.min(), end=df.time.max(),
                epochs=len(df), peak_sisre_m=round(float(df.sisre_c.max()), 2),
                peak_clock_m=round(float(df.dclk.abs().max()), 2),
                peak_orbit_m=round(float(df[["dRc", "dA", "dC"]].abs().max().max()), 2),
                health_flag_set=declared,
                first_health_flag=first_health,
                alarm_lead_min=(None if np.isnan(lead_min) else round(lead_min)),
                max_age_h=round(float(df.age_h.max()), 2),
                beyond_validity_epochs=int(df["beyond_validity"].sum()) if "beyond_validity" in df else None)


def protocol_dict(p: Protocol = PROTOCOL) -> dict:
    return asdict(p)
