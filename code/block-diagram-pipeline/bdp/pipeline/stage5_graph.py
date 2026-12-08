"""Stage 5: assemble the prediction document, build the directed multigraph, validate, export."""
from __future__ import annotations

import networkx as nx

from ..common import SCHEMA_VERSION, r1


def assemble(image_id, size, blocks, subsystems, tr, res, meta=None):
    G = nx.MultiDiGraph()
    for b in blocks:
        G.add_node(b["id"], kind="block")
    for p in res["ports"]:
        G.add_node(p["id"], kind="port")
    for e in res["signal_edges"]:
        G.add_edge(e["from"], e["to"], key=e["id"], source=e["direction_source"])
    flags = list(res["flags"])
    simple = nx.DiGraph(G)
    loops = sorted(sorted(c) for c in nx.strongly_connected_components(simple) if len(c) > 1)
    rail_blocks = {b for r in res["power_rails"] for b in r["attached_to"]}
    for b in blocks:
        n_in, n_out = G.in_degree(b["id"]), G.out_degree(b["id"])
        if n_in == 0 and n_out == 0 and b["id"] not in rail_blocks:
            flags.append({"type": "isolated_block", "node": b["id"], "xy": list(r1(_c(b["bbox"])))})
        elif n_in == 0:
            flags.append({"type": "block_without_input", "node": b["id"]})
        elif n_out == 0:
            flags.append({"type": "block_without_output", "node": b["id"]})
    nets = []
    for net in tr["nets"]:
        nets.append({"id": net["id"], "label": " ".join(t["text"] for t in net.get("labels", [])) or None,
                     "rail": net.get("rail"),
                     "endpoints": [{"node": e.get("node"), "kind": e.get("kind"), "xy": r1(e["xy"]),
                                    "tip": r1(e["tip"]) if e.get("tip") else None, "side": e.get("side"),
                                    "arrowhead": e.get("arrowhead") is not None, "role": e.get("role"),
                                    "source": e.get("src")} for e in net["ends"]],
                     "segments": [[r1(p) for p in s] for s in net["segments"]],
                     "junctions": [r1(c) for c in net["junctions"]]})
    doc = {
        "schema_version": SCHEMA_VERSION, "image_id": image_id, "image_size": [int(size[0]), int(size[1])],
        "kind": "prediction", "blocks": blocks, "subsystems": subsystems, "ports": res["ports"],
        "power_rails": res["power_rails"], "signal_edges": res["signal_edges"], "nets": nets,
        "crossings": [r1(c) for c in tr["crossings"]], "feedback_loops": loops, "flags": flags,
        "meta": meta or {},
    }
    return doc


def _c(b):
    return ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
