# Simulation case studies

Two block diagrams whose papers state every block value needed to simulate them. They extend the one simulatable
diagram of the common test set (tc08). They are kept separate from the 18-diagram test set, so the test-set
numbers do not change.

| id | source | license | figure | blocks | edges | ports | subsystems |
|---|---|---|---|---|---|---|---|
| sc01 | arXiv [2104.13618](https://arxiv.org/abs/2104.13618), p. 2 | CC BY-NC-ND 4.0 | Fig. 2: fifth-order CRFF delta-sigma modulator | 27 | 36 | 2 | 0 |
| sc02 | arXiv [2608.19473](https://arxiv.org/abs/2608.19473), p. 2 | CC BY 4.0 | Figure 1: PSEC6 chip with its 10.24 GHz PLL | 15 | 33 | 5 | 4 (nested) |

Both figures are raster or outlined drawings with no PDF text, so their text tokens come from EasyOCR.

## Files

- `images/scNN.png`: the crops, made with `tools/harvest_pdf_figures.py` (page, rectangle and zoom in `sources.json`).
- `tokens/scNN.json`: the OCR text tokens Stage 2 uses.
- `gt/scNN.json`: the ground truth, in the pipeline's schema.
- `sources.json`: provenance and license.

## Annotation

The ground truth is written in `code/block-diagram-pipeline/annotation/sim_cases_spec.py` with the test set's
conventions, and built with
`python annotation/build_gt.py --data ../../data/block_diagrams/sim_cases --spec annotation.sim_cases_spec --drafts <dir>`.
Per-diagram decisions are in each file's `annotation.notes`. Like the test set, it was annotated by Claude (AI
assistant) from the images and still needs a second team member's check (`annotation.checker`).

The block values used for simulation are not part of the ground truth. They are in the parameter sheets
`code/block-diagram-pipeline/sim/sc01_crff.json` and `sim/sc02_psec6_pll.json`, each value with its page and quote.
