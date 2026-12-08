#!/usr/bin/env python3
"""Validate ground-truth files and render overlays for the checker.

    python annotation/check_gt.py --gt data/test_common/gt --images data/test_common/images --overlays out/
Checks: JSON schema, unknown edge endpoints, duplicate ids, blocks with no edges, parent references,
annotation status. Recomputes feedback_loops from the edges.
"""
import argparse
import sys
from pathlib import Path

import networkx as nx
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bdp.common import load_json, save_json  # noqa: E402
from bdp.schema import validate  # noqa: E402
from bdp.viz import draw_graph  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--gt", required=True)
    ap.add_argument("--images", required=True)
    ap.add_argument("--overlays")
    ap.add_argument("--fix-loops", action="store_true", help="write recomputed feedback_loops back")
    a = ap.parse_args()
    bad = 0
    for p in sorted(Path(a.gt).glob("*.json")):
        g = load_json(p)
        errs = validate(g)
        used = {x for e in g["signal_edges"] for x in (e["from"], e["to"])}
        warn = [f"block {b['id']} has no signal edges" for b in g["blocks"]
                if b["id"] not in used and not any(b["id"] in r.get("attached_to", []) for r in g["power_rails"])]
        st = g.get("annotation", {}).get("status")
        if st != "checked":
            warn.append(f"annotation status is {st!r} (not 'checked')")
        G = nx.DiGraph((e["from"], e["to"]) for e in g["signal_edges"])
        loops = sorted(sorted(c) for c in nx.strongly_connected_components(G) if len(c) > 1)
        if a.fix_loops:
            g["feedback_loops"] = loops
            save_json(g, p)
        if errs or warn:
            bad += bool(errs)
            print(f"{p.name}: {len(errs)} errors, {len(warn)} warnings")
            for m in errs + warn:
                print("   ", m)
        if a.overlays:
            img = Image.open(Path(a.images) / f"{g['image_id']}.png")
            Path(a.overlays).mkdir(parents=True, exist_ok=True)
            draw_graph(img, g, title=f"{g['image_id']} GT  edges={len(g['signal_edges'])} loops={len(loops)}").save(
                Path(a.overlays) / f"{g['image_id']}.png")
    print(f"{bad} files with schema errors")


if __name__ == "__main__":
    main()
