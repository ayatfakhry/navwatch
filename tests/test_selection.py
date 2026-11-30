"""Message selection (v0.2.0) on real data: 28 April 2021, eight GPS satellites, IGS broadcast and CODE final
orbits (tests/fixtures/SOURCES.md)."""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from navwatch import compare, detect
from navwatch.kepler import gps_seconds, sat_state
from navwatch.rinex_nav import read_nav
from navwatch.sp3 import read_sp3

FX = Path(__file__).parent / "fixtures"
ROOT = Path(__file__).resolve().parents[1]
NAV, SP3 = FX / "brdc1180_8sats.21n", FX / "cod_2021118_18h_8sats.sp3"


@pytest.fixture(scope="module")
def data():
    return read_nav(str(NAV)), read_sp3(str(SP3), "G")


def _wrap(x):
    return (x + 302400) % 604800 - 302400


def test_rinex2_reader(data):
    nav, sp = data
    assert len(nav) == 27 and {e.sat for e in nav} <= set(sp)
    assert all(e.p["fit"] in (0.0, 4.0) for e in nav) and all(26.5e6 < e.p["sqrta"] ** 2 < 26.7e6 for e in nav)


def test_gps_message_is_transmitted_about_two_hours_before_toe(data):
    nav, _ = data
    lead = np.array([_wrap(e.p["toe"] - e.p["ttx"]) / 3600 for e in nav])
    assert abs(np.median(lead) - 2.0) < 0.05


def test_error_is_small_inside_the_fit_interval_and_grows_outside(data):
    nav, sp = data
    inside, past = [], []
    for e in nav:
        if e.p["health"] != 0:
            continue
        times, pos, _ = sp[e.sat]
        for t, p in zip(times, pos):
            age = _wrap(gps_seconds(t)[1] - e.p["toe"]) / 3600
            err = np.linalg.norm(sat_state(e, t)[0] - p)
            (inside if abs(age) <= 2 else past if 3 <= age <= 4 else []).append(err)
    assert max(inside) < 6.0                       # includes the uncorrected antenna offset (about 1 m)
    assert np.median(past) > 10.0                  # 3 to 4 h after toe: the age of the v0.1.0 artefacts


def test_icd_rule_never_uses_an_expired_message(data):
    nav, sp = data
    df = compare.compare_day(str(NAV), str(SP3), "G", "icd")
    ok = df[df.status == "ok"]
    assert not ok.beyond_validity.any() and ok.age_h.abs().max() <= 2.0 + 1e-9
    assert (ok.since_tx_h >= 0).all()
    assert (ok.age_h < 0).mean() > 0.3             # the message in use usually has toe in the future


@pytest.mark.parametrize("sat", ["G05", "G13", "G21"])
def test_missing_data_set_legacy_extrapolates_icd_does_not(data, sat):
    """Remove one data set, as on days when the merged file lacks it: v0.1.0 used the previous message up to
    3.92 h after toe (the age seen in 50 of its events); v0.2.0 waits for the next transmitted one."""
    nav, sp = data
    ephs = [e for e in nav if e.sat == sat]
    toes = sorted({e.p["toe"] for e in ephs})
    gap = [e for e in ephs if e.p["toe"] != toes[1]]
    times, pos, _ = sp[sat]
    res = {}
    for rule in ("legacy", "icd"):
        out = [(np.linalg.norm(sat_state(g[1], t)[0] - p), g[0] / 3600) for t, p in zip(times, pos)
               if (g := compare.pick(gap, t, rule))]
        res[rule] = np.array(out)
    assert res["legacy"][:, 1].max() == pytest.approx(3.92, abs=0.01) and res["legacy"][:, 0].max() > 9.0
    assert res["icd"][:, 1].max() <= 2.0 and res["icd"][:, 0].max() < 3.0


def test_unknown_transmission_time_falls_back_to_toe(data):
    nav, sp = data
    e = [x for x in nav if x.sat == "G05"][0]
    import copy
    e2 = copy.deepcopy(e); e2.p["ttx"] = 0.9999e9
    t = sp["G05"][0][0]
    g = compare.pick([e2], t, "icd")
    age = _wrap(gps_seconds(t)[1] - e.p["toe"])
    assert (g is not None) == (0 <= age <= 7200)
    with pytest.raises(ValueError):
        compare.pick([e], t, "bogus")


