# navwatch

Navigation-message integrity watchdog for GPS and Galileo.

Every satellite broadcasts its own orbit and clock. A receiver trusts that message. `navwatch` checks it after the fact: it propagates the broadcast ephemeris with its own implementation of the ICD equations, compares it with the final precise orbits and clocks from the ESA analysis centre every 5 minutes, and writes a log of every satellite and time span where the broadcast message was wrong by more than a set limit, including whether the satellite's own health flag said so.

![Summary](results/summary.png)

> **Status (v0.3.0).** The results below were re-run with the corrected message selection (ICD rule: a GPS message is
> used only within its fit interval). v0.1.0 had kept using a GPS message up to 4 h after its reference time, 2 h past the
> end of its fit interval. That produced 50 of the 95 events of the first run (including 47 of the 50 cluster events of
> 4 to 5 September). With the corrected rule the 2024 test period has 31 events, and the September cluster is gone.
> The v0.1.0 numbers are kept in the section "The v0.1.0 run and its review" and in `results_v010/`. See CHANGELOG.md.

## Install and run

```
pip install -e .
pytest -q
navwatch --start 2024-05-01 --end 2024-06-14 --out results   # any date range; the first 14 days are the reference
navwatch ... --selection legacy                               # the v0.1.0 message selection, for comparison
scripts/reproduce.sh                                          # rebuild results/ for May to September 2024
```

Data is downloaded on first run from open servers (BKG for broadcast RINEX 3 navigation files, ESA for the final multi-GNSS SP3 products). No account is needed. A Dockerfile is included. One month of data is about 75 MB to download. Each run writes `summary.json` (version, selection rule, settings) and `manifest.json` (SHA-256 of every input file).

Dashboard: `docs/dashboard.html` opens in any browser; `streamlit run dashboard/app.py` adds a live detector you can feed with your own fault (see `dashboard/README.md`). Every number on both comes from the files in `results/`.

## Method

1. Read the RINEX 3 navigation files of the day before, the day itself and the day after (so epochs near midnight have a message). Galileo uses F/NAV records, whose clock refers to the E1/E5a combination that the precise products use. GPS uses the L1/L2 combination.
2. For each 5-minute epoch of the precise file, take the message a receiver would be using: the most recently transmitted one (transmission time not after the epoch) whose validity covers the epoch. For GPS that is reference time (toe) plus or minus half the curve-fit interval, normally 2 h; for Galileo, 4 h after toe. A GPS message is broadcast about 2 h before its toe, so the message in use usually has its toe in the future. Propagate it to ECEF position and clock. (v0.1.0 took the latest toe not after the epoch and up to 4 h old; `--selection legacy` keeps that rule.) RINEX 2 GPS navigation files are read too.
3. Express the orbit error in radial, along-track and cross-track components. Remove the per-epoch median clock difference between all satellites of a system (the two products use different time references).
4. Compute SISRE with the usual MEO weights: sqrt((0.98 R - c dt)^2 + (A^2 + C^2) / 49) for GPS, with 61 instead of 49 for Galileo.
5. Subtract each satellite's median radial offset measured in a reference window. This removes the constant difference between the antenna phase centre (broadcast) and the centre of mass (precise). Antenna calibration files are not used.
6. Alarm when SISRE exceeds max(2 m, median + 8 robust sigma) for two consecutive epochs. Merge alarms less than 4 epochs apart into events. Consecutive means 5 minutes apart: since v0.2.0 a data gap breaks the run (v0.1.0 counted rows, so two exceedances on either side of a gap could make an alarm).

The settings are in `navwatch/detect.py` (`PROTOCOL`) and were fixed before the test period was run, except the gap rule above, added in v0.2.0 after review.

## Results

Everything here comes from files in `results/` (2024) and `results_2025/` (2025). "Frozen" means the settings were fixed before the
data was looked at; "post-hoc" means they were added or changed after seeing results. Both are marked.

### 2024 test period, corrected selection (v0.2.0 rules)

Reference window 2024-05-01 to 2024-05-14 (sets noise levels and radial offsets). Test window 2024-05-15 to 2024-09-30 (139 days,
56 satellites, 2,241,763 satellite epochs). Median SISRE of healthy satellites after calibration: 0.08 m for Galileo, 0.22 m for GPS.

