#!/usr/bin/env python3
"""One-page-per-diagram review sheet of the ground truth, for the second-member check.

    python annotation/review_pdf.py --data data/block_diagrams/test_common --out review.pdf
Each page: the image with GT blocks/ports, every edge as a numbered arrow (green = explicit, orange = implied),
and the edge list with labels, so a checker can confirm or correct annotation/test_common_spec.py.
"""
import argparse
import json
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

F = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"


def center(b):
    return ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)


def page(img, gt, src):
    W = 1400
    s = min(W / img.width, 900 / img.height, 2.0)
    im = img.convert("RGB").resize((int(img.width * s), int(img.height * s)))
    d = ImageDraw.Draw(im, "RGBA")
    f = ImageFont.truetype(F, 13)
    pos = {}
    for b in gt["blocks"]:
        bb = [v * s for v in b["bbox"]]
        d.rectangle(bb, outline=(0, 90, 255, 255), width=2)
        d.text((bb[0] + 2, bb[1] + 1), b["id"], fill=(0, 60, 200, 255), font=f)
        pos[b["id"]] = center(bb)
    for p in gt["ports"]:
        bb = [v * s for v in p["bbox"]]
        d.rectangle(bb, outline=(220, 0, 0, 255), width=2)
        d.text((bb[2] + 2, bb[1]), p["id"], fill=(200, 0, 0, 255), font=f)
        pos[p["id"]] = center(bb)
    for sub in gt.get("subsystems", []):
        d.rectangle([v * s for v in sub["bbox"]], outline=(120, 120, 120, 255), width=2)
    seen = {}
    for e in gt["signal_edges"]:
        a, b = pos.get(e["from"]), pos.get(e["to"])
        if not a or not b:
            continue
        k = seen.get((e["from"], e["to"]), 0)
        seen[(e["from"], e["to"])] = k + 1
        off = 6 * k
        a, b = (a[0] + off, a[1] + off), (b[0] + off, b[1] + off)
        col = (0, 160, 0, 200) if e["direction_evidence"] == "explicit" else (240, 130, 0, 200)
        d.line([a, b], fill=col, width=2)
        L = math.dist(a, b) or 1
        ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        tip = (b[0] - ux * 8, b[1] - uy * 8)
        d.polygon([tip, (tip[0] - ux * 10 - uy * 5, tip[1] - uy * 10 + ux * 5),
                   (tip[0] - ux * 10 + uy * 5, tip[1] - uy * 10 - ux * 5)], fill=col)
        mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        d.text(mid, e["id"], fill=(0, 0, 0, 255), font=f)
    canvas = Image.new("RGB", (W, im.height + 420), "white")
    canvas.paste(im, (0, 60))
    cd = ImageDraw.Draw(canvas)
    big = ImageFont.truetype(F, 18)
    origin = src.get("arxiv_id") or src.get("title") or src.get("description", "")
    cd.text((10, 8), f"{gt['image_id']}  —  {origin}", fill="black", font=big)
    cd.text((10, 34), "Check: every block box, port, edge (direction, explicit/implied), rails. Green = explicit, "
                      "orange = implied.  Checker: ________   OK / corrections: ________", fill=(80, 80, 80), font=f)
    labels = {b["id"]: b.get("label") for b in gt["blocks"]}
    lines = [f"{e['id']}: {e['from']} ({labels.get(e['from'], '')}) -> {e['to']} ({labels.get(e['to'], '')})"
             f"  [{e['direction_evidence']}]" for e in gt["signal_edges"]]
    lines.append("rails: " + ", ".join(f"{r['name']}->{r['attached_to']}" for r in gt["power_rails"]))
    lines.append("notes: " + gt.get("annotation", {}).get("notes", "")[:220])
    y, x = im.height + 70, 10
    for ln in lines:
        cd.text((x, y), ln[:95], fill="black", font=f)
        y += 16
        if y > canvas.height - 20:
            y, x = im.height + 70, x + 700
    return canvas


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    D = Path(a.data)
    src = {s["image_id"]: s for s in json.loads((D / "sources.json").read_text())}
    pages = []
    for g in sorted((D / "gt").glob("*.json")):
        gt = json.loads(g.read_text())
        pages.append(page(Image.open(D / "images" / f"{gt['image_id']}.png"), gt, src.get(gt["image_id"], {})))
    pages[0].save(a.out, save_all=True, append_images=pages[1:], resolution=110)
    print(f"{len(pages)} pages -> {a.out}")


if __name__ == "__main__":
    main()
