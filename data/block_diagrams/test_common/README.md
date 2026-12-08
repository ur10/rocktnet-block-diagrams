# Common test set for Part B (block-diagram understanding)

No common test set was distributed, so we assembled this one: **18 real block diagrams** in three styles.
- **IEEE-style paper figures:** 7 crops from open-access arXiv circuit papers.
- **Reference-style diagrams:** 9 from Wikimedia Commons, all freely licensed.
- **The handout's own examples:** Fig. 1(a) and 1(b).

None of these images were used for training or for tuning before the frozen evaluation.

Totals: 134 blocks, 200 signal edges (128 explicit, 72 implicit), 39 ports,
12 feedback loops, 6 subsystems, 7 power rails.

| id | source | license | text tokens | blocks | edges (explicit) | ports | loops |
|---|---|---|---|---|---|---|---|
| tc01 | Handout Fig. 1(a): three-stage operational amplifier (official example GT in the handout) | course handout | ocr | 3 | 5 (0) | 3 | 0 |
| tc02 | Handout Fig. 1(b): TIA with automatic gain control and feedback paths | course handout | ocr | 6 | 15 (12) | 6 | 1 |
| tc04 | arXiv [1607.05185v2](https://arxiv.org/abs/1607.05185v2), p.1: Fig. 1: Time Delay Tanlock Loop (TDTL) Architecture [1].… | author copyright (arXiv license); regenerate from the PDF | pdf_vector_text | 6 | 10 (10) | 2 | 1 |
| tc05 | arXiv [1802.07159v1](https://arxiv.org/abs/1802.07159v1), p.3: Fig. 8 Cascaded converter systems… | author copyright (arXiv license); regenerate from the PDF | ocr | 4 | 6 (0) | 0 | 0 |
| tc06 | arXiv [2001.03553v1](https://arxiv.org/abs/2001.03553v1), p.2: Fig. 4: Circuit schematic of a clock data recovery system.… | author copyright (arXiv license); regenerate from the PDF | pdf_vector_text | 11 | 19 (9) | 2 | 1 |
| tc07 | arXiv [2305.12503v1](https://arxiv.org/abs/2305.12503v1), p.3: Fig. 1: Block architecture for glucose level monitoring.… | author copyright (arXiv license); regenerate from the PDF | ocr | 8 | 16 (15) | 5 | 1 |
| tc08 | arXiv [2311.06983v4](https://arxiv.org/abs/2311.06983v4), p.14: Fig. 28. Generic CTSD modulator with a CIFB structure with f… | author copyright (arXiv license); regenerate from the PDF | pdf_vector_text | 23 | 32 (22) | 3 | 1 |
| tc09 | arXiv [2505.09172v1](https://arxiv.org/abs/2505.09172v1), p.2: Fig. 2. A typical SAR ADC architecture, which is assumed in… | author copyright (arXiv license); regenerate from the PDF | ocr | 6 | 12 (4) | 3 | 1 |
| tc10 | arXiv [2511.06580v1](https://arxiv.org/abs/2511.06580v1), p.4: Fig. 5. Compressive sensing photoacoustic receiver imaging s… | author copyright (arXiv license); regenerate from the PDF | pdf_vector_text | 8 | 10 (10) | 1 | 0 |
| tc12 | Wikimedia Commons [Analog PLL (block diagram).PNG](https://commons.wikimedia.org/wiki/File:Analog_PLL_(block_diagram).PNG) | CC BY 3.0 | ocr | 4 | 6 (6) | 2 | 1 |
| tc13 | Wikimedia Commons [All Digital PLL (block diagram).PNG](https://commons.wikimedia.org/wiki/File:All_Digital_PLL_(block_diagram).PNG) | CC BY 3.0 | ocr | 3 | 6 (6) | 3 | 1 |
| tc14 | Wikimedia Commons [PLL frequency synthesizer 2.svg](https://commons.wikimedia.org/wiki/File:PLL_frequency_synthesizer_2.svg) | CC0 | ocr | 7 | 8 (5) | 1 | 1 |
| tc15 | Wikimedia Commons [Phase locked loop.svg](https://commons.wikimedia.org/wiki/File:Phase_locked_loop.svg) | CC0 | ocr | 3 | 5 (2) | 2 | 1 |
| tc16 | Wikimedia Commons [Receiver with frequency synthesizer.svg](https://commons.wikimedia.org/wiki/File:Receiver_with_frequency_synthesizer.svg) | CC0 | ocr | 10 | 10 (5) | 0 | 0 |
| tc17 | Wikimedia Commons [SA ADC block diagram.png](https://commons.wikimedia.org/wiki/File:SA_ADC_block_diagram.png) | CC BY-SA 2.5 | ocr | 4 | 12 (8) | 4 | 1 |
| tc18 | Wikimedia Commons [SMPS Block Diagram.svg](https://commons.wikimedia.org/wiki/File:SMPS_Block_Diagram.svg) | CC BY-SA 3.0 | ocr | 5 | 7 (7) | 2 | 1 |
| tc19 | Wikimedia Commons [Superheterodyne receiver block diagram.svg](https://commons.wikimedia.org/wiki/File:Superheterodyne_receiver_block_diagram.svg) | CC0 | ocr | 9 | 8 (2) | 0 | 0 |
| tc20 | Wikimedia Commons [Double-conversion superheterodyne receiver block diagram.svg](https://commons.wikimedia.org/wiki/File:Double-conversion_superheterodyne_receiver_block_diagram.svg) | CC0 | ocr | 14 | 13 (5) | 0 | 0 |

*Text tokens* tells Stage 2 where its words come from:
- **pdf_vector_text:** the exact words of a vector figure, read from the PDF.
- **ocr:** EasyOCR, used for raster figures and the Commons and handout images.

## Files

- `images/tcNN.png`: RGB with transparency flattened onto white.
- `tokens/tcNN.json`: the text tokens Stage 2 uses.
- `gt/tcNN.json`: the ground truth, in the pipeline's schema.
- `sources.json`: provenance. For arXiv figures it gives the page, crop rectangle (PDF points) and zoom, so a
  crop can be regenerated from the PDF with `tools/harvest_pdf_figures.py`. Publishing the arXiv crops
  themselves needs the paper's license to allow it.

## Annotation

The ground truth is written in `annotation/test_common_spec.py` and built with `annotation/build_gt.py`. The
conventions are in that file's docstring:
- one edge per driver→sink wire, with parallel wires counted separately (differential pairs, two-wire power links, buses);
- supply connections are power rails, not edges;
- `explicit` means an arrowhead or port pin shows the direction;
- passive components count only where they sit on the signal path;
- antennas, speakers and sources are component blocks.

Per-diagram decisions are recorded in each file's `annotation.notes`.

Two candidate figures were dropped because their signal direction can't be annotated unambiguously:
- `tc03`: a transistor/RC-level LDO;
- `tc11`: a dense multi-channel chip with bus bundles.

**Annotator and checking:** Claude (AI assistant) annotated every file from the images (`annotation.annotator`).
The proposal requires a second team member to check each file (`annotation.checker`, currently empty) before
the numbers are final.

## Checking the annotations (second team member)

1. Open `report/test_set_gt_review.pdf`, which you build with `python annotation/review_pdf.py --data <test_common> --out review.pdf`.
   Each page shows one diagram with its GT boxes, ports and every edge as a numbered arrow (green = explicit,
   orange = implied), plus the edge list.
2. Fix any error in `annotation/test_common_spec.py`. Blocks, ports, edges and rails are listed per diagram.
3. Set the checker by adding `checker="<name>"` to that diagram's entry, or by editing `annotation.checker` in
   the GT file after building. Then rebuild:
   `python annotation/build_gt.py --data <test_common> --drafts <annotation/draft_view.py output>`.
4. Re-run `bash scripts/eval_test_common.sh <weights>` and `report/build.sh`. Every reported number updates.
