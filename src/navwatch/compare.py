"""Compare broadcast ephemerides with precise (SP3) orbits and clocks."""
from __future__ import annotations

from datetime import date, datetime

import numpy as np
import pandas as pd

from . import fetch
from .kepler import C, gps_seconds, sat_state
from .rinex_nav import read_nav
from .sp3 import read_sp3

# SISRE weights (Montenbruck et al. 2015, MEO): radial weight and along/cross factor.
W_R = {"G": 0.98, "E": 0.98}
W_AC2 = {"G": 1 / 49.0, "E": 1 / 61.0}
MAX_AGE_S = 4 * 3600            # legacy rule (v0.1.0): toe not after t and at most 4 h old
GAL_VALIDITY_S = 4 * 3600       # Galileo: nominal validity of a navigation data set
TTX_UNKNOWN = 0.9e9             # RINEX writes 0.9999e9 when the transmission time is not known
RULES = ("icd", "legacy")


def _usable(e) -> bool:
    """Galileo: use F/NAV records, whose clock refers to the E1/E5a combination used by precise products."""
    if e.system == "E":
        return bool(int(e.p.get("source", 0)) & 2)
    return True


def _toe_time(e) -> float:
    return e.p["toe"]


def _wrap(dt: float) -> float:
    return (dt + 302400.0) % 604800.0 - 302400.0


def validity_half_s(e) -> float:
    """Half-width of the interval around toe in which a message may be used. GPS: half the curve-fit interval
    (RINEX gives it in hours; 0 or missing means the normal 4 h). Galileo: the 4 h validity."""
    if e.system == "G":
        fit_h = e.p.get("fit", 0.0) or 4.0
        return fit_h * 3600.0 / 2.0
    return GAL_VALIDITY_S


def pick(ephs: list, t: datetime, rule: str = "icd"):
    """Choose the broadcast message a receiver would have used at t. Returns (t - toe in s, message, ttx) or None.

    rule "icd" (default from v0.2.0): the most recently transmitted message (transmission time not after t) whose
    toe is within its validity interval of t: toe +- half the curve-fit interval for GPS, +- 4 h for Galileo. GPS
    transmits a data set about 2 h before its toe, so the message in use normally has toe in the future; a
    message is never used past the end of its fit interval.
    rule "legacy" (v0.1.0): the record with the latest toe not after t, up to 4 h old. For GPS this takes the
    previous data set instead of the one being transmitted, and can use it up to 2 h after its fit interval ends.
    """
    if rule not in RULES:
        raise ValueError(f"rule must be one of {RULES}")
    _, tow = gps_seconds(t)
    best = None
    for e in ephs:
        age = _wrap(tow - _toe_time(e))
        ttx = e.p.get("ttx", 0.0)
        if rule == "legacy":
            if 0 <= age <= MAX_AGE_S and (best is None or age < best[0] or (age == best[0] and ttx > best[2])):
                best = (age, e, ttx)
            continue
        if abs(age) > validity_half_s(e):
            continue
        known = 0.0 <= ttx < TTX_UNKNOWN
        since_tx = _wrap(tow - ttx) if known else age          # without ttx, fall back to toe not after t
        if since_tx < 0:
            continue
        key = (since_tx, -_toe_time(e))                         # most recent transmission, then latest toe
        if best is None or key < best[3]:
            best = (age, e, ttx, key)
    return None if best is None else best[:3]


def _rac(pos: np.ndarray, vel: np.ndarray, d: np.ndarray) -> np.ndarray:
    r = pos / np.linalg.norm(pos)
    c = np.cross(pos, vel)
    c /= np.linalg.norm(c)
    a = np.cross(c, r)
    return np.array([d @ r, d @ a, d @ c])


