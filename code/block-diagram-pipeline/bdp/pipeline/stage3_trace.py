"""Stage 3 (skeleton backend): wire tracing, net grouping and endpoint association.

1. binarize; erase detected blocks, text, arrowheads and port terminals; erase subsystem boundary
   strokes except where a wire crosses them;
2. skeletonize; build a graph whose nodes are skeleton pixels of degree != 2 (clustered) and whose
   edges are the pixel chains between them; merge the spurious corner clusters skeletons produce at
   right-angle bends, prune short spurs;
3. junction vs crossing: a degree-3 node is a T-junction; a degree-4 node whose arms form two
   straight pairs is a crossing (two separate wires) unless a junction dot was detected there;
4. nets = union of edges across junctions; free ends are matched to arrowheads, block sides and port
   terminals. Ends that touch nothing are left for Stage 4 (ports and rails, bound by their text).
"""
from __future__ import annotations

import math

import numpy as np
from scipy import ndimage as ndi
from skimage.filters import threshold_otsu
from skimage.measure import approximate_polygon
from skimage.morphology import skeletonize

from ..common import center, nearest_side, point_box_dist

N8 = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]
_K = np.ones((3, 3), np.uint8)
_K[1, 1] = 0


# ----------------------------------------------------------------------------- image prep
def binarize(gray):
    try:
        t = threshold_otsu(gray)
    except ValueError:
        t = 128
    return gray < min(max(t, 100), 200)


def stroke_width(ink):
    sk = skeletonize(ink)
    if not sk.any():
        return 2.0
    dt = ndi.distance_transform_edt(ink)
    return float(max(1.0, np.median(2 * dt[sk] - 1)))


def _erase(m, box, pad):
    H, W = m.shape
    x1, y1 = max(int(math.floor(box[0] - pad)), 0), max(int(math.floor(box[1] - pad)), 0)
    x2, y2 = min(int(math.ceil(box[2] + pad)), W - 1), min(int(math.ceil(box[3] + pad)), H - 1)
    if x1 <= x2 and y1 <= y2:
        m[y1:y2 + 1, x1:x2 + 1] = False


def _erase_text(m, ink, box, ws):
    """Erase a text box, but keep straight wire runs passing through it: a row (column) whose ink spans
    the box and continues on both sides is a wire under the label, not part of the label."""
    H, W = ink.shape
    x1, y1 = max(int(math.floor(box[0] - 1)), 0), max(int(math.floor(box[1] - 1)), 0)
    x2, y2 = min(int(math.ceil(box[2] + 1)), W - 1), min(int(math.ceil(box[3] + 1)), H - 1)
    if x2 <= x1 or y2 <= y1:
        return
    keep = np.zeros((y2 - y1 + 1, x2 - x1 + 1), bool)
    o = int(math.ceil(ws)) + 2
    if x1 - o >= 0 and x2 + o < W:
        for y in range(y1, y2 + 1):
            if ink[y, x1 - o] and ink[y, x2 + o] and ink[y, x1:x2 + 1].mean() > 0.9:
                keep[y - y1, :] = ink[y, x1:x2 + 1]
    if y1 - o >= 0 and y2 + o < H:
        for x in range(x1, x2 + 1):
            if ink[y1 - o, x] and ink[y2 + o, x] and ink[y1:y2 + 1, x].mean() > 0.9:
                keep[:, x - x1] |= ink[y1:y2 + 1, x]
    m[y1:y2 + 1, x1:x2 + 1] = keep


def _erase_boundary(m, ink, box, band):
    """Erase a subsystem outline, keeping pixels where a wire crosses it (ink on both sides)."""
    H, W = ink.shape
    x1, y1, x2, y2 = [int(round(v)) for v in box]
    probe = band + 3

    def col_cross(x, y):
        ya, yb = y - probe, y + probe
        if ya < 0 or yb >= H:
            return False
        xs = slice(max(x - 1, 0), min(x + 2, W))
        return ink[ya, xs].any() and ink[yb, xs].any()

    def row_cross(x, y):
        xa, xb = x - probe, x + probe
        if xa < 0 or xb >= W:
            return False
        ys = slice(max(y - 1, 0), min(y + 2, H))
        return ink[ys, xa].any() and ink[ys, xb].any()

    for y in (y1, y2):
        for x in range(max(x1 - band, 0), min(x2 + band + 1, W)):
            if not col_cross(x, y):
                m[max(y - band, 0):min(y + band + 1, H), x] = False
    for x in (x1, x2):
        for y in range(max(y1 - band, 0), min(y2 + band + 1, H)):
            if not row_cross(x, y):
                m[y, max(x - band, 0):min(x + band + 1, W)] = False


