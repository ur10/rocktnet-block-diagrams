"""Pipeline inputs: detections (Stage 1 output format) and text tokens (OCR output format).

Oracle mode O2 builds both from ground truth: boxes and classes only (no arrow directions, roles,
targets or connectivity), and one token per text line with subscript markers removed, as OCR reads it.
"""
from __future__ import annotations

import numpy as np

from ..common import CLASS_TO_SHAPE, SHAPE_TO_CLASS


def detections_from_gt(gt):
    dets = []
    for b in gt["blocks"]:
        dets.append({"cls": SHAPE_TO_CLASS.get(b["shape"], "block_rect"), "bbox": b["bbox"], "conf": 1.0})
    for s in gt.get("subsystems", []):
        dets.append({"cls": "subsystem", "bbox": s["bbox"], "conf": 1.0})
    for a in gt.get("arrowheads", []):
        dets.append({"cls": "arrowhead", "bbox": a["bbox"], "conf": 1.0})
    for t in gt.get("port_terminals", []):
        dets.append({"cls": "port_terminal", "bbox": t["bbox"], "conf": 1.0})
    for j in gt.get("junction_dots", []):
        dets.append({"cls": "junction_dot", "bbox": j["bbox"], "conf": 1.0})
    return dets


def tokens_from_gt(gt):
    toks = []
    for t in gt.get("texts", []):
        lines = t.get("line_texts") or [t["text"]]
        boxes = t.get("lines") or [t["bbox"]]
        for txt, box in zip(lines, boxes):
            toks.append({"text": txt.replace("_", ""), "bbox": box, "conf": 1.0})
    return toks


def triangle_orientation(gray, bbox):
    """Apex direction of an amplifier triangle from ink along the four bbox sides.
    The base side is a full straight edge; the apex side has ink only near its middle."""
    h, w = gray.shape
    x1, y1, x2, y2 = [int(round(v)) for v in bbox]
    x1, y1, x2, y2 = max(x1, 0), max(y1, 0), min(x2, w - 1), min(y2, h - 1)
    if x2 - x1 < 6 or y2 - y1 < 6:
        return "r"
    ink = gray[y1:y2 + 1, x1:x2 + 1] < 128
    bw = max(2, int(0.12 * min(ink.shape)))
    cover = {"W": ink[:, :bw].any(axis=1).mean(), "E": ink[:, -bw:].any(axis=1).mean(),
             "N": ink[:bw, :].any(axis=0).mean(), "S": ink[-bw:, :].any(axis=0).mean()}
    base = max(cover, key=cover.get)
    return {"W": "r", "E": "l", "N": "d", "S": "u"}[base]


def blocks_from_detections(dets, gray):
    """Detections -> block records with shape and (for triangles) orientation."""
    blocks = []
    for d in sorted((d for d in dets if d["cls"] in CLASS_TO_SHAPE), key=lambda d: (d["bbox"][1], d["bbox"][0])):
        shape = CLASS_TO_SHAPE[d["cls"]]
        blocks.append({"id": f"B{len(blocks) + 1}", "label": None, "shape": shape,
                       "orientation": triangle_orientation(gray, d["bbox"]) if shape == "triangle" else None,
                       "bbox": [float(v) for v in d["bbox"]], "label_bbox": None, "parent": None,
                       "conf": float(d.get("conf", 1.0))})
    return blocks


def to_gray(img):
    """Grayscale for line/shape analysis. Light saturated pixels (coloured block fills: pink, green,
    yellow, light blue) become white so a filled box keeps a hollow interior; dark coloured strokes
    (red/blue wires and text) stay dark."""
    rgb = np.asarray(img.convert("RGB"), dtype=np.float32)
    gray = rgb @ np.array([0.299, 0.587, 0.114], np.float32)
    mx, mn = rgb.max(axis=2), rgb.min(axis=2)
    sat = (mx - mn) / np.maximum(mx, 1.0)
    gray[(sat > 0.2) & (gray > 140)] = 255.0
    return np.clip(gray, 0, 255).astype(np.uint8)
