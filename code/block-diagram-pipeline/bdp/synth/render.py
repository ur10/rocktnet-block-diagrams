"""Draw a routed Diagram in randomized JSSC-like style and emit exact ground truth + YOLO labels."""
from __future__ import annotations

import io
import math

import networkx as nx
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from ..common import DET_CLASSES, SCHEMA_VERSION, canonical_port_name, r1, rail_canonical
from .layout import edge_polyline
from .route import REV
from .text import TextEngine, available_fonts

SS = 2  # supersampling factor
GLYPH_LABEL = {"sigma": "Σ", "plus": "+", "x": "×"}
UNIT = {"E": (1, 0), "W": (-1, 0), "S": (0, 1), "N": (0, -1)}


def sample_style(rng, degrade=True):
    g = int(rng.choice([6, 7, 8, 8, 9, 10]))
    s = g / 8.0
    fs = g * float(rng.uniform(1.55, 2.1))
    lw = max(1.0, float(rng.uniform(1.0, 2.4)) * s)
    gray = int(rng.integers(0, 60))
    ink = (gray, gray, gray)
    fill_kind = rng.choice(["white", "white", "white", "gray", "pastel"])
    if fill_kind == "white":
        fill = (255, 255, 255)
    elif fill_kind == "gray":
        v = int(rng.integers(225, 246))
        fill = (v, v, v)
    else:
        fill = tuple(int(x) for x in rng.integers(205, 250, size=3))
    sub_kind = str(rng.choice(["dashed", "dashed", "dashed", "dotted", "solid"]))
    st = dict(
        g=g, font=str(rng.choice(available_fonts())), font_size=fs, lw=lw,
        block_lw=lw * float(rng.uniform(1.0, 1.6)), ink=ink,
        wire_ink=ink if rng.random() < 0.85 else (0, 0, int(rng.integers(90, 160))),
        fill=fill, rounded=int(rng.choice([0, 0, 0, 0, 1])) * int(rng.integers(3, 8)),
        pad_x=float(rng.uniform(0.5, 1.1)) * fs, pad_y=float(rng.uniform(0.35, 0.8)) * fs,
        min_w=int(rng.integers(6, 10)), min_h=int(rng.integers(4, 7)),
        tri_h=int(rng.choice([6, 8, 8, 10])), circle_d=int(rng.choice([4, 4, 6])),
        gap_x=int(rng.integers(7, 12)), gap_y=int(rng.integers(6, 10)),
        port_dist=int(rng.integers(6, 9)), terminal_r=max(2.5, 0.45 * g), rail_len=int(rng.integers(3, 5)),
        sub_pad=int(rng.integers(3, 5)), c_bend=4.0, c_cross=float(rng.choice([1.0, 3.0, 8.0])),
        sub_kind=sub_kind, sub_color=tuple([int(rng.integers(60, 150))] * 3),
        sub_fill=None if rng.random() < 0.75 else tuple(int(x) for x in rng.integers(238, 253, size=3)),
        dash=float(rng.uniform(4, 10)) * s, dash_gap=float(rng.uniform(3, 7)) * s,
        arrows=str(rng.choice(["all", "all", "all", "all", "none", "partial"])),
        arrow_style=str(rng.choice(["filled", "filled", "filled", "open", "barbed"])),
        arrow_len=float(rng.uniform(1.1, 1.7)) * g, arrow_hw=float(rng.uniform(0.38, 0.55)),
        dots=str(rng.choice(["always", "always", "always", "never"])), dot_r=max(2.0, lw * float(rng.uniform(1.6, 2.4))),
        terminal=str(rng.choice(["none", "none", "circle", "circle", "square"])),
        rail_bar=bool(rng.random() < 0.5), title_italic=bool(rng.random() < 0.6),
        margin=int(rng.integers(3, 8)),
        degrade=dict(blur=float(rng.uniform(0, 0.8)) if rng.random() < 0.5 else 0.0,
                     jpeg=int(rng.integers(35, 95)) if rng.random() < 0.5 else None,
                     noise=float(rng.uniform(0, 6)) if rng.random() < 0.3 else 0.0,
                     gray=bool(rng.random() < 0.4)) if degrade else dict(blur=0.0, jpeg=None, noise=0.0, gray=False),
    )
    return st


