from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from navwatch import detect, inject
from navwatch.kepler import kepler_E, sat_state
from navwatch.rinex_nav import read_nav
from navwatch.sp3 import read_sp3

FX = Path(__file__).parent / "fixtures"


def test_kepler_solves_equation():
    for e in (0.0, 0.01, 0.4):
        for M in (0.1, 1.0, 3.0, 5.5):
            E = kepler_E(M, e)
            assert abs(E - e * np.sin(E) - M) < 1e-11


def test_read_nav_parses_record():
    eph = read_nav(str(FX / "g05_nav.rnx"))
    assert len(eph) == 1
    e = eph[0]
    assert e.sat == "G05" and e.toc == datetime(2024, 5, 14)
    assert abs(e.p["sqrta"] - 5153.6139) < 1e-3
    assert e.p["week"] == 2314


def test_broadcast_matches_precise_orbit_within_few_metres():
    e = read_nav(str(FX / "g05_nav.rnx"))[0]
    times, pos, clk = read_sp3(str(FX / "mini.sp3"), "G")["G05"]
    for t, p in zip(times, pos):
        bp, _ = sat_state(e, t)
        assert np.linalg.norm(bp - p) < 5.0


def _frame(n=600, seed=0):
    rng = np.random.default_rng(seed)
    t = pd.date_range("2024-01-01", periods=n, freq="5min")
    rows = []
    for sat in ("G01", "G02", "E03"):
        rows.append(pd.DataFrame(dict(
            sat=sat, sys=sat[0], time=t, day=t.strftime("%Y-%m-%d"),
            dR=rng.normal(0, 0.15, n), dA=rng.normal(0, 0.2, n), dC=rng.normal(0, 0.2, n),
            dclk=rng.normal(0, 0.1, n), health=0, age_h=1.0)))
    return pd.concat(rows, ignore_index=True)


def test_quiet_data_raises_no_alarm():
    df = _frame()
    cal = detect.calibrate(df)
    d = detect.apply_calibration(df, cal)
    assert detect.events(detect.flag_epochs(d, cal)).empty


def test_injected_step_is_detected_and_small_fault_is_not():
    df = _frame()
    cal = detect.calibrate(df)
    base = detect.apply_calibration(df, cal)
    res = inject.sweep(base, cal, magnitudes=(0.5, 5.0), kinds=("step",))
    big = res[res.magnitude_m == 5.0].iloc[0]
    small = res[res.magnitude_m == 0.5].iloc[0]
    assert big.prob == 1.0
    assert small.prob == 0.0


def test_persistence_rule_ignores_single_epoch_spike():
    df = _frame()
    df.loc[100, "dclk"] = 50.0
    cal = detect.calibrate(_frame())
    d = detect.apply_calibration(df, cal)
    assert detect.events(detect.flag_epochs(d, cal)).empty
