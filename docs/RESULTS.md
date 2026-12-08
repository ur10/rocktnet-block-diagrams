# Results, findings and limits

Every number below comes from the run outputs in [outputs/](../outputs/) and from `code/block-diagram-pipeline/scripts/make_report.py`, which regenerates these tables. Metric definitions are in [SCORING.md](SCORING.md); the simulation results are in [SIMULATION.md](SIMULATION.md).

All runs use the same frozen evaluator (`evaluate.py`). Blocks are matched to the reference by Hungarian assignment on IoU ≥ 0.5, ports by name then position, and edges are compared through that matching. Directed-edge F1 carries a bootstrap 95% CI over diagrams.

## Synthetic held-out set (300 diagrams, never used for tuning)

Stages 2–5 with oracle boxes and text (O2), which isolates wire tracing, direction resolution and graph construction:

| | with layout fallback | without |
|---|---|---|
| directed-edge F1 | 0.984 (0.976–0.990) | 0.929 |
| undirected-edge F1 | 0.993 | 0.976 |
| exact-graph rate | 0.893 | 0.727 |
| feedback-loop recall | 0.955 | 0.709 |

| direction decided by | edges | accuracy |
|---|---|---|
| arrowhead | 1696 | 1.000 |
| layout | 344 | 0.942 |
| symbol | 150 | 0.993 |
| port label | 95 | 1.000 |
| side consistency | 27 | 0.926 |

Stage-1 detection F1 at IoU ≥ 0.5 (YOLO11s, synthetic-only training, final weights, vs. the training-free contour baseline):

| class | contour | YOLO |
|---|---|---|
| block_rect | 0.985 | 1.000 |
| block_triangle | 0.987 | 1.000 |
| block_circle | 0.968 | 1.000 |
| subsystem | 0.726 | 1.000 |
| arrowhead | 0.610 | 1.000 |
| port_terminal | 0.833 | 1.000 |
| junction_dot | 0.766 | 0.954 |

Error attribution on the first 40 held-out diagrams (each row adds one real component):

| boxes / text | blocks F1 | ports F1 | undirected F1 | directed F1 | label acc. | exact graph |
|---|---|---|---|---|---|---|
| GT / GT | 1.000 | 0.989 | 0.990 | 0.974 | 0.997 | 0.800 |
| GT / OCR | 1.000 | 0.948 | 0.979 | 0.962 | 0.774 | 0.650 |
| contour / GT | 0.978 | 0.940 | 0.867 | 0.840 | 0.985 | 0.525 |
| contour / OCR | 0.976 | 0.876 | 0.851 | 0.823 | 0.764 | 0.450 |

## Common test set (18 real diagrams)

