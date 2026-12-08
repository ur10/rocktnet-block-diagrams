"""Run the block-diagram pipeline on a directory of images.

Modes (boxes / text):
    oracle         GT boxes  / GT text tokens      (O2: isolates Stages 2-5)
    o1             GT boxes  / OCR                 (adds OCR errors)
    gtblocks       GT block+subsystem boxes, detected arrowheads/dots/terminals / OCR (real-data oracle)
    contour_gtext  contour   / GT text tokens      (adds detection errors)
    contour        contour   / OCR                 (end to end, no training)
    yolo           YOLO      / OCR                 (end to end, needs --weights)
    hybrid         YOLO + contour blocks YOLO missed / OCR

    python run_block_pipeline.py --images DATA/images --gt DATA/gt --mode oracle --out runs/o2
    python run_block_pipeline.py --images DATA/images --mode contour --out runs/contour   # no GT needed
OCR tokens are cached in <out>/../ocr_cache/ and reused across modes.
"""
from __future__ import annotations

import argparse
import time
from pathlib import Path

from PIL import Image

from ..common import handout_projection, load_json, save_json
from ..schema import validate
from ..viz import draw_graph
from .inputs import blocks_from_detections, detections_from_gt, to_gray, tokens_from_gt
from .stage1_contour import detect as contour_detect
from .stage2_text import bind_text
from .stage3_trace import add_short_links, associate, trace
from .stage4_resolve import resolve
from .stage5_graph import assemble


def run_one(img, dets, tokens, image_id, use_layout=True, meta=None):
    gray = to_gray(img)
    blocks = blocks_from_detections(dets, gray)
    subsystems = [{"id": f"S{k}", "label": None, "shape": "rect", "bbox": [float(v) for v in d["bbox"]], "parent": None}
                  for k, d in enumerate(sorted((d for d in dets if d["cls"] == "subsystem"),
                                               key=lambda d: (d["bbox"][1], d["bbox"][0])), 1)]
    tokens = [dict(t) for t in tokens]
    tr = trace(gray, blocks, subsystems, dets, tokens)        # masks every token; binding comes after
    associate(tr, blocks, dets)
    add_short_links(tr, gray, blocks, dets)
    free = [e for n in tr["nets"] for e in n["ends"] if e.get("kind") in ("dangling", "terminal")]
    _, deferred = bind_text(tokens, blocks, subsystems, free_ends=free, ws=tr["stroke_width"])
    res = resolve(tr, blocks, subsystems, deferred, use_layout=use_layout)
    return assemble(image_id, img.size, blocks, subsystems, tr, res, meta)


def _ocr_cached(img, image_id, cache_dir, gpu=False):
    p = Path(cache_dir) / f"{image_id}.json"
    if p.exists():
        return load_json(p)
    from .stage2_ocr import ocr_tokens
    toks = ocr_tokens(img, gpu=gpu)
    save_json(toks, p)
    return toks


