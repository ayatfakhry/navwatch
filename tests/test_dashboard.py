"""Dashboard: values from the results files, nothing hard-coded, static page in sync, browser detector = Python."""
import json
import pathlib
import re
import shutil
import subprocess
import sys

import pandas as pd
import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "dashboard"))
import build_static  # noqa: E402
import data  # noqa: E402

SOURCES = [ROOT / "dashboard" / f for f in ("app.py", "data.py", "build_static.py", "static/app.js", "static/detect.js")]


def raw(name):
    return json.load(open(ROOT / name))


def test_values_come_from_files():
    s, r = raw("results/summary.json"), raw("results/review_summary.json")
    o = data.overview()
    assert (o["events"]["value"], o["epochs"]["value"], o["sats"]["value"]) == (s["events"], s["test_epochs"], s["satellites"])
    assert {k: v["value"] for k, v in o["thresholds"].items()} == s["thresholds_m"]
    assert {g["group"]: g["n"]["value"] for g in data.review()["groups"]} == r["groups"]
    assert data.review()["past"]["value"] == r["past_validity"]
    ev = pd.read_csv(ROOT / "results" / "events_review.csv")
    assert [e["peak_sisre_m"] for e in data.events()["rows"]] == list(ev.peak_sisre_m)
    assert data.injection()["rows"] == data.records(pd.read_csv(ROOT / "results" / "injection_sweep.csv"))
    assert data.age_curve()["selection"]["value"] == raw("results/selection_check.json")["rules"]
    assert data.protocol()["value"] == raw("results/summary.json")["protocol"] | {"contiguous": True}


def test_no_result_numbers_hard_coded():
    s = raw("results/summary.json")
    vals = [s["test_epochs"]] + [v[k] for v in s["calibration"].values() for k in ("median", "sigma")]
    vals += list(pd.read_csv(ROOT / "results" / "age_curve.csv")[["median", "p95", "max"]].values.ravel())
    vals += list(pd.read_csv(ROOT / "results" / "events.csv").peak_sisre_m)
    nums = {f"{v:.2f}" for v in vals} | {f"{v:.1f}" for v in vals if abs(v) >= 10} | {f"{int(s['test_epochs']):,}"}
    nums = {n for n in nums if n.strip("0.") and len(n.replace(".", "")) >= 3}
    for p in SOURCES:
        text = p.read_text()
        found = [n for n in nums if re.search(rf"(?<![\d.]){re.escape(n)}(?![\d])", text)]
        assert not found, f"{p.name} contains result numbers {found}"


def test_static_page_in_sync(tmp_path):
    assert build_static.build(tmp_path / "d.html").read_text() == (ROOT / "docs" / "dashboard.html").read_text(), \
        "docs/dashboard.html is stale: run python dashboard/build_static.py"


CASES = [dict(sys="G", kind="step", fault=2.5, dur=2.0, gap=None, seed=1, contiguous=True),
         dict(sys="E", kind="ramp", fault=1.5, dur=3.0, gap=[3.5, 4.5], seed=7, contiguous=True),
         dict(sys="G", kind="spikes", fault=4.0, dur=2.0, gap=[4.0, 6.0], seed=1, contiguous=True),
         dict(sys="G", kind="spikes", fault=4.0, dur=2.0, gap=[4.0, 6.0], seed=1, contiguous=False),
         dict(sys="G", kind="step", fault=2.05, dur=0.5, gap=[5.2, 5.4], seed=3, contiguous=False)]


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
@pytest.mark.parametrize("c", CASES)
def test_browser_detector_matches_python(c, tmp_path):
    cal = raw("results/summary.json")["calibration"][c["sys"]]
    thr = raw("results/summary.json")["thresholds_m"][c["sys"]]
    minutes, sisre = data.synthetic(c["sys"], 12.0, c["fault"], c["kind"], 5.0, c["dur"], c["gap"], c["seed"])
    py = data.run_detector(minutes, sisre, thr, c["contiguous"])
    p = data.protocol()["value"] | {"contiguous": c["contiguous"]}
    o = dict(hours=12, fault=c["fault"], kind=c["kind"], start=5, dur=c["dur"], gap=c["gap"], seed=c["seed"])
    script = tmp_path / "run.js"
    script.write_text(f"""const N = require({json.dumps(str(ROOT / 'dashboard' / 'static' / 'detect.js'))});
const s = N.synthetic({json.dumps(dict(median=cal['median'], sigma=cal['sigma']))}, {json.dumps(o)});
console.log(JSON.stringify({{s, r: N.detect(s.minutes, s.sisre, {thr}, {json.dumps(p)})}}));""")
    js = json.loads(subprocess.check_output(["node", str(script)]))
    assert js["s"]["minutes"] == minutes
    assert max(abs(a - b) for a, b in zip(js["s"]["sisre"], sisre)) < 1e-12
    assert js["r"]["alarm"] == py["alarm"]
    assert len(js["r"]["events"]) == len(py["events"])
    for a, b in zip(js["r"]["events"], py["events"]):
        assert (a["start"], a["end"], a["epochs"]) == (b["start"], b["end"], b["epochs"]) and abs(a["peak"] - b["peak"]) <= 0.011


def test_demo_shows_the_persistence_fix():
    minutes, sisre = data.synthetic("G", 12.0, 4.0, "spikes", 5.0, 2.0, (4.0, 6.0), 1)
    assert data.run_detector(minutes, sisre, 2.0, True)["events"] == []
    assert len(data.run_detector(minutes, sisre, 2.0, False)["events"]) == 2


def test_streamlit_app_runs():
    t = pytest.importorskip("streamlit.testing.v1")
    at = t.AppTest.from_file(str(ROOT / "dashboard" / "app.py"), default_timeout=180).run()
    assert not at.exception
    assert any("event(s)" in x.value for x in at.error)
    at.selectbox[1].set_value("spikes").run()
    at.number_input[0].set_value(4.0).run()
    assert any("No event" in x.value for x in at.success)
    at.selectbox[2].set_value("v0.1").run()
    assert any(x.value.startswith("2 event(s)") for x in at.error)
