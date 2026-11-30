"""Group the events of the current run (results/events_matched.csv) by what explains them. Writes results/events_review.csv
and results/review_summary.json, which the dashboard reads. The groups of the v0.1.0 review that no longer occur stay in
the table with zero events, so the two runs can be compared (results_v010/review_summary.json)."""
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
ev = pd.read_csv(ROOT / "results" / "events_matched.csv")
GPS_HALF, GAL_HALF = 2.0, 4.0


def group(r):
    if str(r.notice).startswith("NANU"):
        return "matches a GPS NANU"
    if "NAGU 2021008" in str(r.notice):
        return "Galileo E14/E18 (declared not usable)"
    return "unexplained single satellite"


ev["review_group"] = ev.apply(group, axis=1)
ev["message_past_validity"] = [(r.max_age_h > (GPS_HALF if r.sat[0] == "G" else GAL_HALF)) for r in ev.itertuples()]
cols = ["sat", "start", "end", "epochs", "peak_sisre_m", "peak_clock_m", "peak_orbit_m", "health_flag_set", "first_health_flag",
        "alarm_lead_min", "max_age_h", "reference", "cluster", "message_past_validity", "review_group"]
ev[cols].to_csv(ROOT / "results" / "events_review.csv", index=False)
ALL = ["matches a GPS NANU", "Galileo E14/E18 (declared not usable)", "message past its validity (v0.1.0 selection artefact, most likely)",
       "constellation cluster, message within validity", "unexplained single satellite", "G03 noise tail"]
counts = {g: int((ev.review_group == g).sum()) for g in ALL}
past = ev[ev.message_past_validity]
summary = dict(source="results/events_matched.csv (v0.2.0 run, ICD message selection)", events=int(len(ev)), groups=counts,
               past_validity=int(len(past)), past_validity_in_cluster=int(past.cluster.sum()),
               past_validity_single=int((~past.cluster).sum()),
               past_validity_single_list=[dict(sat=r.sat, start=str(r.start), max_age_h=r.max_age_h, peak_orbit_m=r.peak_orbit_m,
                                               peak_clock_m=r.peak_clock_m) for r in past[~past.cluster].itertuples()],
               rule=f"GPS max_age_h > {GPS_HALF} h, Galileo > {GAL_HALF} h")
(ROOT / "results" / "review_summary.json").write_text(json.dumps(summary, indent=1))
print(summary["groups"], summary["past_validity"])
