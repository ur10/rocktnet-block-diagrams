# block-diagram-pipeline

The code that turns a block-diagram image into a directed graph. Results and documentation are at the
repository root: [README](../../README.md) and [docs/](../../docs/).

```bash
pip install -r ../../requirements.txt
python -m pytest -q tests/
python run_block_pipeline.py --images <dir> --mode contour --out runs/real            # any images, no GT needed
python run_block_pipeline.py --images <dir> --mode yolo --weights <best.pt> --out runs/real
python evaluate.py --gt <gt dir> --pred runs/real/pred                               # needs GT
python export_spice.py --graphs runs/real/pred --out runs/real/spice --check          # SPICE skeleton + ngspice check
```

| to | see |
|---|---|
| understand the stages and the synthetic generator | [docs/PIPELINE.md](../../docs/PIPELINE.md) |
| read the output formats | [docs/SCHEMA.md](../../docs/SCHEMA.md) |
| choose a `--mode` | [docs/EXPERIMENTS.md](../../docs/EXPERIMENTS.md#run-modes-where-the-errors-come-from) |
| reproduce a number | [docs/REPRODUCE.md](../../docs/REPRODUCE.md) |
| find a file | [docs/REPO_LAYOUT.md](../../docs/REPO_LAYOUT.md) |
| annotate or check the test set | [annotation/TEST_SET.md](annotation/TEST_SET.md) |

## Next steps

1. Close the detector's domain gap. Fine-tune YOLO on real diagrams: harvest crops with
   `tools/harvest_pdf_figures.py` and annotate them with the drafting tools, keeping them separate from the test
   set. Extend the generator with large thick boxes, outline-less gradient boxes, abutting blocks and bus lines.
2. Have a second team member check the test-set annotations (`annotation.checker`).
3. Add RoCktNet's HAWPv3 tracing backend behind the `trace()` interface and compare it with the skeleton backend.
4. Widen generator coverage: arrowheads in the middle of a wire, component symbols (R/C/ground) inside block
   diagrams, differential pairs, triangle-shaped subsystems as in handout Fig. 1(a).
5. Extend behavioral simulation beyond tc08 (for example `s_xfer` loop filters for PLLs) wherever a source states
   the block values.
