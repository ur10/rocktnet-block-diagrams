#!/usr/bin/env bash
# Evaluate the pipeline on the common test set (18 real diagrams).
#   bash scripts/eval_test_common.sh [YOLO_WEIGHTS] [RUNS_DIR]
set -euo pipefail
cd "$(dirname "$0")/.."
PY=${PY:-python}
T=../../data/block_diagrams/test_common
W=${1:-}
R=${2:-runs/test_common}
modes="gtblocks contour"
[ -n "$W" ] && modes="$modes yolo"
for m in $modes; do
  extra=""
  [ "$m" = yolo ] && extra="--weights $W"
  $PY run_block_pipeline.py --images $T/images --gt $T/gt --mode $m --tokens-dir $T/tokens --out "$R/$m" --overlays 18 $extra
  $PY evaluate.py --gt $T/gt --pred "$R/$m/pred" --out "$R/$m/report.json" --md "results/test_common_$m.md"
done
$PY export_spice.py --graphs $T/gt --out "$R/spice_gt" --check | tee results/test_common_spice_gt.txt
[ -n "$W" ] && $PY export_spice.py --graphs "$R/yolo/pred" --out "$R/spice_yolo" --check | tee results/test_common_spice_yolo.txt