def wire_mask(gray, blocks, subsystems, dets, tokens):
    ink = binarize(gray)
    ws = stroke_width(ink)
    m = ink.copy()
    pad = int(math.ceil(ws)) + 1
    for b in blocks:
        _erase(m, b["bbox"], pad)
    for t in tokens:
        _erase_text(m, ink, t["bbox"], ws)
    for d in dets:
        if d["cls"] in ("arrowhead", "port_terminal"):
            _erase(m, d["bbox"], 1)
    for s in subsystems:
        _erase_boundary(m, ink, s["bbox"], int(math.ceil(ws)) + 2)
    return m, ws, pad


# ----------------------------------------------------------------------------- skeleton graph
class SkGraph:
    def __init__(self):
        self.nodes = {}      # id -> {"pix": [(y, x)], "c": (x, y)}
        self.edges = {}      # id -> {"a": node, "b": node, "path": [(x, y)], "len": float}
        self._ne = 0

    def add_edge(self, a, b, path):
        self._ne += 1
        L = sum(math.dist(p, q) for p, q in zip(path, path[1:]))
        self.edges[self._ne] = {"a": a, "b": b, "path": path, "len": L}
        return self._ne

    def incident(self, n):
        return [e for e, d in self.edges.items() if d["a"] == n or d["b"] == n]

    def degree(self, n):
        return sum((d["a"] == n) + (d["b"] == n) for d in self.edges.values())

    def path_from(self, e, n):
        d = self.edges[e]
        return d["path"] if d["a"] == n else d["path"][::-1]


def build_graph(sk):
    deg = ndi.convolve(sk.astype(np.uint8), _K, mode="constant") * sk
    node_mask = sk & (deg != 2)
    lab, n = ndi.label(node_mask, structure=np.ones((3, 3)))
    G = SkGraph()
    ys, xs = np.nonzero(node_mask)
    for y, x in zip(ys, xs):
        G.nodes.setdefault(int(lab[y, x]), {"pix": []})["pix"].append((int(y), int(x)))
    for k, nd in G.nodes.items():
        a = np.array(nd["pix"], float)
        nd["c"] = (float(a[:, 1].mean()), float(a[:, 0].mean()))
    H, W = sk.shape
    visited = np.zeros_like(sk, bool)
    seen_pairs = set()
    for c, nd in G.nodes.items():
        for (y, x) in nd["pix"]:
            for dy, dx in N8:
                qy, qx = y + dy, x + dx
                if not (0 <= qy < H and 0 <= qx < W) or not sk[qy, qx] or lab[qy, qx] == c:
                    continue
                if lab[qy, qx] > 0:
                    d = int(lab[qy, qx])
                    key = (min(c, d), max(c, d))
                    if key not in seen_pairs:
                        seen_pairs.add(key)
                        G.add_edge(c, d, [(x, y), (qx, qy)])
                    continue
                if visited[qy, qx]:
                    continue
                path = [(x, y), (qx, qy)]
                visited[qy, qx] = True
                py, px, cy, cx = y, x, qy, qx
                end = None
                while True:
                    nxt = None
                    for ey, ex in N8:
                        ry, rx = cy + ey, cx + ex
                        if not (0 <= ry < H and 0 <= rx < W) or not sk[ry, rx] or (ry, rx) == (py, px):
                            continue
                        if lab[ry, rx] > 0:
                            if len(path) > 2 or lab[ry, rx] != c:
                                nxt = (ry, rx)
                                break
                            continue
                        if not visited[ry, rx]:
                            nxt = (ry, rx)
                    if nxt is None:
                        break
                    ry, rx = nxt
                    path.append((rx, ry))
                    if lab[ry, rx] > 0:
                        end = int(lab[ry, rx])
                        break
                    visited[ry, rx] = True
                    py, px, cy, cx = cy, cx, ry, rx
                if end is not None:
                    G.add_edge(c, end, path)
    return G


def _merge_nodes(G, keep, drop):
    pk, pd = G.nodes[keep], G.nodes.pop(drop)
    pk["pix"] += pd["pix"]
    a = np.array(pk["pix"], float)
    pk["c"] = (float(a[:, 1].mean()), float(a[:, 0].mean()))
    for d in G.edges.values():
        if d["a"] == drop:
            d["a"] = keep
        if d["b"] == drop:
            d["b"] = keep


