# Dashboard

Two views of the same results. Both read every number from `results/` through `dashboard/data.py`. Nothing is
typed in, and `tests/test_dashboard.py` checks this.

| | Static page | Streamlit |
| --- | --- | --- |
| Open | `docs/dashboard.html` in any browser, offline | `pip install -r requirements-dashboard.txt` then `streamlit run dashboard/app.py` |
| Event log, expired-message check, sensitivity, limits | yes | yes |
| Detector demo | JavaScript port (`static/detect.js`), checked against Python in Node | `navwatch.detect` itself |

Tabs:

- **Event log**: the 95 events of the stored run by date and peak error, grouped by `scripts/review_v010_events.py`.
- **Expired messages**: error of real GPS messages against their age (`results/age_curve.csv`), the single events
  that used an expired message, and the two selection rules side by side.
- **Sensitivity**: the fault-injection sweep (`results/injection_sweep.csv`).
- **Try the detector**: synthetic residuals at the calibrated noise level with a fault you choose. The "two single
  spikes across a data gap" case shows the v0.2.0 persistence fix: the v0.1.0 rule alarms, the new one does not.
- **Limits**: open points from the review and the README limits.

After `results/` changes (for example after `scripts/reproduce.sh`), rebuild the static page:

```
python dashboard/build_static.py
```

The test `test_static_page_in_sync` fails if you forget.
