"""Stage 1 baseline without training: classical shape detection.

Blocks   - interior (hole) contours of closed outlines: 4-vertex/rectangular -> block_rect,
           3-vertex -> block_triangle, round -> block_circle; HoughCircles catches mixer circles whose
           x-glyph splits the interior into four sectors.
Subsystems - large rectangles (solid, or dashed/dotted after directional closing) that contain blocks.
Blobs    - a morphological opening sized to the wire width removes wires and keeps filled shapes:
           compact round blobs on wires -> junction_dot, larger triangular blobs -> arrowhead.
Terminals - small round/square holes outside text -> port_terminal.
Text boxes from OCR are excluded everywhere (glyph holes and thick strokes look like shapes).
"""
from __future__ import annotations

import math

import cv2
import numpy as np

from ..common import iou
from .stage3_trace import binarize, stroke_width


def _in_any(pt, boxes, pad=0.0):
    return any(b[0] - pad <= pt[0] <= b[2] + pad and b[1] - pad <= pt[1] <= b[3] + pad for b in boxes)


def _frac_in_text(box, text):
    a = max(1e-6, (box[2] - box[0]) * (box[3] - box[1]))
    best = 0.0
    for t in text:
        ix = max(0.0, min(box[2], t[2]) - max(box[0], t[0]))
        iy = max(0.0, min(box[3], t[3]) - max(box[1], t[1]))
        best = max(best, ix * iy / a)
    return best


def _area(b):
    return max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])


def _contains(outer, inner, tol):
    return inner[0] >= outer[0] - tol and inner[1] >= outer[1] - tol and inner[2] <= outer[2] + tol and inner[3] <= outer[3] + tol


def _pt_box(p, b):
    dx = max(b[0] - p[0], 0.0, p[0] - b[2])
    dy = max(b[1] - p[1], 0.0, p[1] - b[3])
    return math.hypot(dx, dy)


def _arms(ink, c, R, n=96):
    """Number of separate ink runs on a circle of radius R around c (wires leaving a blob)."""
    H, W = ink.shape
    ang = np.linspace(0, 2 * np.pi, n, endpoint=False)
    xs = np.clip(np.round(c[0] + R * np.cos(ang)).astype(int), 0, W - 1)
    ys = np.clip(np.round(c[1] + R * np.sin(ang)).astype(int), 0, H - 1)
    on = ink[ys, xs]
    if on.all():
        return 0
    k = int(np.argmin(on))                       # start the scan on background
    on = np.roll(on, -k)
    return int(np.sum(on[1:] & ~on[:-1]) + (on[0] and not on[-1]))


def _runs(mask, horizontal, min_len):
    """Long straight strokes: (fixed coordinate, start, end) from a directional opening."""
    k = np.ones((1, min_len), np.uint8) if horizontal else np.ones((min_len, 1), np.uint8)
    op = cv2.morphologyEx(mask, cv2.MORPH_OPEN, k)
    n, lab, st, _ = cv2.connectedComponentsWithStats(op, 8)
    out = []
    for i in range(1, n):
        x, y, w, h, _ = st[i]
        if horizontal and h <= 6:
            out.append((y + h / 2.0, float(x), float(x + w - 1)))
        elif not horizontal and w <= 6:
            out.append((x + w / 2.0, float(y), float(y + h - 1)))
    return out


def _coverage(ink, horizontal, c, a, b):
    H, W = ink.shape
    c, a, b = int(round(c)), int(a), int(b)
    if horizontal:
        band = ink[max(c - 1, 0):c + 2, max(a, 0):min(b + 1, W)]
        return float(band.any(axis=0).mean()) if band.size else 0.0
    band = ink[max(a, 0):min(b + 1, H), max(c - 1, 0):c + 2]
    return float(band.any(axis=1).mean()) if band.size else 0.0