def simplify_graph(G, ws, protect=None):
    spur = 2.5 * ws + 4
    short_loop = 3 * ws + 4
    merge_len = 2.0 * ws + 3
    changed = True
    while changed:
        changed = False
        for e, d in list(G.edges.items()):         # short self loops (corner artifacts)
            if d["a"] == d["b"] and d["len"] < short_loop:
                del G.edges[e]
                changed = True
        for e, d in list(G.edges.items()):         # spurs
            if e not in G.edges:
                continue
            da, db = G.degree(d["a"]), G.degree(d["b"])
            if d["len"] < spur and ((da == 1 and db >= 3) or (db == 1 and da >= 3)):
                leaf = d["a"] if da == 1 else d["b"]
                if protect is not None and protect(G.nodes[leaf]["c"]):
                    continue                        # a real wire end (arrowhead / block / terminal), keep it
                del G.edges[e]
                G.nodes.pop(leaf, None)
                changed = True
        for n in list(G.nodes):                     # pass-through nodes (degree 2)
            if n not in G.nodes:
                continue
            inc = G.incident(n)
            if len(inc) == 2 and inc[0] != inc[1]:
                e1, e2 = inc
                p1 = G.path_from(e1, n)[::-1]       # ... -> n
                p2 = G.path_from(e2, n)             # n -> ...
                a = G.edges[e1]["a"] if G.edges[e1]["b"] == n else G.edges[e1]["b"]
                b = G.edges[e2]["b"] if G.edges[e2]["a"] == n else G.edges[e2]["a"]
                del G.edges[e1], G.edges[e2]
                G.nodes.pop(n)
                G.add_edge(a, b, p1 + p2[1:])
                changed = True
        for e, d in list(G.edges.items()):         # nearby junction clusters (crossings split in two)
            if e not in G.edges or d["a"] == d["b"]:
                continue
            if d["len"] < merge_len and G.degree(d["a"]) >= 3 and G.degree(d["b"]) >= 3:
                del G.edges[e]
                _merge_nodes(G, d["a"], d["b"])
                changed = True
                break
    for n in [n for n in G.nodes if G.degree(n) == 0]:
        G.nodes.pop(n)
    return G


def _arm(G, e, n, L, ws=1.0):
    """Direction in which edge e leaves node n: along the first straight run of the edge (so a bend
    shortly after a crossing does not tilt the estimate), measured over at most L px."""
    path = G.path_from(e, n)
    c = G.nodes[n]["c"]
    acc, cut = 0.0, [path[0]]
    for p, q in zip(path, path[1:]):
        acc += math.dist(p, q)
        cut.append(q)
        if acc >= L:
            break
    poly = approximate_polygon(np.array(cut, float), 1.0)
    pt = next((tuple(v) for v in poly[1:] if math.dist(v, c) >= ws + 2), tuple(poly[-1]))
    v = (pt[0] - c[0], pt[1] - c[1])
    s = math.hypot(*v) or 1.0
    return (v[0] / s, v[1] / s)


def _crossing_pairs(G, n, ws):
    inc = G.incident(n)
    if len(inc) != 4:
        return None
    arms = [_arm(G, e, n, 3 * ws + 8, ws) for e in inc]
    for a, b, c, d in ((0, 1, 2, 3), (0, 2, 1, 3), (0, 3, 1, 2)):
        dot1 = arms[a][0] * arms[b][0] + arms[a][1] * arms[b][1]
        dot2 = arms[c][0] * arms[d][0] + arms[c][1] * arms[d][1]
        if dot1 < -0.85 and dot2 < -0.85:
            return [(inc[a], inc[b]), (inc[c], inc[d])]
    return None


def _end_dir(path, ws):
    """Outward direction at a free wire end: last straight run of the wire (skeletons curl at line ends),
    snapped to the nearest axis when within 20 degrees (block-diagram wiring is Manhattan)."""
    L = 4 * ws + 10
    acc, cut = 0.0, [path[0]]
    for p, q in zip(path, path[1:]):
        acc += math.dist(p, q)
        cut.append(q)
        if acc >= L:
            break
    poly = approximate_polygon(np.array(cut, float), 1.5)
    a = poly[0]
    b = next((v for v in poly[1:] if math.dist(v, a) >= ws + 3), poly[-1])
    u = (a[0] - b[0], a[1] - b[1])
    s = math.hypot(*u) or 1.0
    u = (u[0] / s, u[1] / s)
    if abs(u[0]) >= math.cos(math.radians(20)):
        return (math.copysign(1.0, u[0]), 0.0)
    if abs(u[1]) >= math.cos(math.radians(20)):
        return (0.0, math.copysign(1.0, u[1]))
    return u


