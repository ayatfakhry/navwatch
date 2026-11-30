"""Data layer shared by the Streamlit app and the static page. Every number is read from the repository's files
(results/, src/navwatch/detect.py, README.md) and carries its source; nothing is typed in."""
from __future__ import annotations

import json
import math
import pathlib
import re
import sys
from functools import lru_cache

import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from navwatch import __version__, detect  # noqa: E402

GROUP_ORDER = ["matches a GPS NANU", "Galileo E14/E18 (declared not usable)",
               "message past its validity (v0.1.0 selection artefact, most likely)",
               "constellation cluster, message within validity", "unexplained single satellite", "G03 noise tail"]
GROUP_SHORT = {GROUP_ORDER[0]: "NANU", GROUP_ORDER[1]: "E14/E18", GROUP_ORDER[2]: "Expired message",
               GROUP_ORDER[3]: "Cluster (valid msg)", GROUP_ORDER[4]: "Unexplained", GROUP_ORDER[5]: "G03 noise"}


def sourced(value, file, path):
    return {"value": value, "source": file, "path": path}


@lru_cache(maxsize=None)
def load(name):
    return json.loads((ROOT / name).read_text())


def version():
    return __version__


def _clean(v):
    if isinstance(v, float) and math.isnan(v):
        return None
    if isinstance(v, float):
        return round(v, 9)
    return v


def records(df):
    return [{k: _clean(v) for k, v in r.items()} for r in df.to_dict("records")]


def protocol():
    """Detector settings as defined in the code."""
    return sourced(detect.protocol_dict(), "src/navwatch/detect.py", "PROTOCOL")


def overview():
    s = load("results/summary.json")
    f = "results/summary.json"
    return dict(events=sourced(s["events"], f, "events"), epochs=sourced(s["test_epochs"], f, "test_epochs"),
                days=sourced(s["test_days_count"], f, "test_days_count"), sats=sourced(s["satellites"], f, "satellites"),
                test_days=sourced(s["test_days"], f, "test_days"), ref_days=sourced(s["reference_days"], f, "reference_days"),
                run_version=sourced(s.get("version", "0.1.0"), f, "version (absent = 0.1.0)"),
                selection=sourced(s.get("selection", "legacy"), f, "selection (absent = legacy, the v0.1.0 rule)"),
                calibration={k: dict(median=sourced(v["median"], f, f"calibration.{k}.median"),
                                     sigma=sourced(v["sigma"], f, f"calibration.{k}.sigma")) for k, v in s["calibration"].items()},
                thresholds={k: sourced(v, f, f"thresholds_m.{k}") for k, v in s["thresholds_m"].items()})


def review():
    r = load("results/review_summary.json")
    f = "results/review_summary.json"
    groups = [dict(group=g, short=GROUP_SHORT[g], n=sourced(r["groups"].get(g, 0), f, f"groups['{g}']")) for g in GROUP_ORDER]
    return dict(groups=groups, total=sourced(r["events"], f, "events"), past=sourced(r["past_validity"], f, "past_validity"),
                past_cluster=sourced(r["past_validity_in_cluster"], f, "past_validity_in_cluster"),
                past_single=sourced(r["past_validity_single_list"], f, "past_validity_single_list"),
                rule=sourced(r["rule"], f, "rule"))


def events():
    ev = pd.read_csv(ROOT / "results" / "events_review.csv")
    ev["short"] = ev.review_group.map(GROUP_SHORT)
    cols = ["sat", "start", "end", "epochs", "peak_sisre_m", "peak_clock_m", "peak_orbit_m", "health_flag_set",
            "max_age_h", "reference", "cluster", "message_past_validity", "review_group", "short"]
    return dict(rows=records(ev[cols]), source="results/events_review.csv")


def injection():
    d = pd.read_csv(ROOT / "results" / "injection_sweep.csv")
    return dict(rows=records(d), source="results/injection_sweep.csv")


def age_curve():
    d = pd.read_csv(ROOT / "results" / "age_curve.csv")
    sel = load("results/selection_check.json")
    return dict(rows=records(d), source="results/age_curve.csv",
                selection=sourced(sel["rules"], "results/selection_check.json", "rules"),
                data=sourced(sel["data"], "results/selection_check.json", "data"))


