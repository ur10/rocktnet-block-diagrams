#!/usr/bin/env python3
"""Annotation aid: numbered contour detections (D#) and text tokens (T#) over a coordinate grid.

    python annotation/draft_view.py --data data/block_diagrams/test_common --out <dir>
Writes <out>/<id>_view.png and <out>/<id>_draft.json (the numbered detections/tokens), so an
annotation spec can refer to detections by number (see build_gt.py) instead of typing coordinates.
"""
import argparse
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bdp.pipeline.inputs import to_gray  # noqa: E402
from bdp.pipeline.stage1_contour import detect  # noqa: E402

COL = {"block_rect": (0, 90, 255), "block_triangle": (160, 0, 200), "block_circle": (0, 150, 150),
       "subsystem": (110, 110, 110), "arrowhead": (0, 170, 0), "port_terminal": (255, 120, 0), "junction_dot": (220, 0, 0)}


def view(img, dets, toks, step=50):
    im = img.convert("RGB").copy()
    W, H = im.size
    scale = 2 if max(W, H) < 900 else 1
    im = im.resize((W * scale, H * scale), Image.LANCZOS)
    d = ImageDraw.Draw(im, "RGBA")
    f = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 11)
    for x in range(0, W, step):
        d.line([(x * scale, 0), (x * scale, H * scale)], fill=(255, 0, 0, 40))
        d.text((x * scale + 1, 1), str(x), fill=(255, 0, 0, 160), font=f)
    for y in range(0, H, step):
        d.line([(0, y * scale), (W * scale, y * scale)], fill=(255, 0, 0, 40))
        d.text((1, y * scale + 1), str(y), fill=(255, 0, 0, 160), font=f)
    for k, t in enumerate(toks):
        b = [v * scale for v in t["bbox"]]
        d.rectangle(b, outline=(255, 160, 0, 180))
        d.text((b[0], b[3]), f"T{k}", fill=(200, 100, 0, 255), font=f)
    for k, x in enumerate(dets):
        b = [v * scale for v in x["bbox"]]
        c = COL[x["cls"]]
        d.rectangle(b, outline=c + (255,), width=2)
        d.text((b[0] + 2, b[1] + 1), f"D{k}", fill=c + (255,), font=f)
    return im


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--only", nargs="*")
    a = ap.parse_args()
    D, O = Path(a.data), Path(a.out)
    O.mkdir(parents=True, exist_ok=True)
    for p in sorted((D / "images").glob("*.png")):
        if a.only and p.stem not in a.only:
            continue
        img = Image.open(p).convert("RGB")
        toks = json.loads((D / "tokens" / f"{p.stem}.json").read_text())
        dets = detect(to_gray(img), toks)
        (O / f"{p.stem}_draft.json").write_text(json.dumps({"detections": dets, "tokens": toks}, indent=0))
        view(img, dets, toks).save(O / f"{p.stem}_view.png")
        lines = [f"{p.stem} {img.size}"]
        lines += [f"  D{k:<2} {x['cls']:15s} {[round(v) for v in x['bbox']]}" for k, x in enumerate(dets)]
        lines += [f"  T{k:<2} {t['text']!r:32s} {[round(v) for v in t['bbox']]}" for k, t in enumerate(toks)]
        (O / f"{p.stem}_list.txt").write_text("\n".join(lines) + "\n")
    print("done")


if __name__ == "__main__":
    main()
