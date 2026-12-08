#!/usr/bin/env python3
"""Crop candidate block-diagram figures out of paper PDFs, with their vector text as tokens.

For every caption ("Fig. N ..." / "Figure N ...") whose text matches --pattern, the figure is the
cluster of vector drawings and embedded images just above the caption, within the caption's column(s).
The crop is rendered at --zoom (3 = 216 dpi) and the PDF words inside it are saved as text tokens
(same format as OCR tokens: text, bbox in crop pixels), so a vector figure needs no OCR.

    python tools/harvest_pdf_figures.py --pdfs papers/ --out data/block_diagrams/harvest
Outputs: <out>/images/<paper>_p<page>_f<k>.png, <out>/tokens/<same>.json, <out>/manifest.json
"""
import argparse
import json
import re
from pathlib import Path

import pymupdf as fitz

CAPTION = re.compile(r"^\s*(fig(ure)?\.?\s*\d+)", re.I)


def _union(a, b):
    return fitz.Rect(min(a.x0, b.x0), min(a.y0, b.y0), max(a.x1, b.x1), max(a.y1, b.y1))


def _cluster(rects, gap):
    rects = [fitz.Rect(r) for r in rects if r.width > 0 or r.height > 0]
    merged = True
    while merged:
        merged = False
        out = []
        for r in rects:
            for k, o in enumerate(out):
                if fitz.Rect(o.x0 - gap, o.y0 - gap, o.x1 + gap, o.y1 + gap).intersects(r):
                    out[k] = _union(o, r)
                    merged = True
                    break
            else:
                out.append(r)
        rects = out
    return rects


def line_tokens(words, rect, zoom):
    """PDF words -> one token per text line (words grouped by PyMuPDF block/line, split at wide gaps)."""
    groups = {}
    for x0, y0, x1, y1, w, bno, lno, _ in words:
        groups.setdefault((bno, lno), []).append((x0, y0, x1, y1, w))
    toks = []
    for ws in groups.values():
        ws.sort()
        run = [ws[0]]
        for wd in ws[1:]:
            h = max(run[-1][3] - run[-1][1], 1)
            if wd[0] - run[-1][2] > 1.5 * h:                 # a wide gap: separate labels on one line
                toks.append(run)
                run = [wd]
            else:
                run.append(wd)
        toks.append(run)
    out = []
    for run in toks:
        x0, y0 = min(r[0] for r in run), min(r[1] for r in run)
        x1, y1 = max(r[2] for r in run), max(r[3] for r in run)
        out.append({"text": " ".join(r[4] for r in run),
                    "bbox": [(x0 - rect.x0) * zoom, (y0 - rect.y0) * zoom, (x1 - rect.x0) * zoom, (y1 - rect.y0) * zoom],
                    "conf": 1.0})
    return out


def figures_on_page(page, pattern):
    blocks = page.get_text("blocks")
    caps = []
    for b in blocks:
        x0, y0, x1, y1, text = b[:5]
        if CAPTION.match(text) and pattern.search(text):
            caps.append((fitz.Rect(x0, y0, x1, y1), " ".join(text.split())))
    if not caps:
        return []
    items = [d["rect"] for d in page.get_drawings() if d["rect"].width < page.rect.width * 0.98]
    items += [fitz.Rect(i["bbox"]) for i in page.get_image_info()]
    clusters = _cluster(items, 6)
    out = []
    for cap, text in caps:
        cands = []
        for c in clusters:
            xov = max(0, min(c.x1, cap.x1) - max(c.x0, cap.x0)) / max(min(c.width, cap.width), 1)
            gap = cap.y0 - c.y1
            if xov > 0.3 and -4 <= gap <= 60 and c.width > 60 and c.height > 40:
                cands.append((gap, c))
        if not cands:
            continue
        fig = min(cands, key=lambda t: t[0])[1]
        # pull in text that sits inside or on the edge of the drawing (labels outside the strokes)
        for b in blocks:
            r = fitz.Rect(b[:4])
            if r.intersects(fitz.Rect(fig.x0 - 8, fig.y0 - 8, fig.x1 + 8, fig.y1 + 2)) and not CAPTION.match(b[4]) \
                    and r.height < 40 and r.y1 <= cap.y0 + 1:
                fig = _union(fig, r)
        out.append((fig, text))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pdfs", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--zoom", type=float, default=3.0)
    ap.add_argument("--pattern", default=r"block diagram|architecture|system|loop|structure|top[- ]level|overview|proposed")
    a = ap.parse_args()
    pat = re.compile(a.pattern, re.I)
    out = Path(a.out)
    (out / "images").mkdir(parents=True, exist_ok=True)
    (out / "tokens").mkdir(parents=True, exist_ok=True)
    manifest = []
    for pdf in sorted(Path(a.pdfs).glob("*.pdf")):
        try:
            doc = fitz.open(pdf)
        except Exception as e:  # noqa: BLE001
            print(f"skip {pdf.name}: {e}")
            continue
        for pno, page in enumerate(doc):
            for k, (rect, caption) in enumerate(figures_on_page(page, pat), 1):
                rect = fitz.Rect(rect.x0 - 4, rect.y0 - 4, rect.x1 + 4, rect.y1 + 4) & page.rect
                iid = f"{pdf.stem.replace('.', '_')}_p{pno + 1}_f{k}"
                pix = page.get_pixmap(matrix=fitz.Matrix(a.zoom, a.zoom), clip=rect, alpha=False)
                pix.save(out / "images" / f"{iid}.png")
                toks = line_tokens(page.get_text("words", clip=rect), rect, a.zoom)
                (out / "tokens" / f"{iid}.json").write_text(json.dumps(toks))
                manifest.append({"image_id": iid, "pdf": pdf.name, "page": pno + 1, "caption": caption[:300],
                                 "clip_pt": [round(v, 2) for v in rect], "zoom": a.zoom,
                                 "size": [pix.width, pix.height], "n_words": len(toks)})
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1))
    print(f"{len(manifest)} figures from {len(list(Path(a.pdfs).glob('*.pdf')))} PDFs -> {out}")


if __name__ == "__main__":
    main()
