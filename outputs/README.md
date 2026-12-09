# Outputs

These are the runs behind every number in [docs/RESULTS.md](../docs/RESULTS.md) and
[docs/SIMULATION.md](../docs/SIMULATION.md), copied from the working `runs/` folder. All are v3 runs on the
18-diagram common test set unless the folder name says otherwise.

| path | contents |
|---|---|
| `scores.csv` | one row per diagram and box source: block, port and edge F1, edge counts, label accuracy, exact graph, graph edit distance, loops |
| `errors.csv` | the cause of each missed and extra edge, per diagram and box source ([SCORING.md](../docs/SCORING.md#error-attribution)) |
| `test_common/gt_boxes/` | ground-truth block boxes, detected everything else (`--mode gtblocks`) |
| `test_common/yolo/` | end to end with the final YOLO11s weights |
| `test_common/contour/` | end to end with the training-free contour detector |
| `test_common_v1_frozen/` | `report.json` of the frozen v1 runs; v1's YOLO is the epoch-16 checkpoint |
| `spice/gt_graphs/`, `spice/yolo_graphs/` | SPICE skeleton of each diagram, and `ngspice_check.json` with the parse and operating-point result |
| `sim_tc08/` | tc08 behavioral netlists (`order3.cir`, `order2.cir`), results with claim verdicts (`*_results.json`) and plots |
| `sim_cases/` | the two simulation case studies: `extraction/<boxes>/` (graphs, reports, overlays) with `scores.csv`; `sim_sc01/` and `sim_sc02/` (netlists, results with claim verdicts, plots, from the GT graph); `*_from_gt_boxes_graph/` and `*_from_yolo_graph/` (why the extracted graphs cannot be simulated) |

Each `test_common/<boxes>/` folder holds:
- `pred/<id>.json`: the predicted graph ([SCHEMA.md](../docs/SCHEMA.md));
- `pred_handout/<id>.json`: the same graph in the handout's format;
- `report.json`: every metric, totals and per diagram;
- `overlays/` (`gt_boxes` and `yolo` only): the prediction drawn over the image. Green edges were decided by an
  arrowhead, blue by a symbol, brown by a port label, orange by the single-driver rule, pink by layout and black by
  side consistency; red marks an unresolved edge.
