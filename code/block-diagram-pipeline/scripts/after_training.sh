#!/usr/bin/env bash
# Wait for the YOLO run to finish, then evaluate its best.pt (selected on synthetic val) and rebuild the report.
set -uo pipefail
cd "$(dirname "$0")/.."
PY=${PY:-python}
W=runs/detect/runs/detect/synth_v1/weights/best.pt
while pgrep -f "train_yolo.py" > /dev/null; do sleep 30; done
cp "$W" runs/yolo_synth_v1_final.pt
D=../../data/block_diagrams; T=$D/test_common
$PY eval_detections.py --gt $D/synth_test/gt --images $D/synth_test/images --detector yolo --weights runs/yolo_synth_v1_final.pt \
    --device 0 --iou 0.5 0.3 --out runs/det_yolo_heldout.json > results/det_yolo_heldout.md 2>/dev/null
$PY run_block_pipeline.py --images $T/images --gt $T/gt --mode yolo --weights runs/yolo_synth_v1_final.pt --device 0 \
    --tokens-dir $T/tokens --out runs/test_common_v3/yolo_final --overlays 18
$PY evaluate.py --gt $T/gt --pred runs/test_common_v3/yolo_final/pred --out runs/test_common_v3/yolo_final/report.json \
    --md results/test_common_yolo_final.md > /dev/null
$PY export_spice.py --graphs runs/test_common_v3/yolo_final/pred --out runs/test_common_v3/spice_yolo_final --check
( cd ../../../report && PY=$PY bash build.sh )
echo AFTER_TRAINING_DONE
