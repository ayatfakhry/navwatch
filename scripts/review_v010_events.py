"""Reclassify the published v0.1.0 events (results_v010/events.csv) with the message-validity check of v0.2.0.

v0.1.0 picked, for GPS, the latest message with toe not after the epoch and kept using it up to 4 h after toe.
A GPS message is only valid within half its curve-fit interval of toe (2 h for the normal 4 h fit). An event whose
max_age_h exceeds that used a message past the end of its fit interval during the event: a receiver following the
ICD would not use it, and on real orbits the error of such a message grows to tens of metres
(tests/test_selection.py). This script needs only results_v010/events.csv; confirming that those alarms disappear needs
a re-run with `navwatch --selection icd` on the raw data.

Usage: python scripts/review_v010_events.py   -> results_v010/events_review.csv, results_v010/review_summary.json
"""
import json
import pathlib
import sys

import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from navwatch.compare import GAL_VALIDITY_S  # noqa: E402

GPS_HALF_FIT_H = 2.0     # normal GPS curve-fit interval is 4 h, centred on toe
GAL_HALF_H = GAL_VALIDITY_S / 3600.0


def classify(ev: pd.DataFrame) -> pd.DataFrame:
    ev = ev.copy()
    half = ev.sat.str[0].map({"G": GPS_HALF_FIT_H, "E": GAL_HALF_H})
    ev["message_past_validity"] = ev.max_age_h > half
    grp = []
    for _, r in ev.iterrows():
        if str(r.reference).startswith("NANU"):
            grp.append("matches a GPS NANU")
        elif str(r.reference).startswith("declared"):
            grp.append("Galileo E14/E18 (declared not usable)")
        elif r.message_past_validity:
            grp.append("message past its validity (v0.1.0 selection artefact, most likely)")
        elif r.cluster:
            grp.append("constellation cluster, message within validity")
        elif r.sat == "G03":
            grp.append("G03 noise tail")
        else:
            grp.append("unexplained single satellite")
    ev["review_group"] = grp
    return ev


def main():
    ev = pd.read_csv(ROOT / "results_v010" / "events.csv")
    out = classify(ev)
    out.to_csv(ROOT / "results_v010" / "events_review.csv", index=False)
    counts = out.review_group.value_counts().to_dict()
    summary = dict(source="results_v010/events.csv (v0.1.0 run)", events=int(len(out)), groups=counts,
                   past_validity=int(out.message_past_validity.sum()),
                   past_validity_in_cluster=int((out.message_past_validity & out.cluster).sum()),
                   past_validity_single=int((out.message_past_validity & ~out.cluster).sum()),
                   past_validity_single_list=out[out.message_past_validity & ~out.cluster][["sat", "start", "max_age_h", "peak_orbit_m", "peak_clock_m"]].to_dict("records"),
                   rule=f"GPS max_age_h > {GPS_HALF_FIT_H} h, Galileo > {GAL_HALF_H} h")
    json.dump(summary, open(ROOT / "results_v010" / "review_summary.json", "w"), indent=1, default=str)
    print(json.dumps(summary, indent=1, default=str))


if __name__ == "__main__":
    main()
