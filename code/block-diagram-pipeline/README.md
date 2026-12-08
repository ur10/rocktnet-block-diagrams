# Block-diagram understanding (Part B, Option 1)

Turns a system-level block-diagram image into a directed graph of labeled blocks, external ports,
power rails, subsystem hierarchy and signal connections, plus a SPICE subcircuit skeleton. Every
edge records the evidence that fixed its direction, and connections the pipeline cannot resolve are
kept and marked `ambiguous`. The output is a superset of the handout's ground-truth format
(`blocks`, `signal_edges`, `power_rails`), which is exported alongside it.

Results are reported on synthetic diagrams from `make_synth.py` and on an 18-diagram real test set
(`annotation/TEST_SET.md`). The full write-up, with error analysis, is kept with the team report; `scripts/make_report.py` regenerates its
result tables from the run outputs.

## Setup

```bash
python -m venv .venv && . .venv/bin/activate
pip install numpy scipy networkx opencv-python pillow scikit-image jsonschema pyyaml schemdraw pytest
pip install easyocr ultralytics          # OCR (Stage 2) and the YOLO detector (Stage 1)
# ngspice for the SPICE structure check: apt install ngspice, or conda install -c conda-forge ngspice
```

## Quick start

```bash
cd code/block-diagram-pipeline
python make_synth.py --out ../../data/block_diagrams/synth_dev --n 200 --seed 0          # data + exact GT
python run_block_pipeline.py --images ../../data/block_diagrams/synth_dev/images \
    --gt ../../data/block_diagrams/synth_dev/gt --mode oracle --out runs/dev_o2            # Stages 2-5
python evaluate.py --gt ../../data/block_diagrams/synth_dev/gt --pred runs/dev_o2/pred     # all metrics
python run_block_pipeline.py --images path/to/diagrams --mode contour --out runs/real      # any images, no GT
python export_spice.py --graphs runs/dev_o2/pred --out runs/dev_o2/spice --check          # skeleton + ngspice
python -m pytest -q tests/                                                                 # 9 tests
bash scripts/reproduce_synthetic.sh                                                        # every number below
```

Run modes (`--mode`) separate where errors come from:

| mode | boxes | text | use |
|---|---|---|---|
| `oracle` | ground truth | ground truth | O2: Stages 2–5 alone |
| `o1` | ground truth | OCR | adds OCR errors |
| `contour_gtext` | contour detector | ground truth | adds detection errors |
| `contour` | contour detector | OCR | end to end, no training |
| `yolo` | YOLO (`--weights`) | OCR | end to end with the trained detector |
| `gtblocks` | GT block/subsystem boxes + detected arrowheads/dots/terminals | OCR | real-data oracle (real GT does not list every arrowhead) |
| `hybrid` | YOLO + contour blocks YOLO missed | OCR | detector union (did not help on real data) |

`--tokens-dir DIR` uses precomputed text tokens instead of OCR, e.g. the exact PDF text of vector paper figures.

## Pipeline

| stage | file | what it does |
|---|---|---|
| 1 | `bdp/pipeline/stage1_yolo.py`, `stage1_contour.py` | detects `block_rect`, `block_triangle`, `block_circle`, `subsystem`, `arrowhead`, `port_terminal`, `junction_dot`. The contour detector is the no-training baseline. Triangle orientation comes from a 4-side ink test |
| 2 | `stage2_ocr.py`, `stage2_text.py` | EasyOCR lines. Binds text inside blocks to block names, captions next to symbols, and subsystem titles. Tokens that a free wire end points at are left for Stage 4 |
| 3 | `stage3_trace.py` | erases blocks, text, arrowheads and terminals; keeps subsystem outlines only where a wire crosses them; skeletonizes. Merges the false clusters skeletons make at bends and prunes spurs (a spur that ends at an arrowhead or block is kept). A T or dotted crossing is a junction; an undotted 4-way crossing is two wires. Groups wires into nets and attaches each free end to an arrowhead, block side or port terminal |
| 4 | `stage4_resolve.py` | binds port and rail names to free ends and wire labels to nets, then gives each net one driver. Evidence, strongest first: `arrowhead`, `symbol` (triangle apex; +/− signs at summing nodes), `port_label` (IN/OUT semantics), `side_consistency`, `single_driver`, and `layout` (a greedy convention-based completion, switchable with `--no-layout`). Nets named VDD/VCC/VSS/VEE/GND become power rails. Block containment gives the hierarchy |
| 5 | `stage5_graph.py` | builds a `networkx.MultiDiGraph` (a general directed graph, cycles allowed); reports feedback loops as strongly connected components; flags dangling wires, nets with no driver or several, unbound labels and isolated blocks; exports JSON and an overlay image |
| – | `bdp/spice.py` | one `.SUBCKT` per subsystem; pins are inputs, outputs, then rails. Optional placeholder models make `ngspice -b` check the deck |