The detector raised **31 events** (`results/events.csv`, matched with notices in `results/events_matched.csv`):

| Group | Events | What it is |
| --- | --- | --- |
| Matches a GPS NANU | 11 | G17 17 May (NANU 2024022), G07 27 May to 2 June (NANU 2024030, 8 events, one with a 34 km clock error while the satellite was flagged unusable), G29 15 Aug (NANU 2024040), G17 18 Sep (NANU 2024044). |
| Galileo E14 and E18 | 11 | Listed as not usable since NAGU 2021008 (wrong orbits), so their messages carry the unhealthy flag. Kept in the log for completeness. |
| No notice found | 9 | 8 small GPS events (2.1 to 4.4 m: G20, G15, G21, G17 and others, see the CSV) and E12 on 21 July (29.8 m clock error, no health flag, no NAGU found). |

What changed from the v0.1.0 run: the 4 to 5 September cluster (50 events), the G03 noise tail (19 events) and four of the single-satellite
events disappeared. They were artefacts of the old selection rule. (Nothing in the navigation file was missing: the earlier suggestion that
the merged file lacked messages was wrong. The old rule used the previous message past its fit interval; see `results/nav_audit.csv`.)
This correction was made after seeing the first results, so it is post-hoc.

**Per-satellite threshold (post-hoc).** A threshold of max(2 m, median + 8 robust sigma) per satellite equals the 2 m floor for every satellite
in this run, so a per-satellite threshold changes nothing. It is in `detect.sat_thresholds` for other data.

**Second and third precise reference** (`scripts/compare_sources.py`, `results/events_by_source.csv`, `results/source_comparison.json`). GFZ final products
(GPS and Galileo) give 35 events and see 30 of the 31 ESA events. The IGS combined product (GPS only, 15 min) gives 14 events. Median SISRE differs by
1.7 cm (GFZ) and 1.2 cm (IGS) from ESA, so the events are not an artefact of one analysis centre.

**Sensitivity** (injected faults, `results/injection_sweep.csv`, 2-hour step or 30-minute ramp, first 31 test days): 3 m and larger are detected about 100%,
2 m about 70%, below 2 m not detected. The 2 m floor is a choice, not a limit of the data.

### 2025 run with frozen settings

Reference 2025-05-01 to 2025-05-14, test 2025-05-15 to 2025-09-30, same code and settings as 2024, no tuning (`results_2025/`).
The detector raised 376 raw events. 319 of them are G21, which has no data in the reference window, so it has no calibrated offset: its alarms
are a calibration gap, not a signal. A post-hoc check calibrating G21 on its first 7 days (`scripts/late_calibration.py`) leaves 0 events (median 0.25 m).
Of the remaining events 46 are E14 and E18; 10 match GPS NANUs (G26 in June, G20 on 3 to 4 July, G01 and G16 in September), and E11 on 1 August
(62 m, no NAGU found) is the one unexplained large event.

### Does the real error stay inside the broadcast accuracy (URA / SISA)?

`scripts/ura_check.py`, `results/ura_check.json`. The median real error is 11% of the broadcast URA for GPS and 2.4% of SISA for Galileo. Only E12 on 21 July 2024
exceeded 4.42 x SISA (14 epochs) in 2024; none in 2025.

### How fast the alarm comes (detection lag)

`scripts/detection_lag.py`, `results/detection_lag.csv`, `results_2025/detection_lag.csv`. Most events were already declared by the satellite
(health flag or Galileo SISA = NAPA) before the alarm. Two GPS health flags came 75 minutes after the error started. E12 (2024) and E11 (2025) were never health-flagged;
their accuracy field switched to NAPA 70 and 30 minutes later. 8 small GPS events were never declared at all.

### What it means for a user in Cairo

