# Experiment setup

## Data

| split | diagrams | seeds | used for |
|---|---|---|---|
| synthetic train | 3,000 | 1,000,000–1,002,999 | training YOLO |
| synthetic validation | 300 | 2,000,000–2,000,299 | choosing the YOLO checkpoint |
| synthetic dev | 200 | 0–199 | all rule and threshold tuning |
| synthetic held-out | 300 | 100,000–100,299 | reporting only |
| common test set (real) | 18 | — | reporting only ([README](../data/block_diagrams/test_common/README.md)) |
| simulation case studies (real) | 2 | — | simulation and structure, reported separately ([README](../data/block_diagrams/sim_cases/README.md)) |

The four synthetic splits never share a seed. The real test set has 7 arXiv paper figures, 9 Wikimedia Commons
diagrams and the handout's Fig. 1(a) and 1(b): 134 blocks, 200 signal edges (128 with an arrowhead or port pin
showing the direction), 39 ports and 12 feedback loops. None of it was used for training.

## Run modes: where the errors come from

Each mode replaces one more ground-truth input with a real component (`--mode` in `run_block_pipeline.py`):

| mode | Stage-1 boxes | text | what it measures |
|---|---|---|---|
| `oracle` (O2) | ground truth | ground truth | Stages 2–5 alone: tracing, direction, graph |
| `o1` | ground truth | OCR | adds OCR errors |
| `contour_gtext` | contour detector | ground truth | adds detection errors |
| `contour` | contour detector | OCR | end to end, no training |
| `yolo` | YOLO11s | OCR | end to end with the trained detector |
| `gtblocks` | GT block and subsystem boxes, detected arrowheads, dots and terminals | OCR or PDF text | the real-data oracle: real GT does not list every arrowhead, so `oracle` cannot run on it |
| `hybrid` | YOLO + contour blocks that YOLO missed | OCR or PDF text | a detector union |

On the real set, the 4 vector PDF figures use their exact PDF text (`--tokens-dir`) instead of OCR.

## Frozen and post-hoc versions

- **v1** is the pipeline frozen before any test-set result was seen. It is the unbiased estimate.
- **v3** adds three generic fixes chosen after studying v1's errors on the test set:
  - a port is created only if its wire also reaches a block;
  - text masking keeps straight wires that pass under a label;
  - blocks that face each other across a gap too short to survive masking are linked.

  On synthetic data v3 matches v1 (held-out O2 directed-edge F1 0.984). Its test numbers are optimistic, and both
  versions are reported.

## Detector training

YOLO11s (pretrained `yolo11s.pt`), 7 classes, image size 1024, batch 8, 40 epochs, seed 0, on the 3,000 synthetic
training diagrams. The run took 1.16 hours on an RTX 4050 Laptop GPU (6 GB). The reported weights are `best.pt`,
chosen on synthetic validation. Choosing by test-set score would leak the test set, so it was not done, even
though intermediate checkpoints scored between 0.44 and 0.52 directed-edge F1 on the real set.

## Simulation

The test diagrams were checked for stated block values, and only tc08's source paper states them. Two more papers
that state every block value were then chosen as simulation case studies: a fifth-order CRFF delta-sigma modulator
(sc01) and the PSEC6 chip's charge-pump PLL (sc02). For each of the three, the paper's claims and the numeric
pass/fail thresholds were written into the parameter sheet before the ngspice runs ([SIMULATION.md](SIMULATION.md)).
