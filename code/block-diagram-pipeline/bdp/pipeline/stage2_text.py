"""Stage 2: bind text tokens to block names, captions and subsystem titles; defer the rest.

Deferred tokens (port names, wire labels, rail names, +/- signs) are bound in Stage 4, once the
wires are known. Every decision keeps the token box, so a binding error can be told apart from an
OCR error.
"""
from __future__ import annotations

from ..common import center, frac_inside, normalize_text, point_box_dist

SIGNS = {"+", "-", "−", "±"}


def _h(b):
    return b[3] - b[1]


def _join(tokens):
    """Reading order: cluster tokens into lines (vertical centre within half a line height), top to bottom,
    then left to right within a line."""
    lines = []
    for t in sorted(tokens, key=lambda t: center(t["bbox"])[1]):
        cy, h = center(t["bbox"])[1], max(_h(t["bbox"]), 1)
        if lines and abs(cy - lines[-1]["cy"]) < 0.5 * max(h, lines[-1]["h"]):
            lines[-1]["toks"].append(t)
        else:
            lines.append({"cy": cy, "h": h, "toks": [t]})
    return " ".join(normalize_text(t["text"]) for ln in lines
                    for t in sorted(ln["toks"], key=lambda t: t["bbox"][0])).strip()


def _pointed_at(t, free_ends, ws):
    """True if a free wire end points at token t from close by (it is that end's port/rail name)."""
    th = max(_h(t["bbox"]), 4)
    c = center(t["bbox"])
    for e in free_ends:
        q = e.get("tip", e["xy"])
        along = (c[0] - q[0]) * e["dir"][0] + (c[1] - q[1]) * e["dir"][1]
        d = point_box_dist(q, t["bbox"])
        if d <= 0.6 * th + ws + 4 or (d <= 1.2 * th + ws + 8 and along > -0.5 * th):
            return True
    return False


def bind_text(tokens, blocks, subsystems, free_ends=(), ws=1.0):
    """Fills block['label'], block['label_bbox'], subsystem['label']. Returns (bound, deferred) token lists.
    free_ends: wire ends that touch no block (from Stage 3); tokens they point at are not captions."""
    bound, deferred = [], []
    inside = {b["id"]: [] for b in blocks}
    rest = []
    for t in tokens:
        if normalize_text(t["text"]) in SIGNS:
            t["role"] = "sign"
            deferred.append(t)
            continue
        hits = [b for b in blocks if frac_inside(t["bbox"], b["bbox"]) >= 0.6]
        if hits:
            b = min(hits, key=lambda b: (b["bbox"][2] - b["bbox"][0]) * (b["bbox"][3] - b["bbox"][1]))
            inside[b["id"]].append(t)
            t["role"], t["target"] = "block_name", b["id"]
            bound.append(t)
        else:
            rest.append(t)

    # captions: just above/below a block that has no text inside (triangles and circles usually)
    caps = {b["id"]: [] for b in blocks}
    rest2 = []
    for t in rest:
        tb = t["bbox"]
        if free_ends and _pointed_at(t, free_ends, ws):
            rest2.append(t)
            continue
        best, best_gap = None, None
        for b in blocks:
            bb = b["bbox"]
            ov = max(0.0, min(tb[2], bb[2]) - max(tb[0], bb[0])) / max(tb[2] - tb[0], 1e-6)
            if ov < 0.5:
                continue
            gap = tb[1] - bb[3] if tb[1] >= bb[3] - 1 else (bb[1] - tb[3] if tb[3] <= bb[1] + 1 else None)
            if gap is None or gap > 0.9 * _h(tb) + 3:
                continue
            if inside[b["id"]] and b["shape"] == "rect":
                continue
            if best_gap is None or gap < best_gap:
                best, best_gap = b, gap
        if best is not None:
            caps[best["id"]].append(t)
            t["role"], t["target"] = "block_name", best["id"]
            bound.append(t)
        else:
            rest2.append(t)
    # extend captions with a second line directly adjacent to a bound caption line
    for t in list(rest2):
        for bid, cl in caps.items():
            hh = lambda c: 0.8 * max(_h(t["bbox"]), _h(c["bbox"]))
            if any((abs(t["bbox"][1] - c["bbox"][3]) < hh(c) or abs(c["bbox"][1] - t["bbox"][3]) < hh(c))
                   and min(t["bbox"][2], c["bbox"][2]) - max(t["bbox"][0], c["bbox"][0]) > 0.3 * (t["bbox"][2] - t["bbox"][0])
                   for c in cl):
                cl.append(t)
                t["role"], t["target"] = "block_name", bid
                bound.append(t)
                rest2.remove(t)
                break

    for b in blocks:
        toks = inside[b["id"]] or caps[b["id"]]
        if toks:
            b["label"] = _join(toks)
            xs = [t["bbox"] for t in toks]
            b["label_bbox"] = [min(x[0] for x in xs), min(x[1] for x in xs), max(x[2] for x in xs), max(x[3] for x in xs)]

    # subsystem titles: top band of the boundary, outside every block
    for s in subsystems:
        sb = s["bbox"]
        cands = [t for t in rest2 if frac_inside(t["bbox"], sb) > 0.8 and t["bbox"][1] - sb[1] <= 1.6 * _h(t["bbox"]) + 4
                 and t["bbox"][0] - sb[0] <= 0.5 * (sb[2] - sb[0])]
        if not cands:
            cands = [t for t in rest2 if 0 <= sb[1] - t["bbox"][3] <= 0.8 * _h(t["bbox"]) + 4
                     and abs(t["bbox"][0] - sb[0]) <= 2 * _h(t["bbox"])]
        if cands:
            t = min(cands, key=lambda t: (t["bbox"][1], t["bbox"][0]))
            s["label"] = normalize_text(t["text"])
            t["role"], t["target"] = "subsystem_name", s["id"]
            bound.append(t)
            rest2.remove(t)
    deferred += rest2
    return bound, deferred


def _grow(b, m):
    return [b[0] - m, b[1] - m, b[2] + m, b[3] + m]
