"""navwatch dashboard (Streamlit).

Run from the repository root:  streamlit run dashboard/app.py
Results come from results/ through dashboard/data.py; the detector demo runs navwatch.detect live.
"""
import pathlib
import sys

import altair as alt
import pandas as pd
import streamlit as st

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import data  # noqa: E402

BLUE, ORANGE, GREY, RED, GREEN, AMBER = "#1f5fa8", "#d95f02", "#7a8696", "#b42318", "#1a7f4b", "#e6a23c"
GC = {"NANU": BLUE, "E14/E18": GREY, "Expired message": ORANGE, "Cluster (valid msg)": AMBER, "Unexplained": RED, "G03 noise": GREEN}
st.set_page_config(page_title="navwatch", layout="wide")


def src(*items):
    seen = []
    for it in items:
        lab = f"`{it}`" if isinstance(it, str) else f"`{it['source']}` → `{it['path']}`"
        if lab not in seen:
            seen.append(lab)
    st.caption("Source: " + "; ".join(seen))


O, R = data.overview(), data.review()
st.title("navwatch")
st.markdown(f"GPS and Galileo broadcast orbits and clocks checked against precise products every 5 minutes. "
            f"Version {data.version()}. Every number here is read from `results/`.")
st.warning(data.status_note())

t1, t2, t3, t4, t5 = st.tabs(["Event log", "Expired messages", "Sensitivity", "Try the detector", "Limits"])

# ------------------------------------------------------------------ events
with t1:
    k = st.columns(4)
    k[0].metric("Events in the stored run", f"{O['events']['value']:,}")
    k[1].metric("Used a GPS message past its fit interval", f"{R['past']['value']:,}")
    k[2].metric("Test days · satellites", f"{O['days']['value']} · {O['sats']['value']}")
    k[3].metric("Satellite epochs tested", f"{O['epochs']['value']:,}")
    thr = ", ".join(f"{'GPS' if s == 'G' else 'Galileo'} {v['value']:.2f} m" for s, v in O["thresholds"].items())
    st.caption(f"Stored run: version `{O['run_version']['value']}`, message selection `{O['selection']['value']}`; "
               f"test days {O['test_days']['value']}, reference {O['ref_days']['value']}. Thresholds: {thr}.")
    src(O["run_version"], O["selection"], O["thresholds"]["G"], R["past"])
    ev = pd.DataFrame(data.events()["rows"])
    ev["start"] = pd.to_datetime(ev["start"])
    names = [g["short"] for g in R["groups"]]
    pick = st.multiselect("Groups", names, default=names,
                          format_func=lambda g: f"{g} ({next(x['n']['value'] for x in R['groups'] if x['short'] == g)})")
    sel = ev[ev.short.isin(pick)]
    ch = alt.Chart(sel).mark_circle(size=70, opacity=0.8).encode(
        x=alt.X("start:T", title="event start (UTC)"),
        y=alt.Y("peak_sisre_m:Q", scale=alt.Scale(type="log"), title="peak SISRE (m, log scale)"),
        color=alt.Color("short:N", scale=alt.Scale(domain=list(GC), range=list(GC.values())), title="group"),
        tooltip=["sat", "start", "peak_sisre_m", "peak_orbit_m", "peak_clock_m", "max_age_h", "short", "reference"])
    st.altair_chart(ch.properties(height=340), width="stretch")
    src(data.events()["source"])
    st.dataframe(sel[["sat", "start", "epochs", "peak_sisre_m", "peak_orbit_m", "peak_clock_m", "max_age_h",
                      "health_flag_set", "short", "reference"]].rename(columns={"short": "group"}),
                 hide_index=True, width="stretch")

# ------------------------------------------------------------------ expired messages
with t2:
    A = data.age_curve()
    st.subheader("How fast an expired GPS message goes wrong")
    st.markdown("Every healthy GPS message of 28 April 2021 (eight satellites) compared with the CODE final orbit at "
                "every age. A GPS message is valid within 2 h of its reference time; v0.1.0 used messages up to 4 h after it.")
    a = pd.DataFrame(A["rows"])
    a["x"] = a.hour_bin + 0.5
    long = a.melt(id_vars=["x", "n", "hour_bin"], value_vars=["median", "p95", "max"], var_name="statistic", value_name="err")
    bands = pd.DataFrame([dict(x0=-2, x1=2, what="fit interval"), dict(x0=3, x1=4, what=f"age of the {R['past']['value']} events")])
    band = alt.Chart(bands).mark_rect(opacity=0.12).encode(x="x0:Q", x2="x1:Q",
            color=alt.Color("what:N", scale=alt.Scale(range=[GREEN, ORANGE]), title=""))
    lines = alt.Chart(long).mark_line(point=True).encode(
        x=alt.X("x:Q", title="hours since the message reference time (toe)"),
        y=alt.Y("err:Q", scale=alt.Scale(type="log"), title="3D orbit error (m, log scale)"),
        strokeDash=alt.StrokeDash("statistic:N", sort=["median", "p95", "max"]),
        tooltip=["hour_bin", "statistic", alt.Tooltip("err:Q", format=".1f"), "n"])
    st.altair_chart((band + lines).resolve_scale(color="independent").properties(height=340), width="stretch")
    src(A["source"], A["data"])
    c1, c2 = st.columns(2)
    c1.dataframe(a[["hour_bin", "n", "median", "p95", "max", "inside_fit_interval"]], hide_index=True, width="stretch")
    with c2:
        st.info(f"{R['past']['value']} of {R['total']['value']} events happened while a message past its fit interval "
                f"was in use (rule: {R['rule']['value']}); {R['past_cluster']['value']} of them are in the 4 to 5 "
                f"September cluster. The single-satellite ones:\n\n" +
                "\n".join(f"- **{p['sat']}** from {p['start']}: orbit error {p['peak_orbit_m']:.1f} m, clock "
                          f"{p['peak_clock_m']:.2f} m, message age {p['max_age_h']:.2f} h" for p in R["past_single"]["value"]))
        src(R["past"], R["past_cluster"], R["past_single"])
    st.markdown("**Selection rules over the same six hours**")
    st.dataframe(pd.DataFrame(A["selection"]["value"]).T, width="stretch")
    src(A["selection"])