def _content_box(diag):
    st = diag.style
    boxes = [b.box for b in diag.blocks.values()] + [s.box for s in diag.subs]
    boxes += [b.caption_box for b in diag.blocks.values() if b.caption_box]
    boxes += [p.label_box for p in diag.ports.values() if p.label_box and p.term]
    boxes += [r.label_box for r in diag.rails]
    boxes += [n.label_box for n in diag.nets.values() if n.label_box]
    G = diag.router.G
    for routes in diag.router.routes.values():
        for poly in routes:
            for p in poly:
                x, y = G.xy(p)
                boxes.append([x, y, x, y])
    pad = st["margin"] * st["g"]
    return [min(b[0] for b in boxes) - pad, min(b[1] for b in boxes) - pad,
            max(b[2] for b in boxes) + pad, max(b[3] for b in boxes) + pad]


def _arrow_poly(tip, d, L, hw_frac, style):
    ux, uy = UNIT[d]
    bx, by = tip[0] - ux * L, tip[1] - uy * L
    nx_, ny_ = -uy, ux
    hw = L * hw_frac
    left, right = (bx + nx_ * hw, by + ny_ * hw), (bx - nx_ * hw, by - ny_ * hw)
    if style == "barbed":
        return [tip, left, (bx + ux * L * 0.3, by + uy * L * 0.3), right]
    return [tip, left, right]