Synthetic data (`bdp/synth/`) has four parts:
- `templates.py`: architecture templates (PLL, ΣΔ, SAR ADC, LDO, buck, receiver incl. I/Q, transmitter, TIA+AGC, multi-stage op-amp, CDR) plus random graphs with feedback;
- `layout.py`: layered placement, with pins that respect symbol semantics;
- `route.py`: grid A* Manhattan routing (perpendicular-only crossings, T-junctions for fan-out, crossable subsystem boundaries);
- `render.py`: randomized JSSC style (fonts, line widths, filled/open/barbed arrowheads, dots, fills, dashed/dotted boundaries, blur/JPEG/noise).

Labels are exact by construction. Each image comes with GT JSON and YOLO labels.

Evaluation (`bdp/eval/`):
- blocks are matched by Hungarian assignment on IoU ≥ 0.5; ports by normalized name, then position; edges through that matching, as multisets;
- metrics: P/R/F1 for blocks, ports, subsystems, rails, and undirected and directed edges; label accuracy and CER; direction accuracy by predicted source and by GT evidence (explicit arrowhead vs. implicit); exact-graph rate; normalized graph edit distance; label-free isomorphism; feedback-loop recall; bootstrap 95% CI of directed-edge F1;
- every missed or extra edge is attributed to detection, direction, port association or path tracing.

## Results (synthetic)

Held-out set: 300 diagrams (seeds 100000–100299). All tuning used a separate 200-image dev set
(seeds 0–199).

**Stages 2–5 with oracle inputs (O2)**

| | with layout fallback | without |
|---|---|---|
| directed-edge F1 | 0.984 (95% CI 0.976–0.990) | 0.929 |
| undirected-edge F1 | 0.993 | 0.976 |
| exact-graph rate | 0.893 | 0.727 |
| feedback-loop recall | 0.955 | 0.709 |
| block-label accuracy | 0.998 | 0.998 |

| direction decided by | edges | accuracy |
|---|---|---|
| arrowhead | 1696 | 1.000 |
| layout | 344 | 0.942 |
| symbol | 150 | 0.993 |
| port label | 95 | 1.000 |
| side consistency | 27 | 0.926 |

**Error attribution** (first 40 held-out diagrams)

| boxes / text | blocks F1 | ports F1 | undirected F1 | directed F1 | label acc. | exact graph |
|---|---|---|---|---|---|---|
| GT / GT (O2) | 1.000 | 0.989 | 0.990 | 0.974 | 0.997 | 0.800 |
| GT / OCR (O1) | 1.000 | 0.948 | 0.979 | 0.962 | 0.774 | 0.650 |
| contour / GT | 0.978 | 0.940 | 0.867 | 0.840 | 0.985 | 0.525 |
| contour / OCR | 0.976 | 0.876 | 0.851 | 0.823 | 0.764 | 0.450 |

**Stage-1 detection** (300 held-out, IoU ≥ 0.5, F1). The contour baseline gets GT text boxes; YOLO11s is trained on 3,000 synthetic diagrams.

| class | contour | YOLO |
|---|---|---|
| block_rect | 0.985 | 0.999 |
| block_triangle | 0.987 | 1.000 |
| block_circle | 0.968 | 1.000 |
| subsystem | 0.726 | 0.957 |
| arrowhead | 0.610 | 1.000 |
| port_terminal | 0.833 | 0.996 |
| junction_dot | 0.766 | 0.974 |

**SPICE**: 299/299 non-empty predicted skeletons (held-out O2; one prediction had no edges) parse and solve in
ngspice-41 with placeholder models. On the real test set, all 18 GT skeletons do, as do 16 of the 17 non-empty final-YOLO skeletons (tc13's graph lost
its external ports). Only tc08 states its block parameters; it is simulated behaviorally below.

