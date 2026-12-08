"""Turn an abstract Spec into routed geometry: placement, pins, ports, rails, subsystems, wires, labels.

All coordinates are pixels of the final image; wires and block outlines lie on a grid of pitch g.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import networkx as nx

from .route import DIRS, FIXED, HORIZ, REV, VERT, Grid, Router, compress
from .text import TextEngine

NORMAL = {"W": (-1, 0), "E": (1, 0), "N": (0, -1), "S": (0, 1)}
AX = {"W": HORIZ, "E": HORIZ, "N": VERT, "S": VERT}


@dataclass
class Terminal:
    node: str                 # block id or port id
    net: str
    role: str                 # driver | sink
    side: str                 # side of the node the wire leaves from (W/E/N/S)
    anchor: tuple = (0, 0)    # exact wire end (px) on the symbol outline / port point
    stub: list = field(default_factory=list)   # two grid points leaving the terminal
    extra: list = field(default_factory=list)  # extra grid points to own (port point)
    sort_key: float = 0.0

    @property
    def out_dir(self):
        return self.side


@dataclass
class LBlock:
    id: str
    label: str | None
    shape: str
    orient: str | None
    glyph: str | None
    caption: str | None
    row: int
    rank: int
    reverse: bool
    box: list = field(default_factory=list)        # px, grid aligned
    terms: list = field(default_factory=list)
    caption_box: list | None = None
    parent: str | None = None


@dataclass
class LPort:
    id: str
    kind: str
    point: tuple = (0, 0)
    label_anchor: tuple = (0, 0)
    label_align: str = "rm"
    label_box: list | None = None
    term: Terminal | None = None


@dataclass
class LRail:
    block: str
    name: str
    where: str
    p0: tuple = (0, 0)
    p1: tuple = (0, 0)
    label_anchor: tuple = (0, 0)
    label_align: str = "md"
    label_box: list | None = None


@dataclass
class LSub:
    id: str
    label: str
    members: list
    box: list = field(default_factory=list)
    title_anchor: tuple = (0, 0)
    title_box: list | None = None


@dataclass
class LNet:
    id: str
    driver: str
    sinks: list
    label: str | None
    feedback: set
    signs: dict
    terms: list = field(default_factory=list)
    routed_sinks: list = field(default_factory=list)
    label_anchor: tuple | None = None
    label_align: str = "md"
    label_box: list | None = None


@dataclass
class Diagram:
    spec_name: str
    style: dict
    width: int
    height: int
    blocks: dict
    ports: dict
    nets: dict
    rails: list
    subs: list
    router: Router
    signs: list               # (text, anchor, block id, net id)
    dropped: list             # (net, sink) connections the router could not draw

    def node_box(self, nid):
        return self.blocks[nid].box if nid in self.blocks else None


class LayoutError(RuntimeError):
    pass


# ----------------------------------------------------------------------------- helpers
def _rows_cols(spec, blocks):
    fwd = [(n.driver, s) for n in spec.nets for s in n.sinks
           if s not in n.feedback and n.driver in blocks and s in blocks]
    aligned = {b.id for b in spec.blocks if b.align and b.align in blocks}
    rank = {b: 0 for b in blocks}
    for _ in range(len(blocks) + 1):
        changed = False
        for u, v in fwd:
            if u in aligned or v in aligned:
                continue
            if rank[v] < rank[u] + 1:
                rank[v] = rank[u] + 1
                changed = True
        if not changed:
            break
    for _ in range(4):
        for b in spec.blocks:
            if b.id in aligned:
                rank[b.id] = rank[b.align]
    for b in spec.blocks:   # reversed blocks without an anchor: between driver and sink
        if b.reverse and b.id not in aligned:
            ins = [rank[n.driver] for n in spec.nets if b.id in n.sinks and n.driver in rank]
            outs = [rank[s] for n in spec.nets if n.driver == b.id for s in n.sinks if s in rank]
            if ins and outs:
                rank[b.id] = int(round((max(ins) + min(outs)) / 2))
    row = {b.id: b.row for b in spec.blocks}
    taken = {}
    for b in spec.blocks:
        r = row[b.id]
        while (rank[b.id], r) in taken:
            r = r + 1 if r >= 0 else r - 1
        row[b.id] = r
        taken[(rank[b.id], r)] = b.id
    return rank, row


def _node_pos(nid, rank, row, spec):
    if nid in rank:
        return rank[nid], row[nid]
    for n in spec.nets:                       # ports sit next to what they connect to
        if n.driver == nid and n.sinks and n.sinks[0] in rank:
            return rank[n.sinks[0]] - 0.5, row[n.sinks[0]]
        if nid in n.sinks and n.driver in rank:
            return rank[n.driver] + 0.5, row[n.driver]
    return 0, 0


def _choose_sides(spec, lblocks, rank, row, rng):
    """Assign the side of every block terminal. Returns {(net, node, role): side}."""
    sides = {}
    used = {b: {} for b in lblocks}     # block -> side -> count
    pos = lambda nid: _node_pos(nid, rank, row, spec)
    for n in spec.nets:
        for s in n.sinks:
            if s not in lblocks:
                continue
            b = lblocks[s]
            flow = "W" if b.reverse else "E"
            d_in = REV[flow]
            uk, ur = pos(n.driver)
            dk, dr = uk - b.rank, ur - b.row
            vert = "S" if dr > 0 else "N"
            if dr == 0:
                upstream = (dk < 0 and flow == "E") or (dk > 0 and flow == "W")
                side = d_in if upstream else ("S" if rng.random() < 0.7 else "N")
            elif abs(dk) < 0.75:
                side = vert
            elif s in n.feedback:
                side = vert if rng.random() < 0.75 else d_in
            else:
                side = d_in if rng.random() < 0.6 else vert
            if b.shape == "triangle" and side == flow:
                side = "S" if dr >= 0 else "N"
            if b.shape == "circle":
                pref = [side, d_in, "S" if dr >= 0 else "N", "N" if dr >= 0 else "S"]
                side = next(sd for sd in pref + ["N", "S", d_in] if used[s].get(sd, 0) == 0 and sd != flow)
            sides[(n.id, s, "sink")] = side
            used[s][side] = used[s].get(side, 0) + 1
    for n in spec.nets:
        if n.driver not in lblocks:
            continue
        b = lblocks[n.driver]
        flow = "W" if b.reverse else "E"
        side = flow
        if b.shape == "rect":
            sk = [pos(s) for s in n.sinks]
            if sk and all(abs(k - b.rank) < 0.75 and r != b.row for k, r in sk):
                below = all(r > b.row for _, r in sk)
                above = all(r < b.row for _, r in sk)
                if below or above:
                    side = "S" if below else "N"
        if b.shape == "circle" and used[n.driver].get(side, 0):
            side = next(sd for sd in ("E", "W", "N", "S") if used[n.driver].get(sd, 0) == 0)
        sides[(n.id, n.driver, "driver")] = side
        used[n.driver][side] = used[n.driver].get(side, 0) + 1
    return sides, used


def _snap(v, g):
    return int(round(v / g)) * g


def _apex_edge_y(b, x, top=True):
    """y of the slanted triangle edge at x (triangle pointing left or right)."""
    x1, y1, x2, y2 = b.box
    w, h = x2 - x1, y2 - y1
    frac = (x - x1) / w if b.orient == "r" else (x2 - x) / w
    return y1 + frac * h / 2 if top else y2 - frac * h / 2


# ----------------------------------------------------------------------------- main
def build(spec, style, rng):
    g = style["g"]
    te = TextEngine(style["font"])
    fs = style["font_size"]
    blocks = {b.id: b for b in spec.blocks}

    # merge extra output nets of triangles / circles into one (single output pin)
    for b in spec.blocks:
        if b.shape in ("triangle", "circle"):
            outs = [n for n in spec.nets if n.driver == b.id]
            for extra in outs[1:]:
                outs[0].sinks += [s for s in extra.sinks if s not in outs[0].sinks]
                outs[0].feedback |= extra.feedback
                spec.nets.remove(extra)

    rank, row = _rows_cols(spec, blocks)
    lb = {}
    for b in spec.blocks:
        orient = None
        if b.shape == "triangle":
            orient = "l" if b.reverse else "r"
        lb[b.id] = LBlock(b.id, b.label, b.shape, orient, b.glyph, b.caption, row[b.id], rank[b.id], b.reverse)
    sides, used = _choose_sides(spec, lb, rank, row, rng)

    # --- sizes (in cells)
    size = {}
    for b in lb.values():
        npin = max([used[b.id].get(sd, 0) for sd in ("W", "E")] + [1])
        npin_v = max([used[b.id].get(sd, 0) for sd in ("N", "S")] + [1])
        if b.shape == "rect":
            tw, th = te.measure(b.label or "", fs) if b.label else (fs * 2, fs)
            wc = max(math.ceil((tw + 2 * style["pad_x"]) / g), style["min_w"], 2 * npin_v + 2)
            hc = max(math.ceil((th + 2 * style["pad_y"]) / g), style["min_h"], 2 * npin + 2)
            hc += hc % 2
            wc += wc % 2
        elif b.shape == "triangle":
            hc = max(style["tri_h"], 2 * npin + 4)
            hc += hc % 2
            wc = int(round(hc * rng.uniform(0.9, 1.2)))
            wc += wc % 2
            if b.label:
                tw, th = te.measure(b.label, fs * 0.9)
                if tw > wc * g * 0.55 or th > hc * g * 0.45:
                    b.caption, b.label = (b.caption or b.label), None
        else:
            hc = wc = style["circle_d"]
        size[b.id] = (wc, hc)

    # --- grid positions
    ranks = sorted({b.rank for b in lb.values()})
    rows = sorted({b.row for b in lb.values()})
    colw = {k: max(size[b.id][0] for b in lb.values() if b.rank == k) for k in ranks}
    rowh = {r: max(size[b.id][1] for b in lb.values() if b.row == r) for r in rows}
    cap_extra = {r: (2 if any(b.caption for b in lb.values() if b.row == r) else 0) for r in rows}
    label_w = {}
    for n in spec.nets:
        if n.label and n.driver in lb:
            label_w[lb[n.driver].rank] = max(label_w.get(lb[n.driver].rank, 0), te.measure(n.label, fs * 0.85)[0])
    origin = 16
    cx, x = {}, origin
    for k in range(min(ranks), max(ranks) + 1):
        w = colw.get(k, 4)
        cx[k] = x + w / 2
        gap = max(style["gap_x"], math.ceil(label_w.get(k, 0) / g) + 5)
        x += w + gap
    cy, y = {}, origin + 4
    for r in range(min(rows), max(rows) + 1):
        h = rowh.get(r, 4)
        cy[r] = y + h / 2
        y += h + style["gap_y"] + cap_extra.get(r, 0)
    for b in lb.values():
        wc, hc = size[b.id]
        i1 = int(round(cx[b.rank] - wc / 2))
        j1 = int(round(cy[b.row] - hc / 2))
        b.box = [i1 * g, j1 * g, (i1 + wc) * g, (j1 + hc) * g]

    # --- terminals on blocks
    lnets = {}
    for n in spec.nets:
        lnets[n.id] = LNet(n.id, n.driver, list(n.sinks), n.label, set(n.feedback), dict(n.signs))
    per_side = {}
    for (nid, node, role), side in sides.items():
        t = Terminal(node, nid, role, side)
        other = [lnets[nid].driver] if role == "sink" else lnets[nid].sinks
        k, r = _node_pos(other[0], rank, row, spec)
        t.sort_key = (r * 1000 + k) if side in ("W", "E") else (k * 1000 + r)
        per_side.setdefault((node, side), []).append(t)
    for (node, side), ts in per_side.items():
        b = lb[node]
        ts.sort(key=lambda t: t.sort_key)
        x1, y1, x2, y2 = [v // g for v in b.box]
        for idx, t in enumerate(ts):
            if b.shape == "circle":
                i = (x1 + x2) // 2
                j = (y1 + y2) // 2
                e = {"W": (x1, j), "E": (x2, j), "N": (i, y1), "S": (i, y2)}[side]
                anchor = (e[0] * g, e[1] * g)
            elif b.shape == "triangle" and side in ("W", "E") and side == ("E" if b.orient == "r" else "W"):
                e = (x2 if side == "E" else x1, (y1 + y2) // 2)
                anchor = (e[0] * g, e[1] * g)
            elif b.shape == "triangle" and side in ("W", "E"):
                lo, hi = y1 + max(1, (y2 - y1) // 5), y2 - max(1, (y2 - y1) // 5)
                j = lo + round((hi - lo) * (idx + 1) / (len(ts) + 1))
                e = (x1 if side == "W" else x2, j)
                anchor = (e[0] * g, e[1] * g)
            elif b.shape == "triangle":
                w = x2 - x1
                base = x1 if b.orient == "r" else x2
                sgn = 1 if b.orient == "r" else -1
                i = base + sgn * max(1, round(w * (0.22 + 0.2 * (idx + 1) / (len(ts) + 1))))
                e = (i, y1 if side == "N" else y2)
                anchor = (i * g, _apex_edge_y(b, i * g, top=(side == "N")))
            else:
                L = (y2 - y1) if side in ("W", "E") else (x2 - x1)
                off = round(L * (idx + 1) / (len(ts) + 1))
                e = {"W": (x1, y1 + off), "E": (x2, y1 + off), "N": (x1 + off, y1), "S": (x1 + off, y2)}[side]
                anchor = (e[0] * g, e[1] * g)
            nx_, ny_ = NORMAL[side]
            t.anchor = anchor
            t.stub = [(e[0] + nx_, e[1] + ny_), (e[0] + 2 * nx_, e[1] + 2 * ny_)]
            b.terms.append(t)
            lnets[t.net].terms.append(t)

    # --- captions
    for b in lb.values():
        if b.caption:
            x1, y1, x2, y2 = b.box
            below = not any(t.side == "S" for t in b.terms)
            anc = ((x1 + x2) / 2, y2 + 0.45 * g) if below else ((x1 + x2) / 2, y1 - 0.45 * g)
            b.caption_box = te.box_at(b.caption, anc, fs * 0.9, "ma" if below else "md")
            b.caption_anchor = (anc, "ma" if below else "md")

    # --- ports
    lports = {}
    for p in spec.ports:
        lports[p.id] = LPort(p.id, p.kind)
    left_x = None
    for n in lnets.values():
        for pid, role in ([(n.driver, "driver")] if n.driver in lports else []) + \
                         [(s, "sink") for s in n.sinks if s in lports]:
            port = lports[pid]
            if port.term is not None:
                continue
            ref = next((t for t in n.terms if (t.role != role)), None)
            if ref is None:
                continue
            nx_, ny_ = NORMAL[ref.side]
            L = style["port_dist"]
            e = (ref.stub[0][0] - nx_, ref.stub[0][1] - ny_)
            pt = (e[0] + L * nx_, e[1] + L * ny_)
            if ref.side == "W" and lb[ref.node].rank == min(ranks):
                left_x = pt[0] if left_x is None else min(left_x, pt[0])
            t = Terminal(pid, n.id, role, REV[ref.side])
            t.anchor = (pt[0] * g, pt[1] * g)
            d = DIRS[t.side]
            t.stub = [(pt[0] + d[0], pt[1] + d[1]), (pt[0] + 2 * d[0], pt[1] + 2 * d[1])]
            t.extra = [pt]
            port.term = t
            port.point = t.anchor
            n.terms.append(t)
    for port in lports.values():   # align left-most input ports and place their labels
        t = port.term
        if t is None:
            continue
        if t.side == "E" and left_x is not None and t.anchor[0] < (left_x + 3) * g:
            i = left_x
            j = t.anchor[1] // g
            t.anchor = (i * g, j * g)
            t.stub = [(i + 1, j), (i + 2, j)]
            t.extra = [(i, j)]
            port.point = t.anchor
        ox, oy = NORMAL[REV[t.side]]
        gap = style["terminal_r"] + 4
        px, py = port.point
        port.label_anchor = (px + ox * gap, py + oy * gap)
        port.label_align = {(-1, 0): "rm", (1, 0): "lm", (0, -1): "md", (0, 1): "ma"}[(ox, oy)]
        port.label_box = te.box_at(port.id, port.label_anchor, fs * 0.9, port.label_align)

    # --- rails
    lrails = []
    for bid, name, where in spec.rails:
        b = lb.get(bid)
        if b is None or any(t.side == ("N" if where == "top" else "S") for t in b.terms):
            continue
        x1, y1, x2, y2 = b.box
        x = _snap((x1 + x2) / 2, g)
        if b.shape == "triangle":
            x = _snap(x1 + (x2 - x1) * (0.35 if b.orient == "r" else 0.65), g)
            y0 = _apex_edge_y(b, x, top=(where == "top"))
        elif b.shape == "circle":
            y0 = y1 if where == "top" else y2
        else:
            y0 = y1 if where == "top" else y2
        L = style["rail_len"] * g
        y1e = (y1 - L) if where == "top" else (y2 + L)
        r = LRail(bid, name, where, (x, y0), (x, y1e))
        r.label_anchor = (x, y1e - 3) if where == "top" else (x, y1e + 3)
        r.label_align = "md" if where == "top" else "ma"
        r.label_box = te.box_at(name, r.label_anchor, fs * 0.85, r.label_align)
        lrails.append(r)

    # --- subsystems
    lsubs = []
    owned = set()
    for k, (label, members) in enumerate(spec.subsystems, 1):
        members = [m for m in members if m in lb and m not in owned]
        if not members:
            continue
        boxes = [lb[m].box for m in members] + [lb[m].caption_box for m in members if lb[m].caption_box]
        boxes += [r.label_box for r in lrails if r.block in members]
        boxes += [[min(r.p0[0], r.p1[0]), min(r.p0[1], r.p1[1]), max(r.p0[0], r.p1[0]), max(r.p0[1], r.p1[1])]
                  for r in lrails if r.block in members]
        ux1, uy1, ux2, uy2 = [min(b[0] for b in boxes), min(b[1] for b in boxes),
                              max(b[2] for b in boxes), max(b[3] for b in boxes)]
        pad = style["sub_pad"]
        tw, th = te.measure(label, fs * 0.85)
        top_pad = pad + math.ceil((th + 4) / g)
        box = [(math.floor(ux1 / g) - pad) * g, (math.floor(uy1 / g) - top_pad) * g,
               (math.ceil(ux2 / g) + pad) * g, (math.ceil(uy2 / g) + pad) * g]
        if box[2] - box[0] < tw + 2 * g:
            box[2] = box[0] + _snap(tw + 3 * g, g)
        clash = False
        for ob in lb.values():
            if ob.id not in members and _overlap(_grow(ob.box, g), box):
                clash = True
        for p in lports.values():
            if p.label_box and _overlap(p.label_box, box) or (p.term and _inside_pt(p.point, box)):
                clash = True
        for r in lrails:
            if r.block not in members and r.label_box and _overlap(r.label_box, box):
                clash = True
        for s in lsubs:
            if _overlap(s.box, box):
                clash = True
        if clash:
            continue
        s = LSub(f"S{len(lsubs) + 1}", label, members, box)
        s.title_anchor = (box[0] + 0.6 * g, box[1] + 0.5 * g)
        s.title_box = te.box_at(label, s.title_anchor, fs * 0.85, "la")
        for m in members:
            lb[m].parent = s.id
            owned.add(m)
        lsubs.append(s)

    # --- canvas
    allb = [b.box for b in lb.values()] + [s.box for s in lsubs] + \
           [p.label_box for p in lports.values() if p.label_box] + [r.label_box for r in lrails] + \
           [b.caption_box for b in lb.values() if b.caption_box]
    W = int(max(b[2] for b in allb) + origin * g)
    H = int(max(b[3] for b in allb) + origin * g)

    grid = Grid(W, H, g)
    for b in lb.values():
        x1, y1, x2, y2 = [v // g for v in b.box]
        grid.block_grid_box(x1 - 1, y1 - 1, x2 + 1, y2 + 1)
        if b.caption_box:
            grid.block_px_box(b.caption_box, g * 0.5)
    for p in lports.values():
        if p.label_box:
            grid.block_px_box(p.label_box, g * 0.5)
    for s in lsubs:
        grid.block_px_box(s.title_box, g * 0.5)
        grid.mark_boundary(*[v // g for v in s.box])
    router = Router(grid, bend=style["c_bend"], cross=style["c_cross"])
    rail_net0 = 10_000
    for k, r in enumerate(lrails):
        grid.block_px_box(r.label_box, g * 0.5)
        i = int(r.p0[0] // g)
        ja, jb = sorted((int(math.floor(r.p0[1] / g)), int(r.p1[1] // g)))
        for j in range(ja, jb + 1):
            if grid.inb(i, j):
                grid.blocked[i, j] = False
                grid.owner[i, j] = rail_net0 + k
                grid.orient[i, j] = FIXED
    net_index = {nid: k for k, nid in enumerate(lnets)}
    for n in lnets.values():
        for t in n.terms:
            for p in t.stub + t.extra:
                if grid.inb(*p):
                    grid.reserve(p, net_index[n.id])

    # --- route
    order = sorted(lnets.values(), key=lambda n: (bool(n.feedback), _net_span(n)))
    dropped = []
    for n in order:
        ni = net_index[n.id]
        drv = next((t for t in n.terms if t.role == "driver"), None)
        sinks = [t for t in n.terms if t.role == "sink"]
        if drv is None or not sinks:
            dropped += [(n.id, t.node) for t in sinks]
            continue
        router.claim(ni, drv.extra + drv.stub, AX[drv.side])
        stub_cells = set(drv.stub + drv.extra)
        sinks.sort(key=lambda t: abs(t.stub[1][0] - drv.stub[1][0]) + abs(t.stub[1][1] - drv.stub[1][1]))
        for t in sinks:
            target, arrive = t.stub[1], REV[t.side]
            if not router.routes.get(ni):
                sources = [(drv.stub[1], drv.side, 0.0)]
            else:
                sources = router.branch_sources(ni, stub_cells)
            path = router.search(ni, sources, target, arrive)
            if path is None:
                saved = (router.c_adj, router.c_cross)
                router.c_adj, router.c_cross = 0.0, 3.0
                path = router.search(ni, sources, target, arrive)
                router.c_adj, router.c_cross = saved
            if path is None:
                dropped.append((n.id, t.node))
                continue
            router.commit(ni, path, branch_from_tree=bool(router.routes.get(ni)))
            router.claim(ni, [t.stub[1], t.stub[0]] + t.extra, AX[t.side])
            stub_cells |= set(t.stub + t.extra)
            n.routed_sinks.append(t.node)
        if not router.routes.get(ni):
            n.routed_sinks = []
    for n in lnets.values():   # release reservations of sinks that were not drawn
        for t in n.terms:
            if t.role == "sink" and t.node not in n.routed_sinks:
                for p in t.stub + t.extra:
                    grid.reserved.pop(p, None)

    # --- net labels and summing-node signs (placed after routing, never over wires)
    for n in lnets.values():
        if n.label and n.routed_sinks:
            _place_net_label(n, router.routes.get(net_index[n.id], []), grid, te, fs * 0.85, g)
    signs = []
    placed_text = [n.label_box for n in lnets.values() if n.label_box] + \
                  [b.caption_box for b in lb.values() if b.caption_box] + \
                  [p.label_box for p in lports.values() if p.label_box] + [r.label_box for r in lrails]
    for n in lnets.values():
        for s, sign in n.signs.items():
            b = lb.get(s)
            if b is None or b.shape != "circle" or s not in n.routed_sinks:
                continue
            t = next(t for t in n.terms if t.node == s and t.role == "sink")
            ax_, ay_ = t.anchor
            off = 1.3 * g
            anc = {"W": (ax_ - off, ay_ - off), "N": (ax_ - off, ay_ - off), "S": (ax_ - off, ay_ + off),
                   "E": (ax_ + off, ay_ - off)}[t.side]
            txt = "+" if sign == "+" else "−"
            box = te.box_at(txt, anc, fs * 0.8, "mm")
            box = [box[0], box[1] + 0.15 * fs, box[2], box[3] - 0.15 * fs]   # measure() pads for descenders
            if grid.px_box_wire_free(box, 1) and not any(_overlap(box, q) for q in placed_text):
                placed_text.append(box)
                signs.append((txt, anc, s, n.id))

    diag = Diagram(spec.name, style, W, H, lb, lports, lnets, lrails, lsubs, router, signs, dropped)
    diag.net_index = net_index
    return diag


def _net_span(n):
    xs = [t.stub[1][0] for t in n.terms]
    ys = [t.stub[1][1] for t in n.terms]
    return (max(xs) - min(xs) + max(ys) - min(ys)) if xs else 0


def _grow(b, m):
    return [b[0] - m, b[1] - m, b[2] + m, b[3] + m]


def _overlap(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def _inside_pt(p, b):
    return b[0] <= p[0] <= b[2] and b[1] <= p[1] <= b[3]


def _place_net_label(n, routes, grid, te, size, g):
    w, h = te.measure(n.label, size)
    cands = []
    for poly in routes:
        pts = [grid.xy(p) for p in poly]
        for a, b in zip(pts, pts[1:]):
            L = abs(b[0] - a[0]) + abs(b[1] - a[1])
            if a[1] == b[1] and L >= w + 2 * g:
                mx = (a[0] + b[0]) / 2
                cands.append((0, -L, (mx, a[1] - 3), "md"))
                cands.append((1, -L, (mx, a[1] + 3), "ma"))
            elif a[0] == b[0] and L >= h + 2 * g:
                my = (a[1] + b[1]) / 2
                cands.append((2, -L, (a[0] + 4, my), "lm"))
                cands.append((3, -L, (a[0] - 4, my), "rm"))
    cands.sort(key=lambda c: (c[0], c[1]))
    for _, _, anc, align in cands:
        box = te.box_at(n.label, anc, size, align)
        if grid.px_box_is_free(box, 1):
            grid.block_px_box(box, 1)
            n.label_anchor, n.label_align, n.label_box = anc, align, box
            return True
    n.label = None
    return False


def net_tree_graph(diag, n):
    """Graph of grid points (plus terminal anchors) for one net, for driver->sink path extraction."""
    ni = diag.net_index[n.id]
    G = nx.Graph()
    for full in diag.router.full_paths.get(ni, []):
        for a, b in zip(full, full[1:]):
            G.add_edge(a, b)
    for t in n.terms:
        if t.role == "sink" and t.node not in n.routed_sinks:
            continue
        seq = [("T", t.node, t.role)] + t.extra[::-1] + t.stub
        for a, b in zip(seq, seq[1:]):
            G.add_edge(a, b)
    return G


def edge_polyline(diag, n, sink):
    G = net_tree_graph(diag, n)
    try:
        path = nx.shortest_path(G, ("T", n.driver, "driver"), ("T", sink, "sink"))
    except (nx.NetworkXNoPath, nx.NodeNotFound):
        return None
    drv = next(t for t in n.terms if t.role == "driver")
    snk = next(t for t in n.terms if t.role == "sink" and t.node == sink)
    pts = [drv.anchor] + [diag.router.G.xy(p) for p in compress(path[1:-1])] + [snk.anchor]
    out = [pts[0]]
    for p in pts[1:]:
        if p != out[-1]:
            out.append(p)
    return out
