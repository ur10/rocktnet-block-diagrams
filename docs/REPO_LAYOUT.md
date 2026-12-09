# Repository layout

```
README.md                       overview, headline result, where each requirement is answered
requirements.txt                Python packages (tested versions)
docs/                           the documentation in the README's table, and its figures
outputs/                        the runs behind every reported number (see below)
data/block_diagrams/test_common/  the common real test set
data/block_diagrams/sim_cases/    two more diagrams whose papers state every block value (simulation case studies)
code/block-diagram-pipeline/    the code
```

## `code/block-diagram-pipeline/`

| path | contents |
|---|---|
| `run_block_pipeline.py` | runs Stages 1–5 on a folder of images (`--mode` picks the box and text sources) |
| `evaluate.py` | scores predicted graphs against GT ([SCORING.md](SCORING.md)) |
| `eval_detections.py` | scores Stage 1 detections alone |
| `export_spice.py` | writes SPICE skeletons, with an optional ngspice check |
| `make_synth.py` | generates synthetic diagrams with exact GT and YOLO labels |
| `train_yolo.py` | trains the YOLO11s detector on a synthetic split |
| `simulate_behavioral.py` | behavioral ngspice simulation of a graph with a parameter sheet ([SIMULATION.md](SIMULATION.md)) |
| `bdp/pipeline/` | the five stages ([PIPELINE.md](PIPELINE.md)) |
| `bdp/synth/` | the synthetic generator: templates, layout, routing, rendering |
| `bdp/eval/` | matching, metrics, error attribution, detection scoring |
| `bdp/schema.py`, `bdp/common.py` | the graph JSON Schema ([SCHEMA.md](SCHEMA.md)) and shared definitions |
| `bdp/spice.py`, `bdp/behavioral.py` | SPICE skeleton export; behavioral XSPICE netlists |
| `bdp/viz.py` | overlay drawings |
| `sim/tc08_ctsd.json`, `sim/sc01_crff.json`, `sim/sc02_psec6_pll.json` | the parameter sheets of the three simulated diagrams, every value quoted with its page |
| `annotation/` | ground truth of the test set (`test_common_spec.py`) and the simulation cases (`sim_cases_spec.py`), the builder, checks, drafting views and the review PDF generator |
| `tools/harvest_pdf_figures.py` | crops block-diagram figures from paper PDFs, with their exact PDF text |
| `scripts/` | `reproduce_synthetic.sh`, `eval_test_common.sh`, `after_training.sh` and `make_report.py` ([REPRODUCE.md](REPRODUCE.md)) |
| `results/` | markdown summaries written by the scripts |
| `tests/` | unit tests for the metrics and an oracle end-to-end test |

## `data/block_diagrams/test_common/`

| path | contents |
|---|---|
| `images/tcNN.png` | the 18 diagrams |
| `gt/tcNN.json` | ground truth, in the graph schema |
| `tokens/tcNN.json` | the text Stage 2 uses: exact PDF words for the 4 vector figures, OCR for the rest |
| `tokens_vector/` | all PDF words found inside each arXiv crop (nearly empty for raster figures, which is why they use OCR) |
| `sources.json` | provenance and license of each image; for arXiv crops the page, crop rectangle and zoom |
| `excluded/` | the two dropped candidates (tc03, tc11) |
| `README.md` | the test set's sources, conventions and checking procedure |

`data/block_diagrams/sim_cases/` has the same layout (`images/`, `tokens/`, `gt/`, `sources.json`, `README.md`) for sc01 and sc02.

## `outputs/`

| path | contents |
|---|---|
| `scores.csv` | one row per diagram and box source: block, port and edge F1, label accuracy, exact graph, loops |
| `errors.csv` | the cause of every missed and extra edge, per diagram and box source |
| `test_common/{gt_boxes,yolo,contour}/` | v3 runs on the test set: `pred/` (graph JSON), `pred_handout/` (handout format), `report.json` (all metrics) and, for `gt_boxes` and `yolo`, `overlays/` |
| `test_common_v1_frozen/` | `report.json` of the frozen v1 runs (GT boxes, YOLO epoch-16 checkpoint, contour) |
| `spice/{gt_graphs,yolo_graphs}/` | SPICE skeletons of each test diagram and `ngspice_check.json` |
| `sim_tc08/` | the tc08 netlists, measured results, claim verdicts and plots |
| `sim_cases/` | the two simulation case studies: `extraction/` (graphs and scores from GT boxes, YOLO and contour, plus `scores.csv`), `sim_sc01/` and `sim_sc02/` (simulation from the GT graph), and `*_from_*_graph/` (the attempts from extracted graphs) |

`yolo` is the final YOLO weights. The v1 code is not kept separately: the current code is v3, so v1 numbers come
from these saved reports.

## Not in the repository

| item | how to get it |
|---|---|
| synthetic splits (about 390 MB) | regenerate with `make_synth.py` ([REPRODUCE.md](REPRODUCE.md)) |
| YOLO weights | train with `train_yolo.py` |
| `runs/` (working outputs) | rerun the scripts; the reported runs are copied in `outputs/` |