**Common test set (18 real diagrams)**

| version | boxes | blocks F1 | directed-edge F1 (95% CI) | exact graph |
|---|---|---|---|---|
| v1 (frozen) | GT | 1.000 | 0.562 (0.41–0.73) | 0.056 |
| v1 (frozen) | YOLO (epoch 16) | 0.818 | 0.407 (0.29–0.54) | 0.000 |
| v1 (frozen) | contour | 0.743 | 0.373 (0.25–0.53) | 0.000 |
| v3 | GT | 1.000 | 0.631 (0.49–0.79) | 0.222 |
| v3 | YOLO (epoch 16) | 0.818 | 0.485 (0.38–0.61) | 0.000 |
| v3 | contour | 0.743 | 0.421 (0.29–0.58) | 0.056 |

v3 adds three generic fixes chosen after studying v1's errors on this set, so v3 test numbers are optimistic:
- a port is created only if its wire also reaches a block;
- text masking keeps straight wires that pass under a label;
- blocks that face each other across a short gap are linked.

Synthetic results are unchanged by v3. With GT boxes, directions are right on 97–100% of correctly found edges;
the losses are wire tracing in compact figures, spurious ports from annotation text, caption-style labels,
and YOLO's synthetic-to-real gap (it finds about 77% of real blocks).

**Behavioral simulation (tc08, the CTSD modulator).** `simulate_behavioral.py` combines the extracted graph with a
parameter sheet (`sim/tc08_ctsd.json`), in which every value is quoted with its page from arXiv:2311.06983. It builds
an ngspice XSPICE netlist and checks the paper's claims:

| claim | third order (b = 0.05/0.3/0.641) | second order (b = 1/1.5) |
|---|---|---|
| noise shaping | 54.0 dB/decade (pass) | 41.2 dB/decade (pass) |
| stable single-bit loop up to −3 dBFS | pass | pass |
| peak SQNR close to full scale (criterion: ≥ −3 dBFS) | 81.2 dB at −4 dBFS (fail by 1 dB) | — |

All runs use a maximum time step of Ts/1000; coarser steps add a numerical noise floor.

The pipeline's own extracted tc08 graphs are not simulatable: they contain 8/25 (GT boxes) and 11/25 (YOLO) of the
required connections, which is an extraction error, not missing information. The other 17 diagrams state no
parameters.

```bash
python simulate_behavioral.py --graph ../../data/block_diagrams/test_common/gt/tc08.json --sheet sim/tc08_ctsd.json \
    --config order3 --out runs/sim_tc08_final --tstep-div 1000
```

**Final YOLO** (40 epochs, best.pt chosen on synthetic validation): synthetic held-out detection F1 0.95–1.00 for every
class. On the real test set (v3): blocks F1 0.762, directed-edge F1 0.443 (0.33–0.58). Intermediate checkpoints gave
0.44–0.52 on the real set, so synthetic validation does not track real-data quality.

## Tools

- `tools/harvest_pdf_figures.py` crops block-diagram figures from paper PDFs (caption match), with exact PDF text as tokens.
- `annotation/draft_view.py` draws numbered detections and tokens over a coordinate grid.
- `annotation/test_common_spec.py` holds the test-set ground truth as written from the images.
- `annotation/build_gt.py` turns the spec into schema-valid GT plus check overlays.
- `annotation/prelabel.py` and `annotation/check_gt.py` give draft GT from predictions, plus validation.
- `scripts/eval_test_common.sh` and `scripts/make_report.py` evaluate on the test set and write the report tables.

## Next steps

1. Close the detector's domain gap. Fine-tune YOLO on real diagrams: harvest crops with `tools/harvest_pdf_figures.py` and annotate them with the drafting tools, keeping them separate from the test set. Extend the generator with large thick boxes, outline-less gradient boxes, abutting blocks and bus lines.
2. Have a second team member check the test-set annotations (`annotation.checker`).
3. Add the RoCktNet HAWPv3 tracing backend behind the `trace()` interface and compare it with the skeleton backend.
4. Generator coverage: arrowheads in the middle of a wire, component symbols (R/C/ground) inside block diagrams, differential pairs, triangle-shaped subsystems as in handout Fig. 1(a).
5. Extend behavioral simulation beyond tc08 (e.g. `s_xfer` loop filters for PLLs) wherever a source states the block values.
