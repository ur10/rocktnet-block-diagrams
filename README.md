# RoCktNet extension, Part B (Option 1): block diagrams → directed graphs

EECE 7398 final project, Topic 1, Part B, Option 1. This repo turns an image of a system-level circuit block
diagram into a directed **graph**: labeled blocks, external ports, power rails, subsystem hierarchy and the signal
connections between them. Every connection records the evidence that fixed its direction (an arrowhead, a symbol,
a port name or a drawing convention). A connection whose direction cannot be decided is kept and marked
ambiguous instead of guessed. The graph is exported in the handout's format and as a SPICE subcircuit skeleton.
Where the source paper states the block values, an ngspice simulation checks the paper's claims. The experiments
measure where the errors come from: finding blocks, reading text, tracing wires or deciding direction.

## How to read the numbers

- An **edge** is one directed connection from a driver to a sink, for example PFD → loop filter.
- **Directed-edge F1** counts an edge as correct only if both of its ends are the right blocks or ports and it
  points the right way. Precision is the share of our edges that are correct; recall is the share of the reference
  edges we found; F1 is their harmonic mean, from 0 to 1, higher is better.
- A **block** counts as found when its box overlaps the reference box (IoU ≥ 0.5). A **port** is found by name, or
  else by position.
- **Exact graph**: every block, port and directed edge of the diagram is right, with nothing extra.
- **Real test set**: 18 hand-annotated diagrams from arXiv papers, Wikimedia Commons and the handout.
  **Synthetic held-out set**: 300 generated diagrams whose answers are exact by construction.
- **v1** is the pipeline frozen before any test result was seen. **v3** adds three fixes chosen by studying v1's
  test errors, so v3's test numbers are optimistic.

## Headline result

Real test set, 18 diagrams. The rows differ only in where the block boxes come from:

| Block boxes from | Blocks F1 | Directed-edge F1, v1 (frozen) | Directed-edge F1, v3 (95% CI) | Exact graphs, v3 |
|---|---|---|---|---|
| Ground truth (isolates wires, text and direction) | 1.00 | 0.56 | 0.63 (0.49–0.79) | 4 of 18 |
| YOLO11s, trained on synthetic diagrams only | 0.76 | 0.41¹ | 0.44 (0.33–0.58) | 1 of 18 |
| Contour detector, no training | 0.74 | 0.37 | 0.42 (0.29–0.58) | 1 of 18 |

¹ v1 used an epoch-16 checkpoint, because the final weights were not ready yet.

On the 300 synthetic held-out diagrams, given the true boxes and text, the same pipeline reaches 0.98 directed-edge
F1. There, YOLO detects every class with F1 0.95–1.00.

Direction is not the bottleneck. Once both ends of an edge are found, its direction is right 97–100% of the time,
with or without an arrowhead. The losses are structural:
- wires are lost in compact figures where blocks nearly touch;
- ports are invented from annotation text;
- captions name icon-filled blocks;
- the synthetic-trained detector finds only 78% of real blocks.

Clean reference-style diagrams (Wikimedia Commons, 0.79 directed-edge F1 with true boxes) are much easier than
paper figures (arXiv, 0.52).

**Simulation.** Three diagrams are simulated in ngspice with the block values their papers state, and each
paper's claims are checked against thresholds fixed before the runs:

| diagram (paper) | circuit | claims passed | notable result |
|---|---|---|---|
| tc08 (arXiv:2311.06983) | continuous-time ΣΔ, 3rd order | 2 of 3 | noise shaping 54 dB/decade; peak SQNR 1 dB short of the criterion |
| sc01 (arXiv:2104.13618) | discrete-time CRFF ΣΔ, 5th order, 3-bit | 3 of 3 | SQNR 73.0 dB at 0.7 FS against the paper's 73.5 dB |
| sc02 (arXiv:2608.19473) | charge-pump PLL of the PSEC6 chip | 1 of 3 | phase margin 8–16°, not the stated 50.13°; the paper's own transient agrees with the simulation |

For all three, the pipeline's own extracted graphs miss connections the simulation needs (for example 5 of the
PLL's 7 loop edges are found), so they cannot be simulated. That is an extraction error, not missing information.
sc01 and sc02 are kept apart from the 18-diagram test set. The other 17 test diagrams state no values, so their
structure is evaluated instead.

