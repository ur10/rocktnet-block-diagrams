"""Grid A* Manhattan router for synthetic block diagrams.

Wires run on grid lines (pitch g px). Rules that keep the drawing unambiguous, as in JSSC figures:
  * wires of different nets only cross at right angles, never overlap, never cross at a bend;
  * fan-out branches leave an existing wire perpendicularly, giving a T-junction (degree 3, never 4);
  * subsystem boundaries may be crossed at right angles but not followed;
  * every pin has a 2-cell straight stub so arrowheads fit and wires leave blocks perpendicularly.
"""
from __future__ import annotations

import heapq
import math

import numpy as np

FREE, BOUNDARY = -1, -2
NONE, HORIZ, VERT, FIXED = 0, 1, 2, 3
DIRS = {"E": (1, 0), "W": (-1, 0), "S": (0, 1), "N": (0, -1)}
DIR_LIST = ["E", "W", "S", "N"]
REV = {"E": "W", "W": "E", "N": "S", "S": "N"}
AXIS = {"E": HORIZ, "W": HORIZ, "N": VERT, "S": VERT}


class Grid:
    def __init__(self, width, height, g):
        self.g = g
        self.nx = int(math.ceil(width / g)) + 1
        self.ny = int(math.ceil(height / g)) + 1
        self.blocked = np.zeros((self.nx, self.ny), bool)
        self.owner = np.full((self.nx, self.ny), FREE, np.int32)
        self.orient = np.zeros((self.nx, self.ny), np.int8)
        self.reserved = {}          # (i, j) -> net index (pin stubs)

    # --- coordinates
    def xy(self, p):
        return (p[0] * self.g, p[1] * self.g)

    def ij(self, x, y):
        return (int(round(x / self.g)), int(round(y / self.g)))

    def inb(self, i, j):
        return 0 <= i < self.nx and 0 <= j < self.ny

    # --- obstacles
    def block_grid_box(self, i1, j1, i2, j2):
        i1, j1 = max(i1, 0), max(j1, 0)
        i2, j2 = min(i2, self.nx - 1), min(j2, self.ny - 1)
        if i1 <= i2 and j1 <= j2:
            self.blocked[i1:i2 + 1, j1:j2 + 1] = True

    def block_px_box(self, box, margin):
        """Block every grid point within `margin` px of a pixel box (texts, symbols)."""
        g = self.g
        self.block_grid_box(int(math.ceil((box[0] - margin) / g)), int(math.ceil((box[1] - margin) / g)),
                            int(math.floor((box[2] + margin) / g)), int(math.floor((box[3] + margin) / g)))

    def px_box_is_free(self, box, margin):
        g = self.g
        i1, j1 = int(math.ceil((box[0] - margin) / g)), int(math.ceil((box[1] - margin) / g))
        i2, j2 = int(math.floor((box[2] + margin) / g)), int(math.floor((box[3] + margin) / g))
        if i1 < 0 or j1 < 0 or i2 >= self.nx or j2 >= self.ny:
            return False
        sub = (slice(i1, i2 + 1), slice(j1, j2 + 1))
        if self.blocked[sub].any() or (self.owner[sub] != FREE).any():
            return False
        return not any(i1 <= i <= i2 and j1 <= j <= j2 for (i, j) in self.reserved)

    def px_box_wire_free(self, box, margin):
        """True if no wire or boundary grid point lies within `margin` px of the box (blocks ignored)."""
        g = self.g
        i1, j1 = int(math.ceil((box[0] - margin) / g)), int(math.ceil((box[1] - margin) / g))
        i2, j2 = int(math.floor((box[2] + margin) / g)), int(math.floor((box[3] + margin) / g))
        if i1 < 0 or j1 < 0 or i2 >= self.nx or j2 >= self.ny:
            return False
        return not (self.owner[i1:i2 + 1, j1:j2 + 1] != FREE).any()

    def reserve(self, p, net):
        self.reserved[p] = net
        self.blocked[p] = False

    def mark_boundary(self, i1, j1, i2, j2):
        for i in range(i1, i2 + 1):
            for j in (j1, j2):
                self._set_boundary(i, j, HORIZ)
        for j in range(j1, j2 + 1):
            for i in (i1, i2):
                self._set_boundary(i, j, VERT)
        for i, j in ((i1, j1), (i1, j2), (i2, j1), (i2, j2)):
            if self.inb(i, j):
                self.orient[i, j] = FIXED

    def _set_boundary(self, i, j, ori):
        if self.inb(i, j) and self.owner[i, j] == FREE:
            self.owner[i, j] = BOUNDARY
            self.orient[i, j] = ori