`scripts/user_impact.py`, `results/user_impact_cairo.csv`, `results/user_impact_map.png` (and `results_2025/`). For each event of 3 m or more the satellite error is turned into the
range error seen by a receiver and the position shift a plain least-squares fix would show with the real GPS and Galileo satellites above 10 degrees
(one bad range, no RAIM: a worst case). Only minutes where the satellite was visible from Cairo and not already declared bad count.
2024: 3 of 26 events qualify, with at most 7.5 m range error and 2 m position shift (G15 on 21 August). 2025: 1 of 46 (G21 on 2 July, 2.2 m range, 0.5 m position).
The largest events (G07 34 km, E18 89.6 m, G29 100 m) were already declared unhealthy. E12 (30 m, undeclared) was below the horizon for Cairo.
The map shows only a latitude and longitude grid with city dots; no coastlines.

### Navigation file audit

`scripts/nav_audit.py`, `results/nav_audit.csv`. 18 sampled days of 2024, three open daily files from BKG (BRDC00IGS, BRD400DLR, BRDC00WRD): all three carry every
GPS and Galileo satellite on every sampled day and none was missing. They differ in the number of records. Duplicate counts include legitimate repeats
(Galileo I/NAV and F/NAV were not separated), so treat message-level differences as preliminary.

### Antenna calibration (ANTEX) instead of median subtraction

`scripts/antex.py`, `scripts/antex_check.py`, `scripts/run_antex.py`, `results/antex_vs_median_offset.csv`, `results/antex_run.json` (post-hoc variant). The median radial offset of each satellite
from the reference window matches minus the ionosphere-free z offset of the IGS ANTEX file (igs20.atx) closely for GPS (31 satellites, correlation -0.997, the
two differ by 0.02 to 0.1 m per satellite) and with a constant 0.19 m gap for Galileo (25 satellites, spread 0.09 m): the median offset is 0.8 to 0.9 m,
ANTEX gives 0.95 to 1.15 m. The cause of the Galileo gap is not established. Running the detector with ANTEX offsets instead of the medians gives the same 31 events
for 2024 (only 5-minute shifts at the edges of 7 events). Median Galileo SISRE rises from 0.08 to 0.21 m because of that gap; GPS stays 0.22 m. So ANTEX can replace
the reference-window offset (no reference window needed for the offset) but only the z offset is used, and Galileo has the 0.19 m gap.

### BeiDou (experimental)

`scripts/beidou.py`, `scripts/beidou_analyze.py`, `results/beidou_summary.json`, `results/beidou_events.csv`, `results/beidou_per_satellite.csv`. BDS-2/BDS-3 MEO and IGSO satellites (37), same 2024 reference and test windows, ESA final reference,
broadcast B1I/B3I messages from the BKG file (one message per hour, valid 1 h around toe, BeiDou time and Earth rotation rate). GEO satellites are not covered (their orbit formula needs an
extra rotation that is not implemented). Orbits behave as expected: radial offset about 1.2 m (antenna), along and cross-track within about 0.5 m.
Clocks do not: each satellite carries a constant offset of several metres (median 6.8 m) between its broadcast clock (B3I) and the precise clock, so it is removed per satellite from the reference window
(unlike GPS and Galileo, where no per-satellite clock offset is removed). With that, the median SISRE is 0.40 m (BDS-3 0.38 m, BDS-2 0.47 m), about twice GPS. The unchanged detector settings
raise 540 events, but 508 of them are below 5 m, mostly clock excursions (78%) on a handful of satellites (C11, C12, C06, C14), and 12 have the health flag set.
11 events reach 10 m or more, including values of 346 km (C09 on 19 May, flagged unhealthy) and 39,000 km (C24) that look like broken messages. So BeiDou runs, but the
numbers say the 2 m floor is too tight for BeiDou clocks here and the clock bias handling is unvalidated. Treat these results as a first look, not an integrity finding. The BeiDou residual file is not stored (180 MB; rebuild with the two scripts).

### Monthly per-satellite summary

`scripts/monthly_summary.py`, `results/monthly_per_satellite.csv` (2024) and `results_2025/monthly_per_satellite.csv`: median, 95th percentile, maximum SISRE and event count per satellite and month.
The 2025 file leaves out satellites without reference-window calibration (G21), so it counts 57 events, not the 376 raw ones.

### History by satellite generation, 2020 to 2025