def render(diag, rng, image_id):
    st = diag.style
    g = st["g"]
    te = TextEngine(st["font"])
    te_title = TextEngine(st["font"], italic=st["title_italic"])
    fs = st["font_size"]
    cb = _content_box(diag)
    ox, oy = cb[0], cb[1]
    W, H = int(math.ceil(cb[2] - cb[0])), int(math.ceil(cb[3] - cb[1]))
    T = lambda p: (p[0] - ox, p[1] - oy)
    TB = lambda b: [b[0] - ox, b[1] - oy, b[2] - ox, b[3] - oy]
    S = lambda p: (p[0] * SS, p[1] * SS)
    img = Image.new("RGB", (W * SS, H * SS), (255, 255, 255))
    d = ImageDraw.Draw(img)
    Gd = diag.router.G
    lw, blw = st["lw"], st["block_lw"]
    gt_texts, arrows, dots, terms = [], [], [], []

    # 1. subsystems
    for s in diag.subs:
        x1, y1, x2, y2 = TB(s.box)
        if st["sub_fill"]:
            d.rectangle([S((x1, y1)), S((x2, y2))], fill=st["sub_fill"])
        _draw_boundary(d, (x1, y1, x2, y2), st)

    # 2. wires
    arrow_at = {}
    for n in diag.nets.values():
        if not n.routed_sinks:
            continue
        for t in n.terms:
            if t.role == "sink" and t.node in n.routed_sinks:
                if st["arrows"] == "all":
                    want = True
                elif st["arrows"] == "none":
                    want = False
                else:
                    want = bool(rng.random() < 0.5)
                arrow_at[(n.id, t.node)] = want
        ni = diag.net_index[n.id]
        for poly in diag.router.routes.get(ni, []):
            pts = [S(T(Gd.xy(p))) for p in poly]
            d.line(pts, fill=st["wire_ink"], width=max(1, round(lw * SS)), joint="curve")
        for t in n.terms:
            if t.role == "sink" and t.node not in n.routed_sinks:
                continue
            start = Gd.xy(t.stub[1])
            end = t.anchor
            if t.role == "sink" and arrow_at.get((n.id, t.node)):
                u = UNIT[REV[t.side]]
                cut = st["arrow_len"] * 0.75
                end = (end[0] - u[0] * cut, end[1] - u[1] * cut)
            d.line([S(T(start)), S(T(end))], fill=st["wire_ink"], width=max(1, round(lw * SS)))
    for r in diag.rails:
        d.line([S(T(r.p0)), S(T(r.p1))], fill=st["wire_ink"], width=max(1, round(lw * SS)))
        if st["rail_bar"]:
            x, y = T(r.p1)
            d.line([S((x - 0.7 * g, y)), S((x + 0.7 * g, y))], fill=st["wire_ink"], width=max(1, round(lw * SS)))

    # 3. blocks
    for b in diag.blocks.values():
        x1, y1, x2, y2 = TB(b.box)
        P = lambda pts: [S(p) for p in pts]
        w_out = max(1, round(blw * SS))
        if b.shape == "rect":
            if st["rounded"]:
                d.rounded_rectangle([S((x1, y1)), S((x2, y2))], radius=st["rounded"] * SS, fill=st["fill"],
                                    outline=st["ink"], width=w_out)
            else:
                d.rectangle([S((x1, y1)), S((x2, y2))], fill=st["fill"], outline=st["ink"], width=w_out)
        elif b.shape == "triangle":
            cy = (y1 + y2) / 2
            tri = [(x1, y1), (x1, y2), (x2, cy)] if b.orient == "r" else [(x2, y1), (x2, y2), (x1, cy)]
            d.polygon(P(tri), fill=st["fill"])
            d.line(P(tri + [tri[0], tri[1]]), fill=st["ink"], width=w_out, joint="curve")
        else:
            d.ellipse([S((x1, y1)), S((x2, y2))], fill=st["fill"], outline=st["ink"], width=w_out)
            cx_, cy_ = (x1 + x2) / 2, (y1 + y2) / 2
            r = (x2 - x1) / 2
            if b.glyph == "x":
                k = r * 0.7071
                d.line(P([(cx_ - k, cy_ - k), (cx_ + k, cy_ + k)]), fill=st["ink"], width=w_out)
                d.line(P([(cx_ - k, cy_ + k), (cx_ + k, cy_ - k)]), fill=st["ink"], width=w_out)
            elif b.glyph == "plus" and not b.label:
                k = r * 0.6
                d.line(P([(cx_ - k, cy_), (cx_ + k, cy_)]), fill=st["ink"], width=w_out)
                d.line(P([(cx_, cy_ - k), (cx_, cy_ + k)]), fill=st["ink"], width=w_out)

    # 4. arrowheads
    k = 0
    for n in diag.nets.values():
        for t in n.terms:
            if t.role != "sink" or not arrow_at.get((n.id, t.node)):
                continue
            k += 1
            dirn = REV[t.side]
            tip = T(t.anchor)
            poly = _arrow_poly(tip, dirn, st["arrow_len"], st["arrow_hw"], st["arrow_style"])
            if st["arrow_style"] == "open":
                d.line([S(poly[1]), S(poly[0]), S(poly[2])], fill=st["wire_ink"], width=max(1, round(lw * SS)))
            else:
                d.polygon([S(p) for p in poly], fill=st["wire_ink"])
            xs, ys = [p[0] for p in poly], [p[1] for p in poly]
            pad = lw / 2 + 0.5
            arrows.append({"id": f"A{k}", "bbox": r1([min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad]),
                           "tip": r1(tip), "direction": dirn, "net": n.id, "node": _gt_node(diag, t.node)})

    # 5. junction dots
    if st["dots"] == "always":
        for n in diag.nets.values():
            for p in diag.router.junctions.get(diag.net_index[n.id], []):
                x, y = T(Gd.xy(p))
                rr = st["dot_r"]
                d.ellipse([S((x - rr, y - rr)), S((x + rr, y + rr))], fill=st["wire_ink"])
                dots.append({"id": f"J{len(dots) + 1}", "bbox": r1([x - rr, y - rr, x + rr, y + rr]),
                             "xy": r1((x, y)), "net": n.id})

    # 6. port terminals
    for p in diag.ports.values():
        t = p.term
        if t is None or (t.role == "sink" and t.node not in diag.nets[t.net].routed_sinks):
            continue
        style = st["terminal"]
        if t.role == "sink" and arrow_at.get((t.net, t.node)):
            style = "none"
        p.terminal_style = style
        x, y = T(p.point)
        rr = st["terminal_r"]
        if style == "circle":
            d.ellipse([S((x - rr, y - rr)), S((x + rr, y + rr))], fill=(255, 255, 255), outline=st["wire_ink"],
                      width=max(1, round(lw * SS)))
        elif style == "square":
            d.rectangle([S((x - rr, y - rr)), S((x + rr, y + rr))], fill=(255, 255, 255), outline=st["wire_ink"],
                        width=max(1, round(lw * SS)))
        if style != "none":
            terms.append({"id": f"P{len(terms) + 1}", "bbox": r1([x - rr - lw, y - rr - lw, x + rr + lw, y + rr + lw]),
                          "port": canonical_ids(diag)[p.id], "style": style})

    # 7. text
    def put(text, anchor, size, align, role, target, eng=None, fill=None):
        eng = eng or te
        box, lines = eng.draw(d, text, T(anchor), size, align, fill=fill or st["ink"], scale=SS)
        if box is None:
            return None
        gt_texts.append({"id": f"T{len(gt_texts) + 1}", "text": text.replace("\n", " "), "bbox": r1(box),
                         "lines": [r1(b) for b in lines], "line_texts": text.split("\n"),
                         "role": role, "target": target})
        return box

    label_box = {}
    for b in diag.blocks.values():
        x1, y1, x2, y2 = b.box
        if b.label:
            if b.shape == "triangle":
                cx_ = x1 + (x2 - x1) * (0.38 if b.orient == "r" else 0.62)
                anc = (cx_, (y1 + y2) / 2)
                size = fs * 0.9
            else:
                anc = ((x1 + x2) / 2, (y1 + y2) / 2)
                size = fs * (1.25 if b.shape == "circle" else 1.0)
            label_box[b.id] = put(b.label, anc, size, "mm", "block_name", b.id)
        elif b.shape == "circle" and b.glyph == "sigma":
            label_box[b.id] = put("Σ", ((x1 + x2) / 2, (y1 + y2) / 2), fs * 1.25, "mm", "block_name", b.id)
        if b.caption:
            anc, align = b.caption_anchor
            label_box[b.id] = put(b.caption, anc, fs * 0.9, align, "block_name", b.id)
    for s in diag.subs:
        put(s.label, s.title_anchor, fs * 0.85, "la", "subsystem_name", s.id, eng=te_title, fill=st["sub_color"])
    pid = canonical_ids(diag)
    for p in diag.ports.values():
        t = p.term
        if t is None or (t.role == "sink" and t.node not in diag.nets[t.net].routed_sinks) or \
                (t.role == "driver" and not diag.nets[t.net].routed_sinks):
            continue
        p.drawn_label_box = put(p.id, p.label_anchor, fs * 0.9, p.label_align, "port_name", pid[p.id])
    for n in diag.nets.values():
        if n.label and n.label_box:
            put(n.label, n.label_anchor, fs * 0.85, n.label_align, "net_label", n.id)
    for r in diag.rails:
        r.drawn_label_box = put(r.name, r.label_anchor, fs * 0.85, r.label_align, "rail_name", r.block)
    for txt, anc, bid, nid in diag.signs:
        put(txt, anc, fs, "mm", "sign", bid)

    # 8. downsample + degrade
    img = img.resize((W, H), Image.LANCZOS)
    img = _degrade(img, st["degrade"], rng)

    gt = _assemble_gt(diag, image_id, (W, H), T, TB, label_box, gt_texts, arrows, dots, terms, arrow_at)
    yolo = _yolo_lines(gt, W, H)
    return img, gt, yolo


