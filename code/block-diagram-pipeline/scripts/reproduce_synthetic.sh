#!/usr/bin/env bash
# Regenerate the synthetic dev/held-out sets and every synthetic number in README.md.
#   bash scripts/reproduce_synthetic.sh [DATA_DIR] [RUNS_DIR]
# Steps 1-4 take about a minute on a laptop CPU; step 5 runs OCR (about 3 s per image on CPU).
set -euo pipefail
cd "$(dirname "$0")/.."
PY=${PY:-python}
D=${1:-../../data/block_diagrams}
R=${2:-runs}
mkdir -p results

# 1. data: dev (tuning) and held-out (reporting) never share seeds
$PY make_synth.py --out "$D/synth_dev"  --n 200 --seed 0      --previews 8
$PY make_synth.py --out "$D/synth_test" --n 300 --seed 100000 --previews 8

# 2. O2 oracle (GT boxes + GT text -> Stages 2-5), with and without the layout-convention fallback
$PY run_block_pipeline.py --images "$D/synth_test/images" --gt "$D/synth_test/gt" --mode oracle --out "$R/test_o2"
$PY run_block_pipeline.py --images "$D/synth_test/images" --gt "$D/synth_test/gt" --mode oracle --no-layout --out "$R/test_o2_nolayout"
$PY evaluate.py --gt "$D/synth_test/gt" --pred "$R/test_o2/pred" --out "$R/test_o2/report.json" --md results/o2_heldout.md
$PY evaluate.py --gt "$D/synth_test/gt" --pred "$R/test_o2_nolayout/pred" --out "$R/test_o2_nolayout/report.json" --md results/o2_heldout_nolayout.md

# 3. Stage-1 contour baseline (no training), GT text boxes given
$PY eval_detections.py --gt "$D/synth_test/gt" --images "$D/synth_test/images" --detector contour --iou 0.5 0.3 \
    --out "$R/det_contour_heldout.json" | tee results/det_contour_heldout.md

# 4. SPICE skeletons + ngspice structure check
$PY export_spice.py --graphs "$R/test_o2/pred" --out "$R/test_o2/spice" --check | tee results/spice_check_heldout.txt

# 5. error attribution on the first 40 held-out images (OCR is slow on CPU)
for m in oracle o1 contour_gtext contour; do
  $PY run_block_pipeline.py --images "$D/synth_test/images" --gt "$D/synth_test/gt" --mode "$m" --limit 40 \
      --out "$R/attr40/$m" --ocr-cache "$R/attr40/ocr_cache" --overlays 8
  $PY evaluate.py --gt "$D/synth_test/gt" --pred "$R/attr40/$m/pred" --only-predicted \
      --out "$R/attr40/$m/report.json" --md "results/attr40_$m.md"
done