def _subsystems(u8, ws, blocks, W, H):
    ink = u8.astype(bool)
    k = int(max(9, 6 * ws + 7))
    closed_h = cv2.morphologyEx(u8, cv2.MORPH_CLOSE, np.ones((1, k), np.uint8))
    closed_v = cv2.morphologyEx(u8, cv2.MORPH_CLOSE, np.ones((k, 1), np.uint8))
    L = max(40, int(0.05 * max(W, H)))
    hs = [(y, a, b, _coverage(ink, True, y, a, b)) for y, a, b in _runs(closed_h, True, L)]
    vs = [(x, a, b, _coverage(ink, False, x, a, b)) for x, a, b in _runs(closed_v, False, L)]
    tol = 2 * ws + 4
    found = []
    for i, (yt, at, bt, ct) in enumerate(hs):
        for (yb, ab, bb, cb) in hs[i + 1:]:
            if yb - yt < 30 or abs(at - ab) > tol or abs(bt - bb) > tol:
                continue
            x1, x2 = (at + ab) / 2, (bt + bb) / 2
            left = [v for v in vs if abs(v[0] - x1) <= tol and v[1] <= yt + tol and v[2] >= yb - tol]
            right = [v for v in vs if abs(v[0] - x2) <= tol and v[1] <= yt + tol and v[2] >= yb - tol]
            if not left or not right:
                continue
            covs = [ct, cb, left[0][3], right[0][3]]
            box = [x1 - ws / 2 - 1, yt - ws / 2 - 1, x2 + ws / 2 + 1, yb + ws / 2 + 1]
            inside = [d for d in blocks if _contains(box, d["bbox"], 1)]
            touching = [d for d in blocks if not _contains(box, d["bbox"], 1) and iou(box, d["bbox"]) > 0]
            dashed = sum(c < 0.9 for c in covs)
            if inside and not touching and dashed >= 3:      # solid boxes are indistinguishable from wire loops
                if not any(iou(box, f["bbox"]) > 0.7 for f in found):
                    found.append({"cls": "subsystem", "bbox": [float(v) for v in box], "conf": round(1 - min(covs) / 2, 3)})
    return found


