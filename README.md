# Block-diagram understanding for RoCktNet (Part B, Option 1)

This repository converts a circuit block-diagram image into a directed graph. The graph holds:
- labeled blocks with shape and orientation;
- external ports, power rails and subsystem hierarchy;
- signal edges, each recording the evidence that fixed its direction.

From the graph it exports a JSON graph format and a SPICE subcircuit skeleton. It is an extension of
[RoCktNet](https://github.com/xz-group/RoCktNet) and follows its step-wise structure, but does not depend on
RoCktNet's code.

| path | contents |
|---|---|
| `code/block-diagram-pipeline/` | the pipeline (detection, text, wire tracing, direction, graph), synthetic data generator, evaluator, annotation tools and behavioral ngspice simulation. Setup, usage and results are in its [README](code/block-diagram-pipeline/README.md) |
| `data/block_diagrams/test_common/` | the common real test set: 18 diagrams with ground-truth graphs and text tokens ([README](data/block_diagrams/test_common/README.md)) |

The synthetic datasets, trained weights and run outputs are not versioned. They can be regenerated with
`code/block-diagram-pipeline/scripts/reproduce_synthetic.sh` and `train_yolo.py`.

**Test-set images.** The Wikimedia Commons diagrams carry the licenses listed in `sources.json` (CC0, CC BY,
CC BY-SA). The arXiv figure crops and the two handout figures belong to their authors and are included only for
evaluation. Their sources are listed in `sources.json`.