# ----------------------------------------------------------------------------- nets
class _UF:
    def __init__(self):
        self.p = {}

    def find(self, x):
        self.p.setdefault(x, x)
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a, b):
        self.p[self.find(a)] = self.find(b)


def trace(gray, blocks, subsystems, dets, tokens):
    m, ws, pad = wire_mask(gray, blocks, subsystems, dets, tokens)
    sk = skeletonize(m)
    anchors = [b["bbox"] for b in blocks] + [d["bbox"] for d in dets if d["cls"] in ("arrowhead", "port_terminal")]
    near = lambda p: any(point_box_dist(p, b) <= pad + ws + 3 for b in anchors)
    G = simplify_graph(build_graph(sk), ws, protect=near)
    dots = [d["bbox"] for d in dets if d["cls"] == "junction_dot"]
    uf = _UF()
    junctions, crossings = [], []
    for e in G.edges:
        uf.find(e)
    for n, nd in G.nodes.items():
        inc = G.incident(n)
        if len(inc) <= 1:
            continue
        has_dot = any(point_box_dist(nd["c"], b) <= ws + 3 for b in dots)
        pairs = None if has_dot else _crossing_pairs(G, n, ws)
        if pairs:
            for a, b in pairs:
                uf.union(a, b)
            crossings.append(nd["c"])
        else:
            for e in inc[1:]:
                uf.union(inc[0], e)
            if len(inc) >= 3:
                junctions.append((n, nd["c"]))
    groups = {}
    for e in G.edges:
        groups.setdefault(uf.find(e), []).append(e)
    nets = []
    for k, edges in enumerate(sorted(groups.values(), key=lambda es: min(es)), 1):
        total = sum(G.edges[e]["len"] for e in edges)
        ends = []
        node_ids = {G.edges[e][s] for e in edges for s in ("a", "b")}
        for n in node_ids:
            if G.degree(n) == 1:
                e = G.incident(n)[0]
                path = G.path_from(e, n)                    # from the end inward
                c = path[0]
                ends.append({"xy": (float(c[0]), float(c[1])), "dir": _end_dir(path, ws), "node_id": n})
        if total < 2 * ws + 6 and len(ends) <= 2:
            continue                                        # specks (text remnants, noise)
        segs = [[tuple(map(float, p)) for p in approximate_polygon(np.array(G.edges[e]["path"], float), 1.2)]
                for e in edges]
        nets.append({"id": f"N{k}", "edges": edges, "segments": segs, "ends": ends,
                     "junctions": [c for n, c in junctions if n in node_ids],
                     "length": total})
    return {"nets": nets, "crossings": crossings, "stroke_width": ws, "pad": pad, "graph": G}


# ----------------------------------------------------------------------------- endpoint association
def associate(tr, blocks, dets):
    ws, pad = tr["stroke_width"], tr["pad"]
    arrows = [d for d in dets if d["cls"] == "arrowhead"]
    terms = [d for d in dets if d["cls"] == "port_terminal"]
    ends = [(net, e) for net in tr["nets"] for e in net["ends"]]
    # 1) arrowheads: each to its closest end that points into it
    cand = []
    for ai, a in enumerate(arrows):
        for k, (net, e) in enumerate(ends):
            d = point_box_dist(e["xy"], a["bbox"])
            c = center(a["bbox"])
            ahead = (c[0] - e["xy"][0]) * e["dir"][0] + (c[1] - e["xy"][1]) * e["dir"][1] > -1
            if d <= ws + 6 and ahead:
                cand.append((d, ai, k))
    used_a, used_e = set(), set()
    for d, ai, k in sorted(cand):
        if ai in used_a or k in used_e:
            continue
        used_a.add(ai)
        used_e.add(k)
        net, e = ends[k]
        b = arrows[ai]["bbox"]
        ux, uy = e["dir"]
        corners = [(b[0], b[1]), (b[2], b[1]), (b[0], b[3]), (b[2], b[3])]
        ext = max((cx - e["xy"][0]) * ux + (cy - e["xy"][1]) * uy for cx, cy in corners)
        e["arrowhead"] = ai
        e["tip"] = (e["xy"][0] + ux * ext, e["xy"][1] + uy * ext)
    # 2) what each end touches
    for net, e in ends:
        q = e.get("tip", e["xy"])
        tol = (2.0 if "tip" in e else pad) + ws + 3
        best, bd = None, None
        for b in blocks:
            d = point_box_dist(q, b["bbox"])
            c = center(b["bbox"])
            ahead = (c[0] - q[0]) * e["dir"][0] + (c[1] - q[1]) * e["dir"][1] > 0
            if d <= tol and ahead and (bd is None or d < bd):
                best, bd = b, d
        if best is not None:
            e["kind"], e["node"], e["side"] = "block", best["id"], nearest_side(q, best["bbox"])
            continue
        tbest, td = None, None
        for ti, t in enumerate(terms):
            d = point_box_dist(q, t["bbox"])
            if d <= ws + 4 and (td is None or d < td):
                tbest, td = ti, d
        if tbest is not None:
            e["kind"], e["terminal"] = "terminal", tbest
            e["terminal_bbox"] = terms[tbest]["bbox"]
        else:
            e["kind"] = "dangling"
    return tr