class Router:
    def __init__(self, grid, bend=4.0, cross=8.0, cross_boundary=1.0, adjacent=1.5, branch=2.0,
                 max_expand=250_000):
        self.G = grid
        self.c_bend, self.c_cross, self.c_bnd = bend, cross, cross_boundary
        self.c_adj, self.c_branch, self.max_expand = adjacent, branch, max_expand
        self.cells = {}        # net -> list of grid points the net occupies (incl. crossings)
        self.junctions = {}    # net -> list of grid points
        self.crossings = {}    # net -> list of grid points where it crosses another net
        self.routes = {}       # net -> list of polylines (grid points, collinear points dropped)
        self.full_paths = {}   # net -> list of full grid paths (for tree path extraction)
        self.arms = {}         # (net, point) -> set of directions the net's wire leaves the point
        self.stub_cells = set()

    def _passable(self, net, p, d, target):
        G = self.G
        i, j = p
        if not G.inb(i, j):
            return None
        r = G.reserved.get(p)
        if r is not None:
            return 0.0 if (r == net and p == target) else None
        if G.blocked[i, j]:
            return None
        own = G.owner[i, j]
        if own == FREE:
            pen = 0.0
            if self.c_adj:
                for q in ((i, j - 1), (i, j + 1)) if AXIS[d] == HORIZ else ((i - 1, j), (i + 1, j)):
                    if G.inb(*q) and G.owner[q] >= 0 and G.owner[q] != net and G.orient[q] == AXIS[d]:
                        pen += self.c_adj
            return pen
        if own == net:
            return None
        ori = G.orient[i, j]
        if ori == FIXED or ori == AXIS[d]:
            return None                     # bend/junction/crossing point, or parallel overlap
        return self.c_bnd if own == BOUNDARY else self.c_cross

    def search(self, net, sources, target, arrive):
        """sources: [(point, first_dir, init_cost)]; returns list of points from a source to target."""
        G = self.G
        tx, ty = target
        h = lambda p: abs(p[0] - tx) + abs(p[1] - ty)
        openq, best, came = [], {}, {}
        src_states = {(q, e) for q, e, _ in sources}
        for p, d, c0 in sources:
            s = (p, d)
            best[s] = c0
            came[s] = None
            heapq.heappush(openq, (c0 + h(p), c0, p, d))
        n = 0
        while openq:
            f, cst, p, d = heapq.heappop(openq)
            if cst > best.get((p, d), math.inf):
                continue
            if p == target and d == arrive:
                path, s = [], (p, d)
                while s is not None:
                    path.append(s[0])
                    s = came[s]
                return path[::-1]
            n += 1
            if n > self.max_expand:
                break
            own = G.owner[p] if G.inb(*p) else FREE
            at_crossing = own != FREE and own != net and (p, d) not in src_states
            for nd in DIR_LIST:
                if nd == REV[d] or (at_crossing and nd != d):
                    continue
                dx, dy = DIRS[nd]
                q = (p[0] + dx, p[1] + dy)
                pen = self._passable(net, q, nd, target)
                if pen is None:
                    continue
                nc = cst + 1.0 + pen + (self.c_bend if nd != d else 0.0)
                if nc < best.get((q, nd), math.inf):
                    best[(q, nd)] = nc
                    came[(q, nd)] = (p, d)
                    heapq.heappush(openq, (nc + h(q), nc, q, nd))
        return None

    def _add_arm(self, net, a, b):
        """Record that net's wire runs from grid point a to neighbour b (and back)."""
        d = next(k for k, v in DIRS.items() if v == (b[0] - a[0], b[1] - a[1]))
        self.arms.setdefault((net, a), set()).add(d)
        self.arms.setdefault((net, b), set()).add(REV[d])

    def commit(self, net, path, branch_from_tree):
        """Mark a found path as occupied by `net`."""
        G = self.G
        cells = self.cells.setdefault(net, [])
        for k, p in enumerate(path):
            if k > 0:
                self._add_arm(net, path[k - 1], p)
            own = G.owner[p]
            if k == 0:
                if branch_from_tree:
                    G.orient[p] = FIXED
                    self.junctions.setdefault(net, []).append(p)
                continue
            prev = path[k - 1]
            nxt = path[k + 1] if k + 1 < len(path) else None
            ori_in = HORIZ if prev[1] == p[1] else VERT
            ori_out = (HORIZ if nxt[1] == p[1] else VERT) if nxt else ori_in
            if own not in (FREE, net):      # crossing another net or a boundary
                G.orient[p] = FIXED
                if own >= 0:
                    self.crossings.setdefault(net, []).append(p)
                    self.crossings.setdefault(int(own), []).append(p)
            else:
                G.owner[p] = net
                G.orient[p] = ori_in if ori_in == ori_out else FIXED
                G.reserved.pop(p, None)
            cells.append(p)
        self.routes.setdefault(net, []).append(compress(path))
        self.full_paths.setdefault(net, []).append(list(path))

    def claim(self, net, points, axis):
        """Take ownership of a pin stub: points in order, leaving the terminal (straight, along `axis`)."""
        G = self.G
        for k, p in enumerate(points):
            G.reserved.pop(p, None)
            G.blocked[p] = False
            G.owner[p] = net
            G.orient[p] = axis
            self.cells.setdefault(net, []).append(p)
            if k > 0:
                self._add_arm(net, points[k - 1], p)
            self.stub_cells.add((net, p))

    def branch_sources(self, net, exclude):
        """Branch points: any own straight or bend point with exactly two arms (never a junction,
        crossing or pin stub). A branch leaves through one of the two free directions, giving a T."""
        G = self.G
        out = []
        for p in dict.fromkeys(self.cells.get(net, [])):
            if p in exclude or (net, p) in self.stub_cells or G.owner[p] != net:
                continue
            arms = self.arms.get((net, p), set())
            if len(arms) != 2:
                continue
            for d in ("E", "W", "N", "S"):
                if d not in arms:
                    out.append((p, d, self.c_branch))
        return out


def compress(path):
    """Drop collinear interior points."""
    if len(path) <= 2:
        return list(path)
    out = [path[0]]
    for a, b, c in zip(path, path[1:], path[2:]):
        if (b[0] - a[0], b[1] - a[1]) != (c[0] - b[0], c[1] - b[1]):
            out.append(b)
    out.append(path[-1])
    return out
