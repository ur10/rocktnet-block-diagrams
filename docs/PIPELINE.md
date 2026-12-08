# Pipeline architecture

An image goes through five stages. Each stage writes its result into one shared graph document (the format is in
[SCHEMA.md](SCHEMA.md)). The code is in `code/block-diagram-pipeline/bdp/pipeline/`, and
`run_block_pipeline.py` runs all five stages.

| stage | file | what it does |
|---|---|---|
| 1. Detection | `stage1_yolo.py`, `stage1_contour.py` | Detects seven classes: `block_rect`, `block_triangle`, `block_circle`, `subsystem`, `arrowhead`, `port_terminal`, `junction_dot`. YOLO11s is trained on 3,000 synthetic diagrams; the contour detector is the no-training baseline. Triangle orientation comes from an ink test on the four sides of the box |
| 2. Text | `stage2_ocr.py`, `stage2_text.py` | Reads text with EasyOCR, or takes the exact words of a vector PDF figure. Binds text inside a block to the block name, captions next to symbols, and subsystem titles. Tokens that a free wire end points at are left for Stage 4 |
| 3. Wires | `stage3_trace.py` | Erases blocks, text, arrowheads and terminals, keeping subsystem outlines only where a wire crosses them, then skeletonizes. Merges the false clusters a skeleton makes at bends and prunes spurs, keeping a spur that ends at an arrowhead or block. A T-connection or dotted crossing is a junction; an undotted 4-way crossing is two wires. Groups wires into nets and attaches each free end to an arrowhead, block side or port terminal |
| 4. Direction | `stage4_resolve.py` | Binds port and rail names to free wire ends and wire labels to nets, then gives each net one driver. Evidence, strongest first: `arrowhead`; `symbol` (amplifier apex, +/− signs at summing nodes); `port_label` (IN/OUT meaning); `side_consistency`; `single_driver`; `layout` (a greedy completion from drawing conventions, switched off with `--no-layout`). Nets named VDD/VCC/VSS/VEE/GND become power rails. Block containment gives the hierarchy |
| 5. Graph | `stage5_graph.py` | Builds a `networkx.MultiDiGraph`, so cycles and parallel edges are allowed. Reports feedback loops as strongly connected components. Flags dangling wires, nets with no driver or several, unbound labels and isolated blocks. Writes the JSON and an overlay image |
| SPICE | `bdp/spice.py` | One `.SUBCKT` per subsystem and one X-instance per block, with pins ordered inputs, outputs, rails, as in the handout's example |
| Simulation | `bdp/behavioral.py` | For a diagram whose source states its block values: an ngspice XSPICE netlist built from the graph and a parameter sheet ([SIMULATION.md](SIMULATION.md)) |

Each edge records the evidence that fixed its direction. An edge the pipeline cannot direct is kept and marked
`ambiguous`, not dropped or guessed.

## Synthetic data generator

`bdp/synth/` produces diagrams with exact ground truth. It has four parts:
- `templates.py`: architecture templates (PLL, ΣΔ, SAR ADC, LDO, buck, receivers including I/Q, transmitter,
  TIA with AGC, multi-stage op-amp, CDR), plus random graphs with feedback;
- `layout.py`: layered placement, with pins that respect symbol meaning;
- `route.py`: grid A* Manhattan routing, with perpendicular-only crossings, T-junctions for fan-out and crossable
  subsystem boundaries;
- `render.py`: randomized JSSC-like style (fonts, line widths, filled, open and barbed arrowheads, dots, fills,
  dashed and dotted boundaries, blur, JPEG and noise).

Labels are exact by construction. Each image comes with its GT JSON and YOLO labels.

![A synthetic ΣΔ-modulator diagram.](figures/synthetic_example.png)

![A synthetic buck-converter diagram with its exact ground truth drawn over it: blocks in blue, triangle blocks in purple, ports in red, edges in orange (direction implicit, no arrowhead on that wire).](figures/synthetic_gt_example.png)
