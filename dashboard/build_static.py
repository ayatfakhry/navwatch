"""Build docs/dashboard.html: one self-contained page (works offline) with the results from results/ (through
dashboard/data.py) and an in-browser detector demo (dashboard/static/detect.js, checked against the Python code in
tests/test_dashboard.py).

Usage: python dashboard/build_static.py [output.html]
"""
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import data  # noqa: E402

STATIC = HERE / "static"


def payload():
    return dict(version=data.version(), status=data.status_note(), overview=data.overview(), review=data.review(),
                events=data.events(), injection=data.injection(), age=data.age_curve(), protocol=data.protocol(),
                review_notes=data.review_notes(), limits=data.readme_limits())


def script_safe(text):
    return text.replace("</", "<\\/")


TEMPLATE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>navwatch: broadcast message integrity</title><style>__CSS__</style></head><body>
<header><div class="wrap">
<h1>navwatch</h1>
<p>GPS and Galileo broadcast orbits and clocks checked against precise products every 5 minutes. Version __VERSION__.
Every number on this page is read from <code style="color:#12304f">results/</code>.</p>
<nav class="tabs" role="tablist">
<button data-tab="t1" aria-selected="true">Event log</button>
<button data-tab="t2" aria-selected="false">Expired messages</button>
<button data-tab="t3" aria-selected="false">Sensitivity</button>
<button data-tab="t4" aria-selected="false">Try the detector</button>
<button data-tab="t5" aria-selected="false">Limits</button>
</nav></div></header>
<main class="wrap">
<div class="banner" id="status"></div>

<section class="panel active" id="t1">
<h2>Event log</h2>
<div class="kpis" id="ev-kpis"></div>
<p class="src" id="ev-run"></p>
<div class="chips" id="ev-chips"></div>
<div class="card" id="ev-chart"></div>
<p id="ev-count" class="src"></p><div class="tw" id="ev-table"></div>
<p class="src">Groups from <code>scripts/review_events.py</code>. Max message age in red: past the fit interval.</p>
</section>

<section class="panel" id="t2">
<h2>How fast an expired GPS message goes wrong</h2>
<p>Every healthy GPS message of 28 April 2021 (eight satellites) compared with the CODE final orbit at every age.
A GPS message is valid within 2 h of its reference time; v0.1.0 used messages up to 4 h after it.</p>
<div class="card" id="age-chart"></div>
<div class="grid2"><div class="tw" id="age-table"></div><div><div class="card note" id="past-list"></div></div></div>
<h3>Selection rules over the same six hours</h3><div class="tw" id="sel-table"></div>
</section>

<section class="panel" id="t3">
<h2>Sensitivity: injected clock faults</h2>
<p>Synthetic faults (2 h long) added to the real residuals of the first 31 test days.</p>
<div class="card" id="inj-chart"></div><div class="tw" id="inj-table"></div>
</section>

<section class="panel" id="t4">
<h2>Try the detector</h2>
<p>Synthetic residuals drawn from the calibrated noise level, one injected fault, and the detector's rules, run in
your browser.</p>
<div class="card"><div class="row">
<label>System<select id="dm-sys"><option value="G">GPS</option><option value="E">Galileo</option></select></label>
<label>Fault<select id="dm-kind"><option value="step">step</option><option value="ramp">ramp over 30 min</option><option value="spikes">two single spikes across a data gap</option></select></label>
<label>Size (m)<input id="dm-mag" type="number" min="0" max="20" step="0.5" value="2.5"></label>
<label>Duration (h)<input id="dm-dur" type="number" min="0.1" max="6" step="0.1" value="2"></label>
<label>Persistence rule<select id="dm-rule"><option value="v0.2">v0.2.0 (consecutive in time)</option><option value="v0.1">v0.1.0 (consecutive rows)</option></select></label>
<label>Noise seed<input id="dm-seed" type="number" min="1" max="999" step="1" value="1"></label>
<label style="flex-direction:row;align-items:center;gap:6px"><input id="dm-gap" type="checkbox" style="min-width:0">data gap 3.5 to 4.5 h</label>
</div><p class="src" id="dm-proto"></p></div>
<div class="card" id="dm-chart"></div><div id="dm-out"></div>
</section>

<section class="panel" id="t5">
<h2>Limits and open questions</h2>
<h3>Reading the numbers</h3><ul class="limits" id="lim-review"></ul>
<h3>Limits (README, as written)</h3><ul class="limits" id="lim-readme"></ul>
</section>
</main>
<footer><div class="wrap">navwatch v__VERSION__. MIT licence. Built by <code>dashboard/build_static.py</code>.</div></footer>
<script>__DETECT__</script>
<script>window.DATA = __DATA__;</script>
<script>__APP__</script>
</body></html>
"""


def build(out=None):
    out = pathlib.Path(out) if out else data.ROOT / "docs" / "dashboard.html"
    html = TEMPLATE
    for k, v in (("__CSS__", (STATIC / "style.css").read_text()), ("__DETECT__", script_safe((STATIC / "detect.js").read_text())),
                 ("__APP__", script_safe((STATIC / "app.js").read_text())), ("__VERSION__", data.version()),
                 ("__DATA__", script_safe(json.dumps(payload(), separators=(",", ":"), allow_nan=False)))):
        html = html.replace(k, v)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html)
    return out


if __name__ == "__main__":
    p = build(sys.argv[1] if len(sys.argv) > 1 else None)
    print(f"wrote {p} ({p.stat().st_size / 1024:.0f} KiB)")