def compare_day(nav_path, sp3_path: str, systems: str = "GE", rule: str = "icd") -> pd.DataFrame:
    """nav_path may be one file or a list (previous, same and next day, so epochs near midnight are covered).
    rule: message selection, see pick()."""
    paths = [nav_path] if isinstance(nav_path, str) else list(nav_path)
    nav = [e for pth in paths for e in read_nav(pth, systems)]
    by_sat: dict[str, list] = {}
    for e in nav:
        if _usable(e):
            by_sat.setdefault(e.sat, []).append(e)
    sp = read_sp3(sp3_path, systems)
    rows = []
    for sat, (times, pos, clk) in sp.items():
        ephs = by_sat.get(sat)
        if not ephs or len(times) < 5:
            continue
        # velocity from central differences of the precise positions (only used to orient the frame)
        dtt = (times[2] - times[0]).total_seconds()
        vel = np.gradient(pos, axis=0) / (dtt / 2)
        for k, t in enumerate(times):
            got = pick(ephs, t, rule)
            if got is None:
                rows.append(dict(sat=sat, time=t, status="no_ephemeris"))
                continue
            age, e, ttx = got
            bp, bc = sat_state(e, t)
            dR, dA, dC = _rac(pos[k], vel[k], bp - pos[k])
            dclk = (bc - clk[k]) * C if np.isfinite(clk[k]) else np.nan
            rows.append(
                dict(sat=sat, time=t, status="ok", dR=dR, dA=dA, dC=dC, dclk_raw=dclk,
                     health=int(e.p.get("health", 0)), age_h=age / 3600.0,
                     since_tx_h=_wrap(gps_seconds(t)[1] - ttx) / 3600.0 if 0 <= ttx < TTX_UNKNOWN else np.nan,
                     beyond_validity=bool(abs(age) > validity_half_s(e)),
                     iode=int(e.p.get("iode", -1)), accuracy=e.p.get("accuracy", np.nan))
            )
    return pd.DataFrame(rows)


def add_sisre(df: pd.DataFrame) -> pd.DataFrame:
    """Remove the per-epoch, per-system clock datum (median over satellites) and compute SISRE."""
    ok = df[df.status == "ok"].copy()
    ok["sys"] = ok.sat.str[0]
    med = ok.groupby(["sys", "time"])["dclk_raw"].transform("median")
    ok["dclk"] = ok.dclk_raw - med
    wr = ok.sys.map(W_R)
    wac2 = ok.sys.map(W_AC2)
    ok["sisre"] = np.sqrt((wr * ok.dR - ok.dclk) ** 2 + wac2 * (ok.dA**2 + ok.dC**2))
    ok["orb3d"] = np.sqrt(ok.dR**2 + ok.dA**2 + ok.dC**2)
    return ok


def run_days(days: list[date], cache: str, systems: str = "GE", source: str = "esa",
             rule: str = "icd") -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (residuals, missing). `missing` lists epochs where a satellite in the precise orbit
    file had no usable broadcast ephemeris."""
    from datetime import timedelta

    ok_frames, miss_frames = [], []
    for d in days:
        navs = [fetch.get_nav(d + timedelta(k), cache) for k in (-1, 0, 1)]
        s = fetch.get_sp3(d, cache, source)
        if not navs[1] or not s:
            print(f"{d}: missing data (nav={bool(navs[1])}, sp3={bool(s)})")
            continue
        df = compare_day([n for n in navs if n], s, systems, rule)
        df["day"] = d.isoformat()
        df["nav_file"] = ";".join(n.rsplit("/", 1)[-1] for n in navs if n)   # day before, day, day after
        df["sp3_file"] = s.rsplit("/", 1)[-1]
        if df.empty or "status" not in df:
            continue
        miss_frames.append(df[df.status == "no_ephemeris"][["sat", "time", "day"]])
        if "dR" not in df:
            continue
        ok_frames.append(add_sisre(df))
    ok = pd.concat(ok_frames, ignore_index=True) if ok_frames else pd.DataFrame()
    miss = pd.concat(miss_frames, ignore_index=True) if miss_frames else pd.DataFrame()
    return ok, miss