def test_persistence_needs_consecutive_epochs_in_time():
    t = pd.date_range("2024-01-01", periods=400, freq="5min")
    df = pd.DataFrame(dict(sat="G01", sys="G", time=t, day="2024-01-01", dR=0.0, dA=0.0, dC=0.0, dclk=0.0, health=0, age_h=1.0))
    ref = df.copy(); ref["dclk"] = np.random.default_rng(0).normal(0, 0.1, len(ref))
    cal = detect.calibrate(ref)
    gappy = df.drop(index=range(101, 140)).copy()          # data gap of over 3 h
    gappy.loc[[100, 140], "dclk"] = 9.0                     # one exceedance on each side of the gap
    d = detect.apply_calibration(gappy, cal)
    assert detect.events(detect.flag_epochs(d, cal)).empty
    legacy = detect.Protocol(contiguous=False)
    assert detect.flag_epochs(d, cal, legacy).alarm.sum() == 2    # v0.1.0 counted the two rows as consecutive


def test_review_of_published_events_is_reproducible():
    subprocess.run([sys.executable, str(ROOT / "scripts" / "review_v010_events.py")], check=True, capture_output=True)
    s = json.load(open(ROOT / "results_v010" / "review_summary.json"))
    ev = pd.read_csv(ROOT / "results_v010" / "events_review.csv")
    assert s["events"] == len(ev) == 95
    assert s["past_validity"] == int(((ev.sat.str[0] == "G") & (ev.max_age_h > 2.0)).sum())
    readme = (ROOT / "README.md").read_text()
    assert f"{s['past_validity']} of the {s['events']} events" in readme
    assert f"{s['past_validity_in_cluster']} of the {int(ev.cluster.sum())} cluster events" in readme
    assert f"{s['groups']['unexplained single satellite']} single-satellite events" in readme


def test_age_curve_results_are_reproducible_and_in_readme(tmp_path):
    import importlib.util
    spec = importlib.util.spec_from_file_location("age_curve", ROOT / "scripts" / "age_curve.py")
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    fresh = m.age_curve(read_nav(str(NAV)), read_sp3(str(SP3), "G"))
    stored = pd.read_csv(ROOT / "results" / "age_curve.csv")
    pd.testing.assert_frame_equal(fresh.reset_index(drop=True), stored, check_dtype=False, atol=1e-3)
    readme = (ROOT / "README.md").read_text()
    for _, r in stored.iterrows():
        b = int(r.hour_bin)
        assert f"| {b} to {b + 1} | {int(r.n)} | {r['median']:.1f} | {r.p95:.1f} | {r['max']:.1f} |" in readme
    assert stored[stored.inside_fit_interval]["max"].max() < 4.0
    sel = json.load(open(ROOT / "results" / "selection_check.json"))["rules"]
    assert sel["icd"]["epochs_beyond_validity"] == 0 and sel == m.selection(NAV, SP3)


def test_reproduction_scripts_run_on_synthetic_residuals(tmp_path):
    rng = np.random.default_rng(1)
    t = pd.date_range("2024-05-01", "2024-05-20", freq="5min", inclusive="left")
    parts = []
    for s in ["G01", "G02", "G04", "E01", "E02"]:
        df = pd.DataFrame(dict(sat=s, time=t, dR=rng.normal(0, .1, len(t)), dA=rng.normal(0, .5, len(t)),
                               dC=rng.normal(0, .5, len(t)), dclk=rng.normal(0, .15, len(t)), sys=s[0], health=0, age_h=1.0))
        df["day"] = df.time.dt.date.astype(str)
        parts.append(df)
    d = pd.concat(parts)
    d.loc[(d.sat == "G02") & d.time.between("2024-05-17 10:00", "2024-05-17 11:00"), "dclk"] = 8.0
    data, out = tmp_path / "data", tmp_path / "out"
    data.mkdir()
    d.to_csv(data / "r_1.csv", index=False)
    run = lambda *a: subprocess.run([sys.executable, *map(str, a)], check=True, capture_output=True)  # noqa: E731
    run(ROOT / "scripts" / "make_results.py", "--data", data, "--out", out)
    ev = pd.read_csv(out / "events.csv")
    assert list(ev.sat) == ["G02"] and json.load(open(out / "summary.json"))["events"] == 1
    run(ROOT / "scripts" / "run_injection.py", "--data", data, "--out", out / "inj.csv", "--test-end", "2024-05-19")
    inj = pd.read_csv(out / "inj.csv")
    assert set(inj.kind) == {"step", "ramp"} and inj[inj.magnitude_m >= 3].prob.min() > 0.9
