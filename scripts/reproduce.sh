#!/usr/bin/env bash
# Rebuild results/ from the raw data (about 75 MB per month of data is downloaded into data/cache).
#   scripts/reproduce.sh            -> v0.2.0 rules (ICD message selection, time-contiguous persistence)
#   scripts/reproduce.sh legacy     -> the published v0.1.0 run, for comparison (writes results_v010/)
set -euo pipefail
cd "$(dirname "$0")/.."
MODE=${1:-icd}
if [ "$MODE" = legacy ]; then SEL=legacy; PROTO=v0.1; DATA=data/legacy; OUT=results_v010
else SEL=icd; PROTO=v0.2; DATA=data/icd; OUT=results; fi
mkdir -p "$DATA"
i=0
for range in "2024-05-01 2024-05-31" "2024-06-01 2024-06-30" "2024-07-01 2024-07-31" \
             "2024-08-01 2024-08-31" "2024-09-01 2024-09-30"; do
  i=$((i+1)); set -- $range
  [ -f "$DATA/r_$i.csv" ] || python scripts/build_residuals.py "$1" "$2" "$DATA/r_$i.csv" --selection "$SEL"
done
python scripts/make_results.py --data "$DATA" --out "$OUT" --protocol "$PROTO" --selection "$SEL"
python scripts/run_injection.py --data "$DATA" --out "$OUT/injection_sweep.csv" --protocol "$PROTO"
[ "$MODE" = legacy ] || python scripts/review_v010_events.py
echo "done: $OUT/"