The set has 7 arXiv paper figures, 9 Wikimedia Commons diagrams and the 2 handout figures, with 134 blocks, 200 edges and 12 feedback loops (see [the test set's README](../data/block_diagrams/test_common/README.md)). The GT lists blocks, subsystems, ports, rails and edges but not every arrowhead, so the real-data oracle `gtblocks` uses GT block and subsystem boxes with detected arrowheads, dots and terminals.

**v1** is the pipeline frozen before any test result was seen. **v3** adds three generic fixes made after studying v1's errors on this set:
- a port is created only if its wire also reaches a block;
- text masking keeps straight wires that pass under a label;
- blocks that face each other across a gap too short to survive masking are linked.

On synthetic data v3 matches v1 (held-out O2 directed F1 0.984). Because the fixes were chosen while looking at this set, v3 test numbers are optimistic; v1 is the unbiased estimate.

| version | boxes | blocks F1 | ports F1 | undirected F1 | directed F1 (95% CI) | label acc. | exact graph |
|---|---|---|---|---|---|---|---|
| v1 | GT | 1.000 | 0.380 | 0.578 | 0.562 (0.41–0.73) | 0.495 | 0.056 |
| v1 | contour | 0.743 | 0.309 | 0.391 | 0.373 (0.25–0.53) | 0.490 | 0.000 |
| v1 | YOLO (epoch-16 checkpoint) | 0.818 | 0.299 | 0.423 | 0.407 (0.29–0.54) | 0.592 | 0.000 |
| v3 | GT | 1.000 | 0.419 | 0.641 | 0.631 (0.49–0.79) | 0.504 | 0.222 |
| v3 | contour | 0.743 | 0.346 | 0.445 | 0.421 (0.29–0.58) | 0.501 | 0.056 |
| v3 | YOLO (epoch-16 checkpoint) | 0.818 | 0.276 | 0.496 | 0.485 (0.38–0.61) | 0.604 | 0.000 |
| v3 | YOLO (epoch 16) + contour | 0.787 | 0.330 | 0.506 | 0.478 (0.36–0.59) | 0.546 | 0.000 |
| v3 | YOLO (final, 40 epochs) | 0.762 | 0.274 | 0.454 | 0.443 (0.33–0.58) | 0.565 | 0.056 |

By source (v3, directed-edge F1):

| boxes | handout (2) | arXiv (7) | Commons (9) |
|---|---|---|---|
| GT | 0.53 | 0.52 | 0.79 |
| YOLO (final) | 0.27 | 0.39 | 0.59 |
| YOLO (epoch 16) | 0.44 | 0.40 | 0.62 |
| contour | 0.24 | 0.32 | 0.57 |

Direction accuracy on edges whose endpoints were found correctly (v3, GT boxes):

| GT evidence | edges | accuracy |
|---|---|---|
| implicit | 49 | 1.000 |
| explicit | 70 | 0.971 |

Edge error attribution (v3, GT boxes): missed edges path tracing 33, port association 32, detection 16, direction 2; extra edges spurious node 41, port association 11, direction 2.


SPICE structure check (placeholder block models):

- SPICE skeletons from GT graphs: 18/18 non-empty decks parse and reach an operating point in ngspice-41 with placeholder block models.
- SPICE skeletons from YOLO (epoch 16) graphs: 17/17 non-empty decks parse and reach an operating point in ngspice-41 with placeholder block models.
- SPICE skeletons from YOLO (final) graphs: 16/17 non-empty decks parse and reach an operating point in ngspice-41 with placeholder block models.

## Error analysis

1. **Direction is not the bottleneck; structure is.** Once both endpoints of an edge are found, its direction is right
   97–100% of the time. That holds both for edges with an explicit arrowhead and for implicit ones resolved by
   symbols, propagation or layout conventions. On synthetic data the layout fallback lifts directed F1 from about 0.93
   to 0.98 and decides 94% of its edges correctly. Arrowhead-decided edges are 100% correct.
2. **Path tracing in compact figures.** In the CTSD modulator (tc08), the summing nodes, gains and integrators nearly
   touch, so masking the blocks erased the short wires between them. Linking blocks across short gaps (v3) recovers
   part of this. Bit buses drawn as parallel lines between two blocks (SAR → DAC in tc17), wire hops at crossings
   (tc06) and "• • •" continuation marks also break tracing.
3. **Spurious ports.** Text near a free wire fragment becomes a port that the ground truth does not have. Examples are
   annotation text like "Upstream converter", formula labels, and component designators. This is the largest source
   of extra edges. Requiring a port's wire to reach a block (v3) removes part of it.
4. **Labels.** Block-label accuracy is about 0.5 on real figures, against 0.77 with OCR on synthetic. Many reference
   diagrams name a block with a caption above an icon-filled box (~, ÷m, a filter icon, "vco"), and
   one caption often spans two blocks ("IF Amplifier & Filter"). OCR also misreads Greek letters and sub/superscripts.
5. **Detection domain gap.** YOLO is near-perfect on held-out synthetic data (F1 0.96–1.00 for every class) but finds
   only about 77% of real blocks. It misses:
   - very large thick-outlined boxes (SAR and DAC in tc17);
   - gradient-filled boxes with no outline (tc18);
   - icon blocks drawn with very thick strokes (tc15).

   It also mistakes text areas or letters ("O" in EOC) for blocks. Adding the contour detector's extra blocks raises
   recall but lowers precision, and does not improve edges. Real-data quality also varied across checkpoints: directed
   F1 was 0.44–0.52 for checkpoints that were all near-perfect on synthetic validation, so synthetic validation cannot
   pick the checkpoint that transfers best. We report the final weights, selected on synthetic validation. Clean reference-style diagrams (Commons, directed F1 0.79
   with GT boxes) are much easier than paper figures (arXiv, 0.52).

## Limitations

- The detector is trained only on synthetic data; no real diagrams were annotated for training.
- The test set is small (18 diagrams), so confidence intervals are wide.
- The test set was annotated by Claude (AI assistant) from the images. The proposal requires a team member who did not
  write the code to check each file before the numbers are final.
- The v3 fixes were chosen after looking at v1's test errors, so v3 test numbers are optimistic; v1 is the unbiased result.

## Example outputs

![True boxes (gtblocks), Analog PLL (tc12): 5 of 6 edges correct; the input port is missed because its label sits above the wire end.](figures/real_gtblocks_tc12.png)

![YOLO end to end, TDTL loop (tc04): the loop structure is recovered, but the "Input Signal" text area is detected as a block.](figures/real_yolo_tc04.png)

![YOLO end to end, SAR ADC (tc17): failure case. The large thick-outlined SAR and DAC boxes are missed (domain gap).](figures/real_yolo_tc17.png)

![True boxes, CTSD modulator (tc08): abutting summing nodes and gains, plus "• • •" continuations, break wire tracing.](figures/real_gtblocks_tc08.png)
