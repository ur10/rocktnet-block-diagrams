"""Generate a synthetic block-diagram dataset: images, ground-truth JSON, YOLO labels, previews.

    python make_synth.py --out ../../data/block_diagrams/synth --n 500 --seed 0
"""
from __future__ import annotations

import argparse
import json
import time
from collections import Counter
from pathlib import Path

import numpy as np

from ..common import DET_CLASSES, save_json
from ..schema import validate
from .layout import LayoutError, build
from .render import render, sample_style
from .templates import TEMPLATES, sample_spec


def make_one(seed, template=None, degrade=True, max_tries=6, max_drop_frac=0.15):
    """Render one diagram. Tries up to max_tries layouts; keeps the first that draws every connection,
    otherwise the one that drops the fewest (if at most max_drop_frac of them)."""
    best, last = None, None
    for attempt in range(max_tries):
        rng = np.random.default_rng([seed, attempt])
        spec = sample_spec(rng, template)
        style = sample_style(rng, degrade=degrade)
        n_conn = sum(len(n.sinks) for n in spec.nets)
        try:
            diag = build(spec, style, rng)
        except (LayoutError, StopIteration, ValueError) as e:  # rare degenerate specs
            last = e
            continue
        if n_conn == 0:
            continue
        frac = len(diag.dropped) / n_conn
        if frac > max_drop_frac:
            last = RuntimeError(f"router dropped {len(diag.dropped)}/{n_conn} connections")
            continue
        if best is None or frac < best[0]:
            best = (frac, attempt, rng, diag)
        if frac == 0:
            break
    if best is None:
        raise RuntimeError(f"seed {seed}: {last}")
    _, attempt, rng, diag = best
    img, gt, yolo = render(diag, rng, f"syn_{seed:06d}")
    if not gt["signal_edges"]:
        raise RuntimeError(f"seed {seed}: no edges drawn")
    gt["synth_meta"]["seed"] = int(seed)
    gt["synth_meta"]["attempt"] = attempt
    return img, gt, yolo


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--seed", type=int, default=0, help="first seed; image k uses seed+k")
    ap.add_argument("--template", choices=sorted(TEMPLATES) + ["random_graph"], default=None)
    ap.add_argument("--clean", action="store_true", help="no blur/JPEG/noise degradation")
    ap.add_argument("--previews", type=int, default=8, help="write GT overlays for the first N images")
    a = ap.parse_args(argv)
    out = Path(a.out)
    for sub in ("images", "gt", "labels", "previews"):
        (out / sub).mkdir(parents=True, exist_ok=True)
    stats, fails, t0 = Counter(), [], time.time()
    for k in range(a.n):
        seed = a.seed + k
        try:
            img, gt, yolo = make_one(seed, a.template, degrade=not a.clean)
        except RuntimeError as e:
            fails.append(str(e))
            continue
        errs = validate(gt)
        if errs:
            fails.append(f"seed {seed}: schema: {errs[:3]}")
            continue
        iid = gt["image_id"]
        img.save(out / "images" / f"{iid}.png")
        save_json(gt, out / "gt" / f"{iid}.json")
        (out / "labels" / f"{iid}.txt").write_text("\n".join(yolo) + "\n")
        if k < a.previews:
            from ..viz import draw_gt
            draw_gt(img, gt).save(out / "previews" / f"{iid}.png")
        stats["images"] += 1
        stats[f"tpl:{gt['synth_meta']['template']}"] += 1
        stats["blocks"] += len(gt["blocks"])
        stats["edges"] += len(gt["signal_edges"])
        stats["arrowheads"] += len(gt["arrowheads"])
        stats["junctions"] += len(gt["junction_dots"])
        stats["crossings"] += sum(len(n["crossings"]) for n in gt["nets"]) // 2
        stats["subsystems"] += len(gt["subsystems"])
        stats["rails"] += len(gt["power_rails"])
        stats["feedback_loops"] += len(gt["feedback_loops"])
        stats["implicit_edges"] += sum(e["direction_evidence"] == "implicit" for e in gt["signal_edges"])
    (out / "data.yaml").write_text(
        f"path: {out.resolve()}\ntrain: images\nval: images\nnames:\n" +
        "".join(f"  {i}: {c}\n" for i, c in enumerate(DET_CLASSES)))
    summary = {"n_requested": a.n, "seconds": round(time.time() - t0, 1), "stats": dict(stats), "failures": fails}
    save_json(summary, out / "manifest.json")
    print(json.dumps({k: v for k, v in summary.items() if k != "failures"}, indent=1))
    if fails:
        print(f"{len(fails)} failures, first: {fails[:3]}")


if __name__ == "__main__":
    main()
