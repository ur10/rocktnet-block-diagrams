"""Stage 4: ports, rails and wire labels from deferred text; driver/sink resolution; hierarchy.

Direction evidence, strongest first (each edge records which one decided it):
  arrowhead        an arrowhead at a wire end marks that end as a sink;
  symbol           amplifier triangles: the apex side drives, the base and slanted sides are inputs;
  port_label       IN/OUT/"To ..."/"From ..." semantics of a port name;
  side_consistency a block side already known to be an input (or output) side gives that role to the
                   block's other unresolved ends on the same side;
  single_driver    a net has one driver: once it is known the other ends are sinks, and when every
                   end but one is a sink, the remaining end drives;
  layout           (optional) left-to-right flow: an end on a block's east side, else the left-most, drives.
"""
from __future__ import annotations

import math

from ..common import (EXPLICIT_SOURCES, ORIENT_TO_APEX_SIDE, OPPOSITE, canonical_port_name, center,
                      frac_inside, is_rail_name, normalize_text, point_box_dist,
                      port_kind_from_name, rail_canonical)
from .stage2_text import SIGNS

SOURCE_RANK = {s: i for i, s in enumerate(["arrowhead", "symbol", "port_label", "side_consistency",
                                           "single_driver", "layout"])}


def _h(b):
    return b[3] - b[1]


def bind_deferred(tr, deferred, ws):
    """Bind port/rail names to free ends and wire labels to nets. Returns unbound tokens."""
    free = [(net, e) for net in tr["nets"] for e in net["ends"] if e.get("kind") in ("dangling", "terminal")]
    toks = [t for t in deferred if normalize_text(t["text"]) not in SIGNS]
    cand = []
    for ti, t in enumerate(toks):
        th = max(_h(t["bbox"]), 4)
        for k, (net, e) in enumerate(free):
            q = e.get("tip", e["xy"])
            ref = e.get("terminal_bbox")
            d = point_box_dist(q, t["bbox"]) if ref is None else min(point_box_dist(q, t["bbox"]),
                                                                       _box_dist(ref, t["bbox"]))
            c = center(t["bbox"])
            along = (c[0] - q[0]) * e["dir"][0] + (c[1] - q[1]) * e["dir"][1]
            if d <= 0.6 * th + ws + 4 or (d <= 1.2 * th + ws + 8 and along > -0.5 * th):
                cand.append((d, ti, k))
    used_t, used_e = set(), set()
    for d, ti, k in sorted(cand):
        if ti in used_t or k in used_e:
            continue
        used_t.add(ti)
        used_e.add(k)
        net, e = free[k]
        t = toks[ti]
        e["text"] = normalize_text(t["text"])
        e["text_bbox"] = t["bbox"]
        t["role"] = "rail_name" if is_rail_name(t["text"]) else "port_name"
    # wire labels: nearest segment, roughly parallel and alongside the text
    rest = [t for i, t in enumerate(toks) if i not in used_t]
    unbound = []
    for t in rest:
        b = t["bbox"]
        th = max(_h(b), 4)
        best, bd = None, None
        for net in tr["nets"]:
            for seg in net["segments"]:
                for p, q in zip(seg, seg[1:]):
                    horiz = abs(p[1] - q[1]) <= abs(p[0] - q[0])
                    if horiz:
                        lo, hi = sorted((p[0], q[0]))
                        ov = max(0.0, min(hi, b[2]) - max(lo, b[0])) / max(b[2] - b[0], 1)
                        gap = min(abs(b[3] - p[1]), abs(b[1] - p[1]))
                    else:
                        lo, hi = sorted((p[1], q[1]))
                        ov = max(0.0, min(hi, b[3]) - max(lo, b[1])) / max(b[3] - b[1], 1)
                        gap = min(abs(b[0] - p[0]), abs(b[2] - p[0]))
                    if ov >= 0.5 and gap <= 0.8 * th + ws + 4 and (bd is None or gap < bd):
                        best, bd = net, gap
        if best is not None:
            best.setdefault("labels", []).append(t)
            t["role"] = "net_label"
        else:
            unbound.append(t)
    return unbound