# ----------------------------------------------------------------------------- abutting blocks
def add_short_links(tr, gray, blocks, dets, max_gap=None):
    """Connect blocks that face each other across a gap too short to survive block masking.

    Two blocks are linked when their facing sides overlap by at least half the smaller side and some
    row (column) of the original ink bridges the gap. Each link becomes a 2-end net; an arrowhead in
    the gap marks the end it points to. Pairs already joined by a traced net are skipped.
    """
    ink = binarize(gray)
    ws = tr["stroke_width"]
    max_gap = max_gap or (6 * ws + 24)
    arrows = [d for d in dets if d["cls"] == "arrowhead"]
    joined = set()
    for net in tr["nets"]:
        nodes = {e.get("node") for e in net["ends"] if e.get("kind") == "block"}
        for a in nodes:
            for b in nodes:
                joined.add((a, b))
    k = len(tr["nets"])
    for A in blocks:
        for B in blocks:
            if A is B or (A["id"], B["id"]) in joined:
                continue
            a, b = A["bbox"], B["bbox"]
            for axis in ("h", "v"):
                if axis == "h":
                    gap0, gap1 = a[2], b[0]
                    lo, hi = max(a[1], b[1]), min(a[3], b[3])
                    small = min(a[3] - a[1], b[3] - b[1])
                else:
                    gap0, gap1 = a[3], b[1]
                    lo, hi = max(a[0], b[0]), min(a[2], b[2])
                    small = min(a[2] - a[0], b[2] - b[0])
                gap = gap1 - gap0
                if not (0 < gap <= max_gap) or hi - lo < 0.5 * small:
                    continue
                g0, g1 = int(math.ceil(gap0 + 1)), int(math.floor(gap1 - 1))
                if g1 - g0 < 2:
                    continue
                best = None
                for c in range(int(lo + 2), int(hi - 1)):
                    run = ink[c, g0:g1 + 1] if axis == "h" else ink[g0:g1 + 1, c]
                    if run.size and run.mean() >= 0.95:
                        best = c if best is None or abs(c - (lo + hi) / 2) < abs(best - (lo + hi) / 2) else best
                if best is None:
                    continue
                if axis == "h":
                    pa, pb, ua, ub, sa, sb = (gap0, best), (gap1, best), (-1.0, 0.0), (1.0, 0.0), "E", "W"
                else:
                    pa, pb, ua, ub, sa, sb = (best, gap0), (best, gap1), (0.0, -1.0), (0.0, 1.0), "S", "N"
                ea = {"xy": pa, "dir": ua, "kind": "block", "node": A["id"], "side": sa}
                eb = {"xy": pb, "dir": ub, "kind": "block", "node": B["id"], "side": sb}
                for ai, d in enumerate(arrows):        # arrowhead in the gap: which end does it point to?
                    c0 = ((d["bbox"][0] + d["bbox"][2]) / 2, (d["bbox"][1] + d["bbox"][3]) / 2)
                    inside = (gap0 - 2 <= (c0[0] if axis == "h" else c0[1]) <= gap1 + 2 and
                              lo - 2 <= (c0[1] if axis == "h" else c0[0]) <= hi + 2)
                    if inside:
                        da = math.dist(c0, pa)
                        db = math.dist(c0, pb)
                        (eb if db < da else ea)["arrowhead"] = ai
                        break
                k += 1
                tr["nets"].append({"id": f"N{k}", "edges": [], "segments": [[pa, pb]], "ends": [ea, eb],
                                   "junctions": [], "length": gap, "short_link": True})
                joined.add((A["id"], B["id"]))
                joined.add((B["id"], A["id"]))
    return tr