# ------------------------------------------------------------------ sensitivity
with t3:
    st.subheader("Sensitivity: injected clock faults")
    st.markdown("Synthetic faults (2 h long) added to the real residuals of the first 31 test days.")
    inj = pd.DataFrame(data.injection()["rows"])
    inj["detected_pct"] = 100 * inj.prob
    ch = alt.Chart(inj).mark_line(point=True).encode(
        x=alt.X("magnitude_m:Q", scale=alt.Scale(type="log"), title="injected clock fault (m, log scale)"),
        y=alt.Y("detected_pct:Q", title="faults detected (%)"),
        color=alt.Color("kind:N", scale=alt.Scale(domain=["step", "ramp"], range=[BLUE, ORANGE])),
        tooltip=["kind", "magnitude_m", "n", alt.Tooltip("detected_pct:Q", format=".1f"), "median_delay_min"])
    rule = alt.Chart(pd.DataFrame({"t": [O["thresholds"]["G"]["value"]]})).mark_rule(strokeDash=[4, 3], color=GREY).encode(x="t:Q")
    st.altair_chart((ch + rule).properties(height=320), width="stretch")
    src(data.injection()["source"], O["thresholds"]["G"])
    st.dataframe(inj.drop(columns="detected_pct"), hide_index=True, width="stretch")

# ------------------------------------------------------------------ detector demo
with t4:
    st.subheader("Try the detector")
    st.markdown("Synthetic residuals drawn from the calibrated noise level, one injected fault, and `navwatch.detect` run live.")
    c = st.columns(4)
    sys_ = c[0].selectbox("System", ["G", "E"], format_func=lambda s: "GPS" if s == "G" else "Galileo")
    kind = c[1].selectbox("Fault", ["step", "ramp", "spikes"],
                          format_func={"step": "step", "ramp": "ramp over 30 min", "spikes": "two single spikes across a data gap"}.get)
    mag = c[2].number_input("Size (m)", 0.0, 20.0, 2.5, 0.5)
    dur = c[3].number_input("Duration (h)", 0.1, 6.0, 2.0, 0.1)
    c = st.columns(3)
    rule_ = c[0].selectbox("Persistence rule", ["v0.2", "v0.1"],
                           format_func={"v0.2": "v0.2.0 (consecutive in time)", "v0.1": "v0.1.0 (consecutive rows)"}.get)
    seed = int(c[1].number_input("Noise seed", 1, 999, 1, 1))
    gap_on = c[2].checkbox("Data gap 3.5 to 4.5 h")
    gap = (4.0, 6.0) if kind == "spikes" else ((3.5, 4.5) if gap_on else None)
    thr = O["thresholds"][sys_]["value"]
    minutes, sisre = data.synthetic(sys_, 12.0, mag, kind, 5.0, dur, gap, seed)
    res = data.run_detector(minutes, sisre, thr, contiguous=rule_ == "v0.2")
    p = data.protocol()
    st.caption(f"Detector settings: {p['value']['min_epochs']} consecutive epochs over the threshold, alarms less than "
               f"{p['value']['gap_epochs'] + 1} epochs apart merged. Threshold {thr:.2f} m.")
    src(p, O["thresholds"][sys_])
    df = pd.DataFrame(dict(h=[m / 60 for m in minutes], sisre=sisre, alarm=res["alarm"]))
    df["seg"] = (df.h.diff().fillna(0) > 0.14).cumsum()
    base = alt.Chart(df).mark_line(color=BLUE, strokeWidth=1.3).encode(
        x=alt.X("h:Q", title="time (h)", scale=alt.Scale(domain=[0, 12])), y=alt.Y("sisre:Q", title="SISRE (m)"), detail="seg:N")
    pts = alt.Chart(df[df.alarm]).mark_circle(color=RED, size=40).encode(x="h:Q", y="sisre:Q")
    thr_l = alt.Chart(pd.DataFrame({"y": [thr]})).mark_rule(color=RED, strokeDash=[5, 4]).encode(y="y:Q")
    st.altair_chart((base + pts + thr_l).properties(height=300), width="stretch")
    if res["events"]:
        st.error(f"{len(res['events'])} event(s): " + "; ".join(
            f"{e['start'] / 60:.2f} h to {e['end'] / 60:.2f} h, {e['epochs']} epoch(s), peak {e['peak']:.2f} m" for e in res["events"]))
    else:
        st.success("No event.")

# ------------------------------------------------------------------ limits
with t5:
    st.subheader("Reading the numbers")
    for s in data.review_notes():
        st.markdown(f"- {s}")
    st.subheader("Limits (README, as written)")
    for s in data.readme_limits():
        st.markdown(f"- {s}")