def _box_dist(a, b):
    dx = max(b[0] - a[2], 0.0, a[0] - b[2])
    dy = max(b[1] - a[3], 0.0, a[1] - b[3])
    return math.hypot(dx, dy)


def resolve(tr, blocks, subsystems, deferred, use_layout=True):
    ws = tr["stroke_width"]
    unbound = bind_deferred(tr, deferred, ws)
    bmap = {b["id"]: b for b in blocks}
    flags = [{"type": "unbound_label", "text": t["text"], "xy": list(center(t["bbox"]))} for t in unbound
             if normalize_text(t["text"]) not in SIGNS]

    # ---- ports and rails from free ends
    ports, rails, used_ids = [], [], set(bmap)
    nets = tr["nets"]
    for net in nets:
        net["rail"] = None
        touches_block = any(e.get("kind") == "block" for e in net["ends"])
        for e in net["ends"]:
            if e.get("kind") not in ("dangling", "terminal"):
                continue
            if not touches_block and e.get("kind") == "dangling" and not (e.get("text") and is_rail_name(e["text"])):
                continue                                   # floating fragment (glyph strokes, annotations): no port
            txt = e.get("text")
            if txt and is_rail_name(txt):
                e["kind"] = "rail"
                net["rail"] = net["rail"] or txt
                continue
            if not txt and e["kind"] == "dangling":
                flags.append({"type": "dangling_wire", "net": net["id"], "xy": list(e.get("tip", e["xy"]))})
                continue                                   # unlabeled free end: flag it, don't invent a port
            name = canonical_port_name(txt) if txt else "PORT"
            pid, k = name, 2
            while pid in used_ids:
                pid, k = f"{name}_{k}", k + 1
            used_ids.add(pid)
            q = e.get("tip", e["xy"])
            box = e.get("terminal_bbox") or [q[0] - 4, q[1] - 4, q[0] + 4, q[1] + 4]
            ports.append({"id": pid, "label_raw": txt, "kind": "unknown", "bbox": [float(v) for v in box],
                          "terminal": "none" if e["kind"] == "dangling" else "circle",
                          "label_bbox": e.get("text_bbox"), "parent": None})
            e["kind"], e["node"] = "port", pid

    # ---- roles
    pmap = {p["id"]: p for p in ports}
    signs = [t for t in deferred if normalize_text(t["text"]) in SIGNS]
    for net in nets:
        for e in net["ends"]:
            e["role"], e["src"] = None, None
            if e.get("kind") not in ("block", "port"):
                continue
            if e.get("arrowhead") is not None:
                e["role"], e["src"] = "sink", "arrowhead"
            elif e["kind"] == "block" and bmap[e["node"]]["shape"] == "triangle" and bmap[e["node"]].get("orientation"):
                apex = ORIENT_TO_APEX_SIDE[bmap[e["node"]]["orientation"]]
                e["role"], e["src"] = ("driver" if e["side"] == apex else "sink"), "symbol"
            elif e["kind"] == "block" and bmap[e["node"]]["shape"] == "circle" and any(
                    point_box_dist(e["xy"], t["bbox"]) <= 1.5 * _h(t["bbox"]) + ws + 4 for t in signs):
                e["role"], e["src"] = "sink", "symbol"          # '+' / '-' marks a summing-node input
            elif e["kind"] == "port":
                k = port_kind_from_name(pmap[e["node"]]["label_raw"] or "")
                if k:
                    e["role"], e["src"] = ("driver" if k == "input" else "sink"), "port_label"
    signal_nets = [n for n in nets if not n["rail"]]
    _propagate(signal_nets)
    if use_layout:
        _layout_fill(signal_nets, bmap)

    # ---- edges
    edges = []
    for net in signal_nets:
        ends = [e for e in net["ends"] if e.get("kind") in ("block", "port")]
        drivers = [e for e in ends if e["role"] == "driver"]
        sinks = [e for e in ends if e["role"] == "sink"]
        unresolved = [e for e in ends if e["role"] is None]
        label = " ".join(normalize_text(t["text"]) for t in net.get("labels", [])) or None
        status = "resolved"
        if len(drivers) != 1:
            flags.append({"type": "no_driver" if not drivers else "multi_driver", "net": net["id"],
                          "xy": list(ends[0]["xy"]) if ends else None})
            status = "ambiguous"
        if unresolved:
            # keep the connection, direction unknown: from the left-most end
            pool = drivers or sorted(unresolved, key=lambda e: e["xy"][0])[:1]
            for d in pool:
                for e in unresolved:
                    if e is not d:
                        edges.append(_edge(net, d, e, "unresolved", "ambiguous", label))
        for d in drivers:
            for s in sinks:
                if d["node"] == s["node"] and len(ends) > 2:
                    continue
                src = _edge_source(d, s)
                edges.append(_edge(net, d, s, src, status, label))
    for k, e in enumerate(edges, 1):
        e["id"] = f"E{k}"

    # ---- port kinds from resolved roles
    for net in signal_nets:
        for e in net["ends"]:
            if e.get("kind") == "port" and e["role"]:
                pmap[e["node"]]["kind"] = "input" if e["role"] == "driver" else "output"

    # ---- rails
    for net in nets:
        if not net["rail"]:
            continue
        attached = sorted({e["node"] for e in net["ends"] if e.get("kind") == "block"})
        for e in net["ends"]:
            if e.get("kind") == "rail":
                rails.append({"name": rail_canonical(e["text"]), "label_raw": e["text"], "attached_to": attached,
                              "bbox": e.get("text_bbox")})

    # ---- hierarchy
    for b in blocks:
        best = None
        for s in subsystems:
            if frac_inside(b["bbox"], s["bbox"]) >= 0.9:
                if best is None or _area(s["bbox"]) < _area(best["bbox"]):
                    best = s
        b["parent"] = best["id"] if best else None
    for s in subsystems:
        best = None
        for o in subsystems:
            if o is not s and frac_inside(s["bbox"], o["bbox"]) >= 0.95 and (best is None or _area(o["bbox"]) < _area(best["bbox"])):
                best = o
        s["parent"] = best["id"] if best else None
    return {"ports": ports, "power_rails": rails, "signal_edges": edges, "flags": flags}


