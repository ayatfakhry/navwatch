import sys, json
sys.path.insert(0, "src")
import pandas as pd
from navwatch import detect

ref_files = sys.argv[1].split(",")
test_files = sys.argv[2].split(",")
ref = pd.concat([pd.read_csv(f, usecols=["sat","time","day","dR","dA","dC","dclk","sys","health"]) for f in ref_files])
ref = ref[ref.day <= sys.argv[3]]
cal = detect.calibrate(ref)
print(json.dumps(cal["stats"], indent=1))
print({s: round(detect.threshold(cal, s), 2) for s in cal["stats"]})
test = pd.concat([pd.read_csv(f) for f in test_files])
test = test[test.day > sys.argv[3]]
d = detect.apply_calibration(test, cal)
f = detect.flag_epochs(d, cal)
ev = detect.events(f)
print(len(d), "epochs;", len(ev), "events")
print(ev.head(40).to_string() if len(ev) else "none")
f.to_pickle("/tmp/flagged.pkl"); ev.to_pickle("/tmp/ev.pkl")