def nanu():
    d = pd.read_csv(ROOT / "results" / "gps_nanu_outages_2024.csv")
    return dict(rows=records(d.astype(str)), source="results/gps_nanu_outages_2024.csv")


def readme_limits():
    text = (ROOT / "README.md").read_text()
    block = text.split("## Limits", 1)[1].split("\n## ", 1)[0]
    return [l[2:].strip() for l in block.splitlines() if l.startswith("- ")]


def status_note():
    text = (ROOT / "README.md").read_text()
    m = re.search(r"> \*\*Status \(v[\d.]+\)\.\*\*(.*?)\n\n", text, re.S)
    return re.sub(r"\s*\n>\s*", " ", m.group(1)).strip() if m else ""


def review_notes():
    """Points about how to read the numbers. Text only, no result numbers."""
    return [
        "The event list, noise levels and injection sweep shown here are the current run in `results/` (ICD message selection). The v0.1.0 run is kept in `results_v010/`.",
        "\"Expired message\" is a classification from the message age recorded in each event. With the ICD rule no event falls in that group; "
        "the group stays in the table so the first run can be compared.",
        "The age-versus-error curve is from six hours of 2021 data for eight GPS satellites. It shows the size of "
        "the effect, not its statistics for 2024.",
        "The detector demo uses synthetic residuals drawn from the calibrated noise level. Real residuals have "
        "satellite-specific noise and correlated orbit errors.",
    ]


def synthetic(sys_="G", hours=12.0, fault_m=3.0, kind="step", start_h=5.0, dur_h=2.0, gap=None, seed=1):
    """Synthetic SISRE series around the calibrated noise of one system, with one injected clock fault.
    Same generator as dashboard/static/app.js (mulberry32 + Box-Muller), so both pages show the same series."""
    cal = load("results/summary.json")["calibration"][sys_]
    n = int(hours * 12)
    rnd = _mulberry32(seed)
    vals = []
    for i in range(n):
        u1, u2 = max(rnd(), 1e-12), rnd()
        z = math.sqrt(-2 * math.log(u1)) * math.cos(2 * math.pi * u2)
        t = i / 12.0
        f = 0.0
        if kind == "spikes":            # one exceedance just before and one just after the data gap
            if gap and i in (int(gap[0] * 12) - 1, int(gap[1] * 12)):
                f = fault_m
        elif start_h <= t < start_h + dur_h:
            f = fault_m if kind == "step" else fault_m * min(1.0, (i - int(start_h * 12) + 1) / 6.0)
        vals.append(abs(cal["median"] + cal["sigma"] * z + f))
    keep = [i for i in range(n) if not (gap and gap[0] <= i / 12.0 < gap[1])]
    return [i * 5 for i in keep], [vals[i] for i in keep]


def _mulberry32(seed):
    a = seed & 0xFFFFFFFF

    def rnd():
        nonlocal a
        a = (a + 0x6D2B79F5) & 0xFFFFFFFF
        t = a
        t = ((t ^ (t >> 15)) * (t | 1)) & 0xFFFFFFFF
        t ^= (t + (((t ^ (t >> 7)) * (t | 61)) & 0xFFFFFFFF)) & 0xFFFFFFFF
        return ((t ^ (t >> 14)) & 0xFFFFFFFF) / 4294967296
    return rnd


def run_detector(minutes, sisre, thr, contiguous=True):
    """Run navwatch.detect on a single-satellite series given in minutes and metres."""
    p = detect.Protocol(contiguous=contiguous)
    t = pd.Timestamp("2024-01-01") + pd.to_timedelta(minutes, unit="min")
    d = pd.DataFrame(dict(sat="X01", sys="G", time=t, sisre_c=sisre, dclk=sisre, dRc=0.0, dA=0.0, dC=0.0, health=0, age_h=0.0))
    cal = {"stats": {"G": {"median": 0.0, "sigma": 0.0}}}
    p2 = detect.Protocol(**{**detect.protocol_dict(p), "floor_m": thr})
    fl = detect.flag_epochs(d, cal, p2)
    ev = detect.events(fl, p2)
    evs = [] if ev.empty else [dict(start=float((r.start - t[0]).total_seconds() / 60), end=float((r.end - t[0]).total_seconds() / 60),
                                    epochs=int(r.epochs), peak=float(r.peak_sisre_m)) for _, r in ev.iterrows()]
    return dict(alarm=[bool(x) for x in fl.alarm], events=evs)