def _single_driver(nets):
    changed = False
    for net in nets:
        ends = [e for e in net["ends"] if e.get("kind") in ("block", "port")]
        drivers = [e for e in ends if e["role"] == "driver"]
        unknown = [e for e in ends if e["role"] is None]
        if drivers and unknown:
            for e in unknown:
                e["role"], e["src"] = "sink", "single_driver"
            changed = True
        elif not drivers and len(unknown) == 1 and len(ends) >= 2:
            unknown[0]["role"], unknown[0]["src"] = "driver", "single_driver"
            changed = True
    return changed


def _side_consistency(nets):
    """One round: an unresolved end on a block side whose resolved ends all share one role takes that
    role, unless that would leave its net without a driver. Weaker than the single-driver rule."""
    side_role = {}
    for net in nets:
        for e in net["ends"]:
            if e.get("kind") == "block" and e["role"]:
                side_role.setdefault((e["node"], e["side"]), set()).add(e["role"])
    for net in nets:
        ends = [e for e in net["ends"] if e.get("kind") in ("block", "port")]
        for e in ends:
            if e["role"] is not None or e.get("kind") != "block":
                continue
            r = side_role.get((e["node"], e["side"]))
            if not r or len(r) != 1:
                continue
            role = next(iter(r))
            if role == "sink" and not any(x["role"] in ("driver", None) for x in ends if x is not e):
                continue
            e["role"], e["src"] = role, "side_consistency"
            return True
    return False