The reasoning and every number: [docs/RESULTS.md](docs/RESULTS.md) and [docs/SIMULATION.md](docs/SIMULATION.md).

## Where each Part B requirement is answered

| Handout requirement | Where |
|---|---|
| Parse block diagrams into labeled blocks, ports and directed connections | [docs/PIPELINE.md](docs/PIPELINE.md), [code/block-diagram-pipeline/bdp/pipeline/](code/block-diagram-pipeline/bdp/pipeline/) |
| Boundary and hierarchy information | subsystems and `parent` in [docs/SCHEMA.md](docs/SCHEMA.md); containment in Stage 4 of [docs/PIPELINE.md](docs/PIPELINE.md) |
| Optional SPICE-style subcircuit skeleton | [docs/SCHEMA.md](docs/SCHEMA.md) (SPICE section), [outputs/spice/](outputs/spice/) |
| Annotated test set: blocks, labels, ports, directed connections | [data/block_diagrams/test_common/](data/block_diagrams/test_common/) (`gt/`), with sources and conventions in its [README](data/block_diagrams/test_common/README.md); the two simulation cases in [data/block_diagrams/sim_cases/](data/block_diagrams/sim_cases/) |
| Block and port detection, directed-edge F1, graph and connectivity correctness | [docs/SCORING.md](docs/SCORING.md), [docs/RESULTS.md](docs/RESULTS.md), [outputs/scores.csv](outputs/scores.csv) |
| Brief error analysis | [docs/RESULTS.md](docs/RESULTS.md) (error analysis), [outputs/errors.csv](outputs/errors.csv) |
| Simulatable netlist run in ngspice and compared with stated specs: success, measured metrics, pass/fail, extraction errors vs missing information | [docs/SIMULATION.md](docs/SIMULATION.md), [outputs/sim_tc08/](outputs/sim_tc08/), [outputs/sim_cases/](outputs/sim_cases/) |
| Diagrams too underspecified to simulate: what is missing, and a structural evaluation | [docs/SIMULATION.md](docs/SIMULATION.md) (what each diagram type lacks), [docs/RESULTS.md](docs/RESULTS.md) |

## Quick start

Python 3.13, from this folder:

```
pip install -r requirements.txt
cd code/block-diagram-pipeline
python -m pytest -q tests/                                    # 9 tests, about 3 s
T=../../data/block_diagrams/test_common
python run_block_pipeline.py --images $T/images --gt $T/gt --mode contour --tokens-dir $T/tokens --out runs/contour
python evaluate.py --gt $T/gt --pred runs/contour/pred         # directed-edge F1 0.421, the contour row above
```

The YOLO weights are not in the repo. `train_yolo.py` trains them in about 1.2 hours on a laptop GPU. Every
command, its runtime and how to check the result: [docs/REPRODUCE.md](docs/REPRODUCE.md).

## Documentation

| Topic | File |
|---|---|
| **Repo organization** | [docs/REPO_LAYOUT.md](docs/REPO_LAYOUT.md): every folder and file, and what is not in the repo |
| | [docs/REPRODUCE.md](docs/REPRODUCE.md): run the pipeline and recreate each experiment |
| **Experiment setup** | [docs/EXPERIMENTS.md](docs/EXPERIMENTS.md): data splits, run modes, frozen and post-hoc versions, detector training |
| **Scientific documentation** | [docs/PIPELINE.md](docs/PIPELINE.md): the five stages and the synthetic data generator |
| | [docs/SCHEMA.md](docs/SCHEMA.md): the graph JSON, the handout format and the SPICE skeleton |
| | [docs/SCORING.md](docs/SCORING.md): matching, metrics and error attribution |
| | [data/block_diagrams/test_common/README.md](data/block_diagrams/test_common/README.md): the test set, its sources and annotation conventions |
| | [docs/SIMULATION.md](docs/SIMULATION.md): which diagrams can be simulated, the three ngspice case studies and their pass/fail results |
| | [data/block_diagrams/sim_cases/README.md](data/block_diagrams/sim_cases/README.md): the two simulation case-study diagrams |
| | [docs/RESULTS.md](docs/RESULTS.md): results, error analysis and limits |