def _draw_boundary(d, box, st):
    x1, y1, x2, y2 = box
    w = max(1, round(st["lw"] * 0.8 * SS))
    col = st["sub_color"]
    edges = [((x1, y1), (x2, y1)), ((x2, y1), (x2, y2)), ((x2, y2), (x1, y2)), ((x1, y2), (x1, y1))]
    if st["sub_kind"] == "solid":
        for p, q in edges:
            d.line([(p[0] * SS, p[1] * SS), (q[0] * SS, q[1] * SS)], fill=col, width=w)
        return
    dash = st["dash"] if st["sub_kind"] == "dashed" else st["lw"] * 1.2
    gap = st["dash_gap"] if st["sub_kind"] == "dashed" else st["lw"] * 2.2
    for p, q in edges:
        L = math.hypot(q[0] - p[0], q[1] - p[1])
        ux, uy = (q[0] - p[0]) / L, (q[1] - p[1]) / L
        t = 0.0
        while t < L:
            e = min(t + dash, L)
            d.line([((p[0] + ux * t) * SS, (p[1] + uy * t) * SS), ((p[0] + ux * e) * SS, (p[1] + uy * e) * SS)],
                   fill=col, width=w)
            t = e + gap


def _degrade(img, deg, rng):
    if deg.get("blur"):
        img = img.filter(ImageFilter.GaussianBlur(deg["blur"]))
    if deg.get("noise"):
        a = np.asarray(img).astype(np.float32)
        a += rng.normal(0, deg["noise"], a.shape)
        img = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    if deg.get("gray"):
        img = img.convert("L").convert("RGB")
    if deg.get("jpeg"):
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=deg["jpeg"])
        buf.seek(0)
        img = Image.open(buf).convert("RGB")
    return img