`scripts/history.py`, `results/history_by_generation.csv`. One 10-day window each May (after 2 days of calibration). Galileo FOC has about 0.07 m median error every year.
GPS blocks IIF and IIR-M go from 0.3 to 0.4 m in 2020-2023 to 0.2 m in 2024-2025, and GPS III from about 0.7 m (2021-2023) to 0.2 m. The cause of this step between 2023 and 2024 is not
established (broadcast, reference product or pipeline). One window per year can miss events.

### The v0.1.0 run and its review

The first run (v0.1.0 message selection) raised 95 events (`results/events.csv`, with peak errors, health flags and a reference column). I compared every event with the published notices: the GPS NANU archive (celestrak.org/GPS/NANU/2024, outage windows in `results/gps_nanu_outages_2024.csv`) and the Galileo NAGU archive and constellation page of the European GNSS Service Centre.

| Group | Events | What it is |
| --- | --- | --- |
| Matches a GPS NANU | 11 | G17 on 17 May (NANU 2024022/23/25), G07 on 27 May to 3 June (NANU 2024030, 7 events, one with a 34 km clock error while declared unusable), G23 on 28 June (NANU 2024036, 2.2 km orbit error), G29 on 15 to 16 August (NANU 2024040), G17 on 18 September (NANU 2024044, 68 m). All have the health flag set. |
| Galileo E14 and E18 | 6 | These two satellites have been listed as not usable since NAGU 2021008 (they are in the wrong orbits). Their messages carry the unhealthy flag. They are not integrity findings and are kept in the log for completeness. |
| Expired GPS message in use (v0.1.0 artefact, most likely) | 50 | 47 of the 50 cluster events (23 GPS satellites, 4 Sep 06:45 to 5 Sep 05:45 UTC) and three single events: G17 on 8 June (orbit error 44 m), G08 on 17 June (25 m), G23 on 2 September (24 m). In all of them the message in use was 3.9 h past its toe, so 1.9 h past the end of its fit interval, and the error is in the orbit, not the clock. v0.1.0 reported the cluster as "ephemerides not refreshed on time"; more likely the merged navigation file lacked one message per satellite and v0.1.0 kept extrapolating the previous one, which a receiver would not do. |
| Cluster, message within its fit interval | 3 | The rest of the 4 to 5 September cluster. |
| No notice found, single satellite | 6 | 6 single-satellite events: G20 on 3 June, E12 on 21 July (30 m clock error, no health flag), G21 on 10 Aug, G15 on 21 Aug, G27 twice on 22 Sep. |
| G03, small | 19 | Clock error of 2 to 3 m for under two hours, repeatedly. G03 has the largest noise of all satellites, so these are mostly the noise tail of one satellite crossing a threshold shared by all. |

Grouping: `results/events_review.csv` and `results/review_summary.json`. So of the 95 events, 17 are expected from published notices or known unusable satellites, 50 used an expired message, 19 are one noisy satellite, 3 are the rest of the cluster and 6 are unexplained single-satellite events. Whether the 50 disappear with the ICD rule has to be checked by re-running on the 2024 data. A satellite-specific threshold would very likely remove most of the G03 events. It was not added after seeing the results.

### How fast an expired message goes wrong (real data)

Every healthy GPS message of 28 April 2021 for eight satellites, compared with the CODE final orbit over six hours, at every age (`scripts/age_curve.py`, `results/age_curve.csv`, data in `tests/fixtures`). 3D orbit error in metres, including about 1 m of uncorrected antenna offset:

| Hours since toe | Epochs | Median | 95th percentile | Max | Inside fit interval |
| --- | --- | --- | --- | --- | --- |
| -6 to -5 | 12 | 258.4 | 324.8 | 332.1 | no |
| -5 to -4 | 12 | 115.7 | 168.8 | 175.3 | no |
| -4 to -3 | 108 | 20.5 | 49.8 | 62.9 | no |
| -3 to -2 | 108 | 4.0 | 11.9 | 20.2 | no |
| -2 to -1 | 216 | 1.7 | 2.2 | 2.5 | yes |
| -1 to 0 | 216 | 1.7 | 2.2 | 2.6 | yes |
| 0 to 1 | 313 | 1.8 | 2.6 | 3.2 | yes |
| 1 to 2 | 312 | 1.7 | 2.4 | 3.6 | yes |
| 2 to 3 | 224 | 3.0 | 10.7 | 21.0 | no |
| 3 to 4 | 216 | 14.4 | 44.2 | 67.8 | no |
| 4 to 5 | 117 | 25.1 | 93.0 | 124.4 | no |
| 5 to 6 | 108 | 46.1 | 188.1 | 245.3 | no |
| 6 to 7 | 9 | 63.6 | 212.5 | 256.3 | no |