def detect(gray, tokens=(), min_block_area=300):
    ink = binarize(gray)
    ws = stroke_width(ink)
    H, W = gray.shape
    text = [t["bbox"] for t in tokens]
    u8 = ink.astype(np.uint8)
    dets = []

    # ---- block outlines from hole contours
    cnts, hier = cv2.findContours(u8, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    holes = []
    if hier is not None:
        for i, c in enumerate(cnts):
            if hier[0][i][3] == -1:
                continue
            area = cv2.contourArea(c)
            x, y, w, h = cv2.boundingRect(c)
            holes.append((c, area, (x, y, w, h)))
    grow = ws + 0.5
    for c, area, (x, y, w, h) in holes:
        if area < min_block_area or w < 10 or h < 10:
            continue
        box = [x - grow, y - grow, x + w - 1 + grow, y + h - 1 + grow]
        if _frac_in_text(box, text) > 0.5:
            continue
        peri = cv2.arcLength(c, True)
        approx = cv2.approxPolyDP(c, 0.03 * peri, True)
        rect_fill = area / max(w * h, 1)
        circ = 4 * math.pi * area / max(peri * peri, 1e-6)
        if (len(approx) == 4 or rect_fill > 0.9) and rect_fill > 0.82:
            dets.append({"cls": "block_rect", "bbox": box, "conf": round(float(rect_fill), 3)})
        elif len(approx) == 3 and 0.35 < rect_fill < 0.65:
            g2 = 1.8 * ws + 1
            dets.append({"cls": "block_triangle", "bbox": [x - g2, y - g2, x + w - 1 + g2, y + h - 1 + g2],
                         "conf": round(float(1 - abs(rect_fill - 0.5)), 3)})
        elif circ > 0.78 and 0.8 < w / max(h, 1) < 1.25:
            dets.append({"cls": "block_circle", "bbox": box, "conf": round(float(circ), 3)})

    # ---- circles split by an x glyph (mixers): Hough, verified by ink along the circumference
    blur = cv2.GaussianBlur(gray, (5, 5), 1.2)
    hc = cv2.HoughCircles(blur, cv2.HOUGH_GRADIENT, dp=1, minDist=20, param1=120, param2=22,
                          minRadius=10, maxRadius=int(min(H, W) * 0.15) or 10)
    if hc is not None:
        for cx, cy, r in hc[0]:
            box = [cx - r - ws / 2, cy - r - ws / 2, cx + r + ws / 2, cy + r + ws / 2]
            if any(iou(box, d["bbox"]) > 0.3 for d in dets) or _frac_in_text(box, text) > 0.3:
                continue
            ang = np.linspace(0, 2 * np.pi, 72, endpoint=False)
            px = np.clip(np.round(cx + r * np.cos(ang)).astype(int), 0, W - 1)
            py = np.clip(np.round(cy + r * np.sin(ang)).astype(int), 0, H - 1)
            k = max(1, int(round(ws)))
            hit = [ink[max(y - k, 0):y + k + 1, max(x - k, 0):x + k + 1].any() for x, y in zip(px, py)]
            if np.mean(hit) > 0.85:
                dets.append({"cls": "block_circle", "bbox": [float(v) for v in box], "conf": round(float(np.mean(hit)), 3)})

    # ---- a solid rectangle that encloses two or more blocks is a frame / group box, not a block
    blocks = [d for d in dets if d["cls"].startswith("block_")]
    for d in blocks:
        if d["cls"] == "block_rect" and sum(1 for o in blocks if o is not d and _contains(d["bbox"], o["bbox"], 1)) >= 2:
            d["cls"] = "subsystem"

    # ---- drop block detections nested inside another block (e.g. one sector of a mixer circle)
    blocks = [d for d in dets if d["cls"].startswith("block_")]
    keep = []
    for d in blocks:
        bb = d["bbox"]
        nested = any(o is not d and _area(o["bbox"]) > _area(bb) and _contains(o["bbox"], bb, ws + 2) for o in blocks)
        if not nested:
            keep.append(d)
    dets = [d for d in dets if not d["cls"].startswith("block_")] + keep
    blocks = keep

    # ---- subsystems: rectangles of long dashed/dotted (or solid) edges that enclose blocks
    dets += _subsystems(u8, ws, blocks, W, H)
    block_boxes = [d["bbox"] for d in blocks]

    # ---- filled blobs: arrowheads and junction dots
    r = int(math.ceil(ws / 2)) + 1
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    opened = cv2.morphologyEx(u8, cv2.MORPH_OPEN, ker)
    n, lab, stats, cents = cv2.connectedComponentsWithStats(opened, 8)
    for i in range(1, n):
        x, y, w, h, a = stats[i]
        c = cents[i]
        box = [float(x), float(y), float(x + w - 1), float(y + h - 1)]
        if _in_any(c, text, 1) or _frac_in_text(box, text) > 0.3:
            continue
        if any(b[0] + ws < c[0] < b[2] - ws and b[1] + ws < c[1] < b[3] - ws for b in block_boxes):
            continue                                       # inside a block (label strokes, glyphs)
        if _in_any(c, block_boxes, -0.5) and min(w, h) < 3 * ws:
            continue                                       # thick block outline
        fill = a / max(w * h, 1)                       # measured on the opened blob
        size = max(w, h)
        if size > 12 * ws + 30 or size < 2 * ws + 1:
            continue
        near_block = any(_pt_box(c, bb) <= size / 2 + ws + 4 for bb in block_boxes)
        arms = _arms(ink, c, size / 2 + ws + 3)
        if not near_block and arms >= 3 and fill > 0.5 and 0.6 < w / max(h, 1) < 1.6:
            dets.append({"cls": "junction_dot", "bbox": [box[0] - 0.5, box[1] - 0.5, box[2] + 0.5, box[3] + 0.5],
                         "conf": round(float(fill), 3)})
            continue
        if not (0.25 <= fill <= 0.9 and (near_block or arms <= 2)):
            continue
        # arrowhead: recover the full shape (the opening shaves the thin tip) from the original ink
        oy, ox = max(y - r - 1, 0), max(x - r - 1, 0)
        blob = (lab[oy:y + h + r + 2, ox:x + w + r + 2] == i).astype(np.uint8)
        grown = cv2.dilate(blob, ker) & u8[oy:y + h + r + 2, ox:x + w + r + 2]
        yy, xx = np.nonzero(grown)
        if xx.size:
            box = [float(ox + xx.min()), float(oy + yy.min()), float(ox + xx.max()), float(oy + yy.max())]
        bw, bh = box[2] - box[0] + 1, box[3] - box[1] + 1
        if 0.35 <= bw / max(bh, 1) <= 2.8:
            dets.append({"cls": "arrowhead", "bbox": [box[0] - 0.5, box[1] - 0.5, box[2] + 0.5, box[3] + 0.5],
                         "conf": round(float(1 - abs(fill - 0.55)), 3)})

    # ---- port terminals: small round/square holes outside text and blocks
    for c, area, (x, y, w, h) in holes:
        if not (4 <= area <= 400) or max(w, h) > 30:
            continue
        box = [x - ws - 0.5, y - ws - 0.5, x + w - 1 + ws + 0.5, y + h - 1 + ws + 0.5]
        cc = ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
        if _frac_in_text(box, text) > 0.2 or _in_any(cc, block_boxes, 1):
            continue
        if 0.7 < w / max(h, 1) < 1.4:
            dets.append({"cls": "port_terminal", "bbox": box, "conf": 0.8})
    return dets