def canonical_ids(diag):
    """Port display label -> unique canonical id (handout style: IN_MINUS, OUT, ...)."""
    if getattr(diag, "_pid", None) is None:
        out, used = {}, set()
        block_ids = set(diag.blocks)
        for p in diag.ports.values():
            base = canonical_port_name(p.id)
            cid, k = base, 2
            while cid in used or cid in block_ids:
                cid, k = f"{base}_{k}", k + 1
            used.add(cid)
            out[p.id] = cid
        diag._pid = out
    return diag._pid


def _gt_node(diag, node):
    return canonical_ids(diag).get(node, node)


def _assemble_gt(diag, image_id, size, T, TB, label_box, texts, arrows, dots, terms, arrow_at):
    st = diag.style
    pid = canonical_ids(diag)
    half = st["block_lw"] / 2
    blocks = []
    for b in diag.blocks.values():
        lab = b.label or b.caption or ("Σ" if b.glyph == "sigma" else None)   # × / + glyphs are drawn, not text
        blocks.append({"id": b.id, "label": lab.replace("\n", " ") if lab else None, "shape": b.shape,
                       "component_class": None, "orientation": b.orient,
                       "bbox": r1([v + s for v, s in zip(TB(b.box), (-half, -half, half, half))]),
                       "label_bbox": r1(label_box[b.id]) if label_box.get(b.id) else None,
                       "parent": b.parent, "glyph": b.glyph})
    subs = [{"id": s.id, "label": s.label, "shape": "rect", "bbox": r1(TB(s.box)), "parent": None,
             "members": list(s.members)} for s in diag.subs]
    ports, edges, nets = [], [], []
    drawn_ports = set()
    for n in diag.nets.values():
        if not n.routed_sinks:
            continue
        drawn_ports |= {x for x in [n.driver] + n.routed_sinks if x in diag.ports}
    for p in diag.ports.values():
        if p.id not in drawn_ports or p.term is None:
            continue
        x, y = T(p.point)
        ports.append({"id": pid[p.id], "label_raw": p.id, "kind": p.kind,
                      "bbox": r1([x - 4, y - 4, x + 4, y + 4]), "terminal": getattr(p, "terminal_style", "none"),
                      "label_bbox": r1(p.drawn_label_box) if getattr(p, "drawn_label_box", None) else None,
                      "parent": None})
    Gd = diag.router.G
    k = 0
    for n in diag.nets.values():
        if not n.routed_sinks:
            continue
        ni = diag.net_index[n.id]
        endpoints = []
        for t in n.terms:
            if t.role == "sink" and t.node not in n.routed_sinks:
                continue
            endpoints.append({"node": _gt_node(diag, t.node), "xy": r1(T(t.anchor)), "side": t.side,
                              "arrowhead": bool(arrow_at.get((n.id, t.node))) if t.role == "sink" else False,
                              "role": t.role})
        segs = [[r1(T(Gd.xy(p))) for p in poly] for poly in diag.router.routes.get(ni, [])]
        segs += [[r1(T(Gd.xy(t.stub[1]))), r1(T(t.anchor))] for t in n.terms
                 if not (t.role == "sink" and t.node not in n.routed_sinks)]
        nets.append({"id": n.id, "label": n.label if n.label_box else None, "endpoints": endpoints,
                     "segments": segs,
                     "junctions": [r1(T(Gd.xy(p))) for p in diag.router.junctions.get(ni, [])],
                     "crossings": [r1(T(Gd.xy(p))) for p in diag.router.crossings.get(ni, [])]})
        for s in n.routed_sinks:
            k += 1
            poly = edge_polyline(diag, n, s)
            edges.append({"id": f"E{k}", "from": _gt_node(diag, n.driver), "to": _gt_node(diag, s), "net": n.id,
                          "label": n.label if n.label_box else None,
                          "direction_evidence": "explicit" if arrow_at.get((n.id, s)) else "implicit",
                          "polyline": [r1(T(p)) for p in poly] if poly else []})
    rails = []
    for r in diag.rails:
        rails.append({"name": rail_canonical(r.name), "label_raw": r.name, "attached_to": [r.block],
                      "bbox": r1(r.drawn_label_box) if getattr(r, "drawn_label_box", None) else None,
                      "stub": [r1(T(r.p0)), r1(T(r.p1))]})
    G = nx.DiGraph()
    G.add_edges_from((e["from"], e["to"]) for e in edges)
    loops = sorted(sorted(c) for c in nx.strongly_connected_components(G) if len(c) > 1)
    return {
        "schema_version": SCHEMA_VERSION, "image_id": image_id, "file": f"images/{image_id}.png",
        "image_size": [int(size[0]), int(size[1])], "kind": "ground_truth", "source": "synthetic",
        "blocks": blocks, "subsystems": subs, "ports": ports, "power_rails": rails, "signal_edges": edges,
        "nets": nets, "arrowheads": arrows, "junction_dots": dots, "port_terminals": terms, "texts": texts,
        "feedback_loops": loops, "flags": [],
        "synth_meta": {"template": diag.spec_name, "dropped_connections": [list(x) for x in diag.dropped],
                       "style": {k: v for k, v in st.items() if k in ("font", "g", "arrows", "arrow_style", "dots",
                                                                       "terminal", "sub_kind", "degrade")}},
    }


def _yolo_lines(gt, W, H):
    out = []

    def add(cls, b):
        x1, y1, x2, y2 = b
        if x2 - x1 < 6:
            c = (x1 + x2) / 2
            x1, x2 = c - 3, c + 3
        if y2 - y1 < 6:
            c = (y1 + y2) / 2
            y1, y2 = c - 3, c + 3
        x1, y1, x2, y2 = max(0, x1), max(0, y1), min(W, x2), min(H, y2)
        out.append(f"{DET_CLASSES.index(cls)} {(x1 + x2) / 2 / W:.6f} {(y1 + y2) / 2 / H:.6f} "
                   f"{(x2 - x1) / W:.6f} {(y2 - y1) / H:.6f}")

    for b in gt["blocks"]:
        add({"rect": "block_rect", "triangle": "block_triangle", "circle": "block_circle"}[b["shape"]], b["bbox"])
    for s in gt["subsystems"]:
        add("subsystem", s["bbox"])
    for a in gt["arrowheads"]:
        add("arrowhead", a["bbox"])
    for t in gt["port_terminals"]:
        add("port_terminal", t["bbox"])
    for j in gt["junction_dots"]:
        add("junction_dot", j["bbox"])
    return out