Inside the fit interval the error stays under 4 m; 3 to 4 h after toe, the age of the 50 events above, the median is already 14 m and the worst case 68 m. Over the same six hours the ICD rule never used a message outside its validity; the v0.1.0 rule did so for 1 epoch (`results/selection_check.json`). When one message is removed, as when a merged file lacks it, the v0.1.0 rule reaches 3.92 h of age and 10 to 44 m of error on three satellites, and the ICD rule stays within 2 h and 3 m (`tests/test_selection.py`).

### Sensitivity: injected faults

Real faults are rare, so detection power was measured on the first 31 test days (15 May to 14 June) by adding synthetic clock faults (2 hours long, either a step or a ramp over 30 minutes) to the residuals, 392 faults for each size and type (`results/injection_sweep.csv`). The 0.5 m and 1 m rows show only natural events that fell into the windows.

| Fault size (m) | Step: detected | Ramp: detected, median delay |
| --- | --- | --- |
| 0.5 and 1 | about 1% | about 1% |
| 2 | 71% | 69%, 25 min |
| 3 | 99.7% | 100%, 20 min |
| 5 | 99.7% | 100%, 10 min |
| 10 | 100% | 100%, 5 min |

The 2 m floor is a choice, not a limit of the data: below it the detector does not alarm. A fault smaller than about 2 m will not be seen reliably.

## Limits

- Precise products are the reference, not ground truth. Final products come out about two weeks after the fact, so this is an audit tool; the scheduled near-real-time job (rapid products, 3-hourly) has about a day of delay.
- The ICD selection was validated on GPS data only (six hours, eight satellites in `tests/fixtures`) plus the 2024 and 2025 runs. The Galileo rule (use until 4 h after toe, never before transmission) follows the Galileo OS SIS ICD.
- Three precise sources (ESA, GFZ, IGS) and two periods (2024 and 2025). Small GPS events of 2 to 4 m have no notice and are not proven to be faults.
- By default the radial offset is removed per satellite from the reference window. The ANTEX variant (z offset only) gives the same 2024 events, with a 0.19 m Galileo gap.
- Frozen before data: the detector settings and the 2025 run. Post-hoc: the persistence rule (contiguous epochs), the corrected selection rule, the per-satellite threshold, and the late G21 calibration.
- A first version also had a CUSUM drift rule. It alarmed on ordinary clock behaviour in the test period and was removed after seeing test output, so the settings are not a clean pre-registration in the strict sense.
- A trial on the July 2019 Galileo outage could not be completed: the precise products carry no Galileo orbits for most of that week.
- The 2020 to 2023 history uses one window per year, and the step between 2023 and 2024 is unexplained.
- Notice matching uses a plus or minus 3 hour window around NANU outage times; Galileo notices come from the GSC NAGU archive (`results/galileo_nagu.csv`). E12 (2024) and E11 (2025) have no NAGU.
- Position-error numbers for Cairo are worst cases for a single bad range without receiver-side exclusion.

## Layout

```
src/navwatch/   rinex_nav, kepler, sp3, compare, detect, inject, plots, cli
tests/          unit tests with small real fixtures (sources in tests/fixtures/SOURCES.md)
results/        2024 run: events, matched notices, injection sweep, user impact, history, nav audit; results_2025/, results_v010/
scripts/        reproduce.sh (whole pipeline), residual builder, results, injection sweep,
                review of v0.1.0 events, age curve on the fixtures
dashboard/      Streamlit app and the builder of docs/dashboard.html
```

MIT license.
