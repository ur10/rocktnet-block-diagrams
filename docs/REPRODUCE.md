# Reproducing the results

All commands run from `code/block-diagram-pipeline/`. Runtimes are on a laptop with an RTX 4050 Laptop GPU
(6 GB); everything except YOLO training also runs on a CPU.

## Setup

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r ../../requirements.txt
# ngspice for the SPICE check and the simulation: apt install ngspice, or conda install -c conda-forge ngspice
python -m pytest -q tests/          # 9 tests, about 3 s
```

## 1. Synthetic data and every synthetic number

```bash
bash scripts/reproduce_synthetic.sh
```

The script generates the dev (seeds 0–199) and held-out (100,000–100,299) splits, then runs:
- the O2 oracle with and without the layout fallback;
- the contour detection baseline;
- the SPICE check;
- the error-attribution runs on 40 held-out diagrams.

Steps 1–4 take about a minute on a CPU. Step 5 runs OCR, at about 3 s per image on a CPU. The summaries go to
`results/`.

## 2. Detector training

```bash
python make_synth.py --out ../../data/block_diagrams/synth_train --n 3000 --seed 1000000   # about 2.5 min
python make_synth.py --out ../../data/block_diagrams/synth_val   --n 300  --seed 2000000
python train_yolo.py --train ../../data/block_diagrams/synth_train --val ../../data/block_diagrams/synth_val \
    --model yolo11s.pt --imgsz 1024 --epochs 40 --batch 8 --device 0 --name synth_v1                    # 1.16 h
cp runs/detect/runs/detect/synth_v1/weights/best.pt runs/yolo_synth_v1_final.pt
```

Training on another GPU can give slightly different weights.

## 3. The common test set

```bash
T=../../data/block_diagrams/test_common
bash scripts/eval_test_common.sh "" runs/test_common_v3          # GT boxes and contour, plus the GT SPICE check
python run_block_pipeline.py --images $T/images --gt $T/gt --mode yolo --weights runs/yolo_synth_v1_final.pt \
    --device 0 --tokens-dir $T/tokens --out runs/test_common_v3/yolo_final --overlays 18
python evaluate.py --gt $T/gt --pred runs/test_common_v3/yolo_final/pred --out runs/test_common_v3/yolo_final/report.json
python export_spice.py --graphs runs/test_common_v3/yolo_final/pred --out runs/test_common_v3/spice_yolo_final --check
```

The stored text tokens (`--tokens-dir`) replace OCR, so each mode takes a few seconds for the 18 diagrams.
These commands reproduce the v3 results: a rerun of `contour` from a fresh clone gives the saved directed-edge F1
exactly (0.4207).
v1 was the code before the three v3 fixes, and its saved reports are in `outputs/test_common_v1_frozen/`.

## 4. Simulation

```bash
python simulate_behavioral.py --graph ../../data/block_diagrams/test_common/gt/tc08.json --sheet sim/tc08_ctsd.json \
    --config order3 --out runs/sim_tc08 --tstep-div 1000
python simulate_behavioral.py --graph ../../data/block_diagrams/test_common/gt/tc08.json --sheet sim/tc08_ctsd.json \
    --config order2 --out runs/sim_tc08 --tstep-div 1000
```

### Simulation case studies

```bash
S=../../data/block_diagrams/sim_cases
python simulate_behavioral.py --graph $S/gt/sc01.json --sheet sim/sc01_crff.json --config crff5 --out runs/sim_sc01 --osr 8   # about 6 min
python simulate_behavioral.py --graph $S/gt/sc02.json --sheet sim/sc02_psec6_pll.json --config pll --out runs/sim_sc02           # seconds
for m in gtblocks contour yolo; do                                                       # extraction on the two figures
  python run_block_pipeline.py --images $S/images --gt $S/gt --mode $m --tokens-dir $S/tokens --out runs/sim_cases/$m \
      --overlays 2 $( [ $m = yolo ] && echo --weights runs/yolo_synth_v1_final.pt --device 0 )
  python evaluate.py --gt $S/gt --pred runs/sim_cases/$m/pred --out runs/sim_cases/$m/report.json
done
python simulate_behavioral.py --graph runs/sim_cases/gtblocks/pred/sc02.json --map-to-gt $S/gt/sc02.json \
    --sheet sim/sc02_psec6_pll.json --config pll --out runs/sim_sc02_pred_gtblocks                       # from an extracted graph
```

## 5. Result tables

```bash
python scripts/make_report.py --out results/partB_results.md
```

This reads the run folders above and writes every table in [RESULTS.md](RESULTS.md).

## Checking a result

- Compare `runs/test_common_v3/<mode>/report.json` with `outputs/test_common/<boxes>/report.json`. The box
  sources map as `gtblocks` → `gt_boxes`, `yolo_final` → `yolo` and `contour` → `contour`.
- `outputs/scores.csv` gives the per-diagram numbers behind each total.
