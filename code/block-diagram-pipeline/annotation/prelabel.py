#!/usr/bin/env python3
"""Turn pipeline predictions into DRAFT ground-truth files for annotators to correct.

    python annotation/prelabel.py --pred runs/test_contour/pred --images data/test_common/images \
        --out data/test_common/gt_draft --annotator "<name>"

The draft keeps only what an annotator must check: blocks, subsystems, ports, rails, signal edges.
Every edge gets direction_evidence = "implicit"; the annotator sets "explicit" where an arrowhead or a
port label in the image shows the direction. Pre-labels speed annotation up but can bias it, so the
checker (a second member) reviews every file with check_gt.py before it is used for scoring.
"""
import argparse
import datetime
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bdp.common import SCHEMA_VERSION, load_json, save_json  # noqa: E402


def draft(pred, annotator):
    keep_b = ("id", "label", "shape", "orientation", "bbox", "parent")
    return {
        "schema_version": SCHEMA_VERSION, "image_id": pred["image_id"], "file": f"images/{pred['image_id']}.png",
        "image_size": pred["image_size"], "kind": "ground_truth", "source": "test_common",
        "blocks": [{k: b.get(k) for k in keep_b} for b in pred["blocks"]],
        "subsystems": [{k: s.get(k) for k in ("id", "label", "shape", "bbox", "parent")} for s in pred.get("subsystems", [])],
        "ports": [{k: p.get(k) for k in ("id", "label_raw", "kind", "bbox", "terminal")} for p in pred["ports"]],
        "power_rails": [{k: r.get(k) for k in ("name", "label_raw", "attached_to", "bbox")} for r in pred["power_rails"]],
        "signal_edges": [{"id": e["id"], "from": e["from"], "to": e["to"], "label": e.get("label"),
                          "direction_evidence": "implicit"} for e in pred["signal_edges"]],
        "feedback_loops": [], "flags": [],
        "annotation": {"status": "draft", "prelabel_mode": pred.get("meta", {}).get("mode"),
                       "annotator": annotator, "checker": None,
                       "created": datetime.date.today().isoformat(), "notes": ""},
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pred", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--annotator", default="")
    a = ap.parse_args()
    n = 0
    for p in sorted(Path(a.pred).glob("*.json")):
        out = Path(a.out) / p.name
        if out.exists():
            print(f"skip {p.name}: draft exists (never overwrite annotator work)")
            continue
        save_json(draft(load_json(p), a.annotator), out)
        n += 1
    print(f"wrote {n} drafts to {a.out}")


if __name__ == "__main__":
    main()