def inputs_for(mode, img, image_id, gt=None, cache_dir=None, yolo=None, gpu=False, tokens_dir=None):
    if mode in ("oracle", "contour_gtext"):
        tokens = tokens_from_gt(gt)
    elif tokens_dir and (Path(tokens_dir) / f"{image_id}.json").exists():
        tokens = load_json(Path(tokens_dir) / f"{image_id}.json")     # precomputed: PDF vector text or OCR
    else:
        tokens = _ocr_cached(img, image_id, cache_dir, gpu)
    if mode in ("oracle", "o1"):
        dets = detections_from_gt(gt)
    elif mode == "gtblocks":
        # GT block/subsystem boxes + detected small primitives (real-data GT does not list every arrowhead/dot)
        small = ("arrowhead", "junction_dot", "port_terminal")
        dets = [d for d in detections_from_gt(gt) if d["cls"] not in small] + \
               [d for d in contour_detect(to_gray(img), tokens) if d["cls"] in small]
    elif mode in ("contour", "contour_gtext"):
        dets = contour_detect(to_gray(img), tokens)
    elif mode == "hybrid":
        # YOLO detections + contour blocks/subsystems that YOLO missed (no overlap with a YOLO box)
        from ..common import iou
        dets = yolo.detect(img)
        for d in contour_detect(to_gray(img), tokens):
            if d["cls"].startswith("block_") or d["cls"] == "subsystem":
                if all(iou(d["bbox"], y["bbox"]) < 0.3 for y in dets if y["cls"].startswith("block_") or y["cls"] == "subsystem"):
                    dets.append(dict(d, conf=0.5 * d.get("conf", 1.0)))
    else:
        dets = yolo.detect(img)
    return dets, tokens


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--images", required=True)
    ap.add_argument("--gt", help="ground-truth dir (needed for oracle / o1 / contour_gtext)")
    ap.add_argument("--mode", choices=["oracle", "o1", "gtblocks", "contour_gtext", "contour", "yolo", "hybrid"], default="oracle")
    ap.add_argument("--weights", help="YOLO weights (mode yolo)")
    ap.add_argument("--device", default=None, help="YOLO device: 0, cpu, ...")
    ap.add_argument("--out", required=True)
    ap.add_argument("--ocr-cache", help="default: <out>/../ocr_cache")
    ap.add_argument("--tokens-dir", help="precomputed text tokens per image (e.g. PDF vector text); OCR otherwise")
    ap.add_argument("--gpu", action="store_true")
    ap.add_argument("--no-layout", action="store_true", help="disable the layout-convention fallback")
    ap.add_argument("--overlays", type=int, default=20, help="write overlays for the first N images")
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args(argv)
    out = Path(a.out)
    for sub in ("pred", "pred_handout", "overlays", "detections"):
        (out / sub).mkdir(parents=True, exist_ok=True)
    cache = Path(a.ocr_cache) if a.ocr_cache else out.parent / "ocr_cache"
    cache.mkdir(parents=True, exist_ok=True)
    if a.mode in ("oracle", "o1", "gtblocks", "contour_gtext") and not a.gt:
        ap.error(f"--mode {a.mode} needs --gt")
    yolo = None
    if a.mode in ("yolo", "hybrid"):
        from .stage1_yolo import YoloDetector
        yolo = YoloDetector(a.weights, device=a.device)
    if a.gt:
        items = [(load_json(p)["image_id"], load_json(p)) for p in sorted(Path(a.gt).glob("*.json"))]
    else:
        items = [(p.stem, None) for p in sorted(Path(a.images).glob("*.png")) + sorted(Path(a.images).glob("*.jpg"))]
    if a.limit:
        items = items[:a.limit]
    t0, n_err = time.time(), 0
    for k, (iid, gt) in enumerate(items):
        src = next((Path(a.images) / f"{iid}{ext}" for ext in (".png", ".jpg", ".jpeg") if (Path(a.images) / f"{iid}{ext}").exists()), None)
        img = Image.open(src).convert("RGB")
        dets, tokens = inputs_for(a.mode, img, iid, gt, cache, yolo, a.gpu, a.tokens_dir)
        save_json({"detections": dets, "tokens": tokens}, out / "detections" / f"{iid}.json")
        doc = run_one(img, dets, tokens, iid, use_layout=not a.no_layout, meta={"mode": a.mode})
        errs = validate(doc)
        if errs:
            n_err += 1
            doc["meta"]["schema_errors"] = errs[:5]
        save_json(doc, out / "pred" / f"{iid}.json")
        save_json(handout_projection(doc), out / "pred_handout" / f"{iid}.json")
        if k < a.overlays:
            draw_graph(img, doc, title=f"{iid} pred ({a.mode})  green=arrowhead blue=symbol brown=port_label "
                                       f"orange=single_driver pink=layout red=unresolved").save(out / "overlays" / f"{iid}.png")
    print(f"{len(items)} images in {time.time() - t0:.1f}s; schema errors in {n_err}")


if __name__ == "__main__":
    main()
