# Changelog

## 0.3.0

Results release. All stored 2024 results are re-run with the ICD message selection; the v0.1.0 outputs are kept in `results_v010/`.

### Changed
- 2024 test period: 31 events (was 95). The 4 to 5 September cluster, the G03 noise tail and four single-satellite events came from the old selection rule.
- README rewritten around the new results; frozen versus post-hoc choices are marked.

### Added
- 2025 run with frozen settings (`results_2025/`), including the G21 calibration gap and a late-calibration check (post-hoc).
- Second and third precise reference (GFZ, IGS) and per-satellite thresholds (`scripts/compare_sources.py`, `detect.sat_thresholds`).
- Broadcast URA/SISA check, detection lag, automatic NANU and NAGU matching (`scripts/match_notices.py`, notices in `results/`).
- User impact for a receiver in Cairo with a world map; navigation-file audit; history by satellite generation 2020 to 2025.
- ANTEX antenna offsets as an alternative to the median radial offset (`scripts/antex*.py`, `scripts/run_antex.py`); `detect.calibrate(offsets=...)`.
- BeiDou MEO/IGSO first look (`scripts/beidou*.py`, BeiDou time and constants in `kepler.py`); monthly per-satellite summary (`scripts/monthly_summary.py`).
- `scripts/review_events.py` groups the current events for the dashboard.

## 0.2.0

Review release. The stored results in `results/events.csv`, `summary.json` and `injection_sweep.csv` are still the
v0.1.0 run; `scripts/reproduce.sh` rebuilds them with the new rules (the raw 2024 data could not be downloaded
where this version was prepared).

### Fixed
- **Broadcast message selection.** v0.1.0 used, for GPS, the latest message with toe not after the epoch, for up
  to 4 h. A GPS message is valid only within half its curve-fit interval of toe (normally plus or minus 2 h), and
  it is transmitted about 2 h before toe. So v0.1.0 used messages up to 2 h past their fit interval and, at most
  epochs, an older message than a receiver would. The new default (`--selection icd`) takes the most recently
  transmitted message whose validity covers the epoch (GPS: toe plus or minus fit/2; Galileo: up to 4 h after
  toe). The old rule is kept as `--selection legacy`.
- **Persistence rule.** "Two consecutive epochs" counted rows per satellite, so two exceedances separated by a data
  gap could make an alarm. Runs now break at any gap longer than one epoch (`Protocol.contiguous`, default on;
  off reproduces v0.1.0). This setting was added after the test period had been seen.
- Fault injection failed with residuals loaded as float32 (newer pandas refuses the in-place add).
- `scripts/` used paths relative to the working directory and an undocumented `data/r_N.csv` layout; they now
  take `--data`, `--out` and `--protocol` arguments, and `scripts/reproduce.sh` runs the whole pipeline.
- README: "75 MB of download per month of data" wording.

### Added
- Review of the published events (`scripts/review_v010_events.py` → `results/events_review.csv`,
  `results/review_summary.json`): 50 of the 95 events, including 47 of the 50 cluster events of 4 to 5 September
  and the G17 8 June, G08 17 June and G23 2 September events, happened while a GPS message 3.9 h past its toe was
  in use. They are most likely artefacts of the old selection. The README tables were regrouped.
- Real-data check of the error growth outside the fit interval (`scripts/age_curve.py` →
  `results/age_curve.csv`, `results/selection_check.json`) on 28 April 2021 IGS broadcast and CODE final orbits
  for eight GPS satellites, shipped as test fixtures with their sources.
- RINEX 2 GPS navigation files are read.
- New residual columns: `since_tx_h`, `beyond_validity`, `nav_file` (the three files used), `sp3_file`; events get
  `beyond_validity_epochs`. Runs write the version and selection rule into `summary.json` and the SHA-256 of
  every input file into `manifest.json`.
- `--source` option on the command line (it existed only in the scripts).
- Dashboards: `docs/dashboard.html` (static) and `dashboard/app.py` (Streamlit, with a live detector on synthetic
  residuals). Every number comes from `results/`; tests check this.
- Tests: selection on real data, missing-message case, persistence across gaps, reproducibility of the review and
  age curve against the README, reproduction scripts on synthetic residuals, dashboards.

### Removed
- `scripts/run_detect.py` (a development helper that wrote to `/tmp`; `make_results.py` does the same).

## 0.1.0

First version.
