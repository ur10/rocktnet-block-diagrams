#!/usr/bin/env python3
"""Build ground-truth JSON from an annotation spec (default: annotation/test_common_spec.py).

    python annotation/build_gt.py --data data/block_diagrams/test_common --drafts <draft_view out dir> [--overlays DIR]
    python annotation/build_gt.py --data data/block_diagrams/sim_cases --spec annotation.sim_cases_spec --drafts <dir>
"""
import argparse
import datetime
import importlib
import json
import sys
from pathlib import Path

import networkx as nx
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bdp.common import SCHEMA_VERSION, canonical_port_name, rail_canonical, save_json  # noqa: E402
from bdp.schema import validate  # noqa: E402
from bdp.viz import draw_graph  # noqa: E402


def box_of(ref, dets):
    if isinstance(ref, str) and ref.startswith("D"):
        return [round(float(v), 1) for v in dets[int(ref[1:])]["bbox"]]
    return [float(v) for v in ref]


def build(iid, spec, dets, size, source):
    blocks = []
    for bid, label, shape, ref in spec["blocks"]:
        b = {"id": bid, "label": label, "shape": shape, "bbox": box_of(ref, dets), "parent": None,
             "orientation": None, "label_bbox": None}
        if shape == "triangle":
            b["orientation"] = spec.get("orient", {}).get(bid, "r")
        blocks.append(b)
    subs = []
    for sid, label, ref, members in spec.get("subsystems", []):
        subs.append({"id": sid, "label": label, "shape": "rect", "bbox": box_of(ref, dets), "parent": None,
                     "members": members})
        for b in blocks:
            if b["id"] in members:
                b["parent"] = sid
    for s in subs:                                   # nesting: a subsystem listed as another's member
        for o in subs:
            if s["id"] in o["members"]:
                s["parent"] = o["id"]
    ports, used = [], set()
    for label, kind, (x, y) in spec.get("ports", []):
        pid = canonical_port_name(label)
        k = 2
        while pid in used:
            pid, k = f"{canonical_port_name(label)}_{k}", k + 1
        used.add(pid)
        ports.append({"id": pid, "label_raw": label, "kind": kind, "bbox": [x - 6, y - 6, x + 6, y + 6],
                      "terminal": "none", "parent": None})
    ref = {}
    for p in ports:
        ref[p["label_raw"]] = ref[canonical_port_name(p["label_raw"])] = ref[p["id"]] = p["id"]
    node = lambda x: x if any(b["id"] == x for b in blocks) else ref.get(x, x)
    edges = [{"id": f"E{k}", "from": node(u), "to": node(v), "direction_evidence": "explicit" if ev == "e" else "implicit"}
             for k, (u, v, ev) in enumerate(spec["edges"], 1)]
    rails = [{"name": rail_canonical(n), "label_raw": n, "attached_to": att, "bbox": None}
             for n, att in spec.get("rails", [])]
    G = nx.DiGraph((e["from"], e["to"]) for e in edges)
    loops = sorted(sorted(c) for c in nx.strongly_connected_components(G) if len(c) > 1)
    return {"schema_version": SCHEMA_VERSION, "image_id": iid, "file": f"images/{iid}.png",
            "image_size": list(size), "kind": "ground_truth", "source": source.get("source", "test_common"),
            "blocks": blocks, "subsystems": subs, "ports": ports, "power_rails": rails, "signal_edges": edges,
            "feedback_loops": loops, "flags": [],
            "annotation": {"status": "annotated", "annotator": "Claude (AI assistant) from the images",
                           "checker": spec.get("checker"), "created": datetime.date.today().isoformat(),
                           "notes": spec.get("notes", "")}}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data", required=True)
    ap.add_argument("--drafts", required=True)
    ap.add_argument("--overlays")
    ap.add_argument("--spec", default="annotation.test_common_spec", help="module that defines SPEC")
    a = ap.parse_args()
    SPEC = importlib.import_module(a.spec).SPEC
    D = Path(a.data)
    sources = {s["image_id"]: s for s in json.loads((D / "sources.json").read_text())}
    n_bad = 0
    for iid, spec in SPEC.items():
        dets = json.loads((Path(a.drafts) / f"{iid}_draft.json").read_text())["detections"]
        img = Image.open(D / "images" / f"{iid}.png")
        gt = build(iid, spec, dets, img.size, sources.get(iid, {}))
        errs = validate(gt)
        if errs:
            n_bad += 1
            print(iid, "ERRORS", errs)
        save_json(gt, D / "gt" / f"{iid}.json")
        if a.overlays:
            Path(a.overlays).mkdir(parents=True, exist_ok=True)
            draw_graph(img, gt, title=f"{iid} GT: {len(gt['blocks'])} blocks, {len(gt['signal_edges'])} edges, "
                                      f"{len(gt['ports'])} ports, loops={len(gt['feedback_loops'])}"
                       ).save(Path(a.overlays) / f"{iid}.png")
        print(f"{iid}: {len(gt['blocks'])} blocks, {len(gt['ports'])} ports, {len(gt['signal_edges'])} edges, "
              f"{len(gt['power_rails'])} rails, {len(gt['subsystems'])} subsystems")
    print(f"{len(SPEC)} files, {n_bad} with schema errors")


if __name__ == "__main__":
    main()
