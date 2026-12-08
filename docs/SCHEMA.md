# Output formats

Ground truth and predictions use the same format: one JSON file per diagram. The JSON Schema is in
`code/block-diagram-pipeline/bdp/schema.py`, and `validate()` also checks that every edge endpoint and every
`parent` refers to an existing node. The handout's format and the SPICE skeleton are both derived from this file.

## Graph JSON

| field | contents |
|---|---|
| `image_id`, `image_size`, `kind` | the diagram, its size in pixels, and `ground_truth` or `prediction` |
| `blocks[]` | `id`, `label` (null if none was read), `shape` (`rect`, `triangle`, `circle`, `component`), `orientation` of a triangle (`r`, `l`, `u`, `d`), `bbox` [x0, y0, x1, y1], `label_bbox`, and `parent`, the enclosing subsystem |
| `subsystems[]` | `id`, `label`, `bbox` and `parent` (for nested subsystems) |
| `ports[]` | external ports: `id` (normalized name), `label_raw` (as printed), `kind` (`input`, `output`, `inout`, `unknown`), `bbox`, `terminal` (`circle`, `square`, `none`), `parent` |
| `power_rails[]` | `name` (normalized, e.g. `VDD`), `label_raw` and `attached_to`, the blocks the rail connects to |
| `signal_edges[]` | `id`, `from`, `to` (block or port ids), `net`, `label` (wire label), `direction_evidence` (`explicit`: an arrowhead, symbol or port pin shows the direction; `implicit`: it does not), `direction_source` (the rule that decided it: `arrowhead`, `symbol`, `port_label`, `side_consistency`, `single_driver`, `layout`, `unresolved`), `status` (`resolved` or `ambiguous`), `polyline` |
| `nets[]` | traced wires: endpoints, segments, junctions and crossings |
| `feedback_loops[]` | each loop as a list of node ids (strongly connected components) |
| `flags[]` | validation findings: dangling wires, nets with no driver or several, unbound labels, isolated blocks |
| `arrowheads`, `junction_dots`, `port_terminals`, `texts` | the raw Stage 1 and Stage 2 detections |

One edge is written per driver→sink wire. Differential pairs, two-wire links and buses are parallel edges.
Ground-truth files also carry an `annotation` record: `status`, `annotator`, `checker`, `created` and `notes`.

## Handout format

`pred_handout/<id>.json` is the handout's minimal format, projected from the graph:

```json
{"blocks": [{"id": "B1", "label": "Differential amplifier"}],
 "signal_edges": [{"from": "IN_MINUS", "to": "B1"}],
 "power_rails": ["VCC", "VEE"]}
```

## SPICE subcircuit skeleton

`export_spice.py` writes one deck per graph:

```
.SUBCKT <SUBSYSTEM> <interface inputs> <interface outputs> <rails>
X<block> <input nets> <output nets> <rails> <TYPE>
.ENDS
```

Nets are named from wire labels when there is one, otherwise from the external port they reach, otherwise `N<k>`.
With `--check`, every block type gets a placeholder subcircuit (each pin tied to ground through 1 GΩ), and
`ngspice -b` checks that the deck parses and reaches an operating point. That shows the netlist is well formed, not
that the circuit is correct. Example, from the ground truth of handout Fig. 1(a):

```
.SUBCKT TOP IN_MINUS IN_PLUS OUT VCC VEE
XB1 IN_MINUS IN_PLUS N3 VCC VEE DIFFERENTIAL_AMPLIFIER
XB2 N3 N4 VCC VEE VOLTAGE_AMPLIFIER
XB3 N4 OUT VCC VEE OUTPUT_AMPLIFIER
.ENDS TOP
```