def _propagate(nets):
    while True:
        while _single_driver(nets):
            pass
        if not _side_consistency(nets):
            return


# side priors for "this end drives its net" (left-to-right drawing convention)
_SIDE_PRIOR = {"rect": {"E": 2.0, "W": 0.5, "N": -1.0, "S": -1.0},
               "circle": {"E": 2.0, "W": 0.5, "N": -3.0, "S": -3.0},
               "triangle": {"E": 0.0, "W": 0.0, "N": -3.0, "S": -3.0},
               "component": {"E": 0.0, "W": 0.0, "N": 0.0, "S": 0.0}}


def _driver_score(e, ends, bmap, known_sides):
    if e.get("kind") == "port":
        xs = [x.get("tip", x["xy"])[0] for x in ends]
        x = e.get("tip", e["xy"])[0]
        return 1.0 if x <= min(xs) else (-1.0 if x >= max(xs) else 0.0)
    b = bmap[e["node"]]
    s = _SIDE_PRIOR.get(b["shape"], _SIDE_PRIOR["rect"]).get(e["side"], 0.0)
    for side, role in known_sides.get(e["node"], ()):   # flow consistency through the block
        if role == "driver":
            s += 3.0 if side == e["side"] else (-3.0 if side == OPPOSITE[e["side"]] else 0.0)
        else:
            s += -3.0 if side == e["side"] else (2.0 if side == OPPOSITE[e["side"]] else 0.0)
    xs = [x.get("tip", x["xy"])[0] for x in ends]
    if e.get("tip", e["xy"])[0] <= min(xs):
        s += 0.3
    return s


def _layout_fill(nets, bmap):
    """Greedy convention-based completion: repeatedly take the unresolved net whose best driver
    candidate wins by the largest margin, assign it, and re-run the single-driver rule."""
    while True:
        known = {}
        for net in nets:
            for e in net["ends"]:
                if e.get("kind") == "block" and e["role"]:
                    known.setdefault(e["node"], set()).add((e["side"], e["role"]))
        best = None
        for net in nets:
            ends = [e for e in net["ends"] if e.get("kind") in ("block", "port")]
            unknown = [e for e in ends if e["role"] is None]
            if not unknown or len(ends) < 2:
                continue
            if any(e["role"] == "driver" for e in ends):
                continue
            sc = sorted(((_driver_score(e, ends, bmap, known), k) for k, e in enumerate(unknown)), reverse=True)
            margin = sc[0][0] - (sc[1][0] if len(sc) > 1 else -10.0)
            if best is None or margin > best[0]:
                best = (margin, unknown[sc[0][1]], unknown)
        if best is None:
            break
        _, drv, unknown = best
        drv["role"], drv["src"] = "driver", "layout"
        for e in unknown:
            if e["role"] is None:
                e["role"], e["src"] = "sink", "layout"
        _propagate(nets)
    for net in nets:                                   # nets that already had a driver
        for e in net["ends"]:
            if e.get("kind") in ("block", "port") and e["role"] is None:
                e["role"], e["src"] = "sink", "layout"


def _area(b):
    return (b[2] - b[0]) * (b[3] - b[1])


def _edge_source(d, s):
    for e in (s, d):
        if e["src"] in EXPLICIT_SOURCES:
            return e["src"]
    return min((d["src"], s["src"]), key=lambda x: SOURCE_RANK.get(x, 99))


def _edge(net, d, s, src, status, label):
    a = d.get("tip", d["xy"])
    b = s.get("tip", s["xy"])
    return {"id": "", "from": d["node"], "to": s["node"], "net": net["id"], "label": label,
            "direction_source": src, "status": status, "polyline": [list(a), list(b)]}
