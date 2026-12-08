"""Per-diagram scoring of a predicted graph against ground truth.

Matching: blocks by Hungarian assignment on 1-IoU (accept IoU >= iou_thr, shape-agnostic); ports by
normalized name, then by position; subsystems by IoU. Edges are compared through the node matching as
multisets, so parallel edges (differential pairs, fan-out to the same block twice) count separately.
"""
from __future__ import annotations

import math
from collections import Counter

import networkx as nx
import numpy as np
from scipy.optimize import linear_sum_assignment

from ..common import cer, center, iou, rail_canonical, text_key


def prf(tp, fp, fn):
    p = tp / (tp + fp) if tp + fp else (1.0 if fn == 0 else 0.0)
    r = tp / (tp + fn) if tp + fn else 1.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return {"tp": tp, "fp": fp, "fn": fn, "precision": round(p, 4), "recall": round(r, 4), "f1": round(f, 4)}


def hungarian(cost, accept):
    """Min-cost assignment; returns [(i, j)] with accept(i, j) true."""
    if cost.size == 0:
        return []
    rows, cols = linear_sum_assignment(cost)
    return [(i, j) for i, j in zip(rows, cols) if accept(i, j)]


def match_boxes(gt_items, pred_items, thr):
    if not gt_items or not pred_items:
        return []
    M = np.array([[iou(g["bbox"], p["bbox"]) for p in pred_items] for g in gt_items])
    return hungarian(1.0 - M, lambda i, j: M[i, j] >= thr)


def match_ports(gt_ports, pred_ports, diag):
    pairs, used_g, used_p = [], set(), set()
    for i, g in enumerate(gt_ports):          # 1) by normalized name
        for j, p in enumerate(pred_ports):
            if j in used_p:
                continue
            names_p = {text_key(p["id"]), text_key(p.get("label_raw") or "")}
            if text_key(g["id"]) in names_p or text_key(g.get("label_raw") or "") in names_p:
                pairs.append((i, j))
                used_g.add(i)
                used_p.add(j)
                break
    gi = [i for i in range(len(gt_ports)) if i not in used_g and gt_ports[i].get("bbox")]
    pj = [j for j in range(len(pred_ports)) if j not in used_p and pred_ports[j].get("bbox")]
    if gi and pj:                              # 2) by position
        D = np.array([[math.dist(center(gt_ports[i]["bbox"]), center(pred_ports[j]["bbox"])) for j in pj] for i in gi])
        lim = 0.03 * diag
        for a, b in hungarian(D, lambda a, b: D[a, b] <= lim):
            pairs.append((gi[a], pj[b]))
    return pairs


def _edge_list(doc, mapping=None, prefix="pred:"):
    out = []
    for e in doc.get("signal_edges", []):
        u, v = e["from"], e["to"]
        if mapping is not None:
            u, v = mapping.get(u, prefix + u), mapping.get(v, prefix + v)
        out.append((u, v, e))
    return out


def score(gt, pred, iou_thr=0.5):
    W, H = gt["image_size"]
    diag = math.hypot(W, H)
    res = {"image_id": gt["image_id"]}

    # --- nodes
    gb, pb = gt.get("blocks", []), pred.get("blocks", [])
    bpairs = match_boxes(gb, pb, iou_thr)
    gp, pp = gt.get("ports", []), pred.get("ports", [])
    ppairs = match_ports(gp, pp, diag)
    p2g = {pb[j]["id"]: gb[i]["id"] for i, j in bpairs}
    p2g.update({pp[j]["id"]: gp[i]["id"] for i, j in ppairs})
    res["blocks"] = prf(len(bpairs), len(pb) - len(bpairs), len(gb) - len(bpairs))
    res["ports"] = prf(len(ppairs), len(pp) - len(ppairs), len(gp) - len(ppairs))
    res["shape_acc"] = _acc([gb[i]["shape"] == pb[j]["shape"] for i, j in bpairs])
    res["orientation_acc"] = _acc([gb[i].get("orientation") == pb[j].get("orientation")
                                   for i, j in bpairs if gb[i]["shape"] == "triangle"])
    res["port_kind_acc"] = _acc([gp[i]["kind"] == pp[j]["kind"] for i, j in ppairs])

    # --- labels (matched blocks with a GT label)
    lab_ok, lab_cer = [], []
    for i, j in bpairs:
        if gb[i].get("label"):
            pl = pb[j].get("label") or ""
            lab_ok.append(text_key(pl) == text_key(gb[i]["label"]))
            lab_cer.append(cer(pl, gb[i]["label"]))
    res["block_label_acc"] = _acc(lab_ok)
    res["block_label_cer"] = round(float(np.mean(lab_cer)), 4) if lab_cer else None
    res["n_block_labels"] = len(lab_ok)

    # --- subsystems + hierarchy
    gs, ps = gt.get("subsystems", []), pred.get("subsystems", [])
    spairs = match_boxes(gs, ps, iou_thr)
    res["subsystems"] = prf(len(spairs), len(ps) - len(spairs), len(gs) - len(spairs))
    sp2g = {ps[j]["id"]: gs[i]["id"] for i, j in spairs}
    res["parent_acc"] = _acc([(gb[i].get("parent") or None) == (sp2g.get(pb[j].get("parent")) if pb[j].get("parent") else None)
                              for i, j in bpairs])

    # --- rails
    gr = Counter(rail_canonical(r["name"]) for r in gt.get("power_rails", []))
    pr = Counter(rail_canonical(r["name"]) for r in pred.get("power_rails", []))
    tp = sum((gr & pr).values())
    res["rails"] = prf(tp, sum(pr.values()) - tp, sum(gr.values()) - tp)

    # --- edges
    ge = _edge_list(gt)
    pe = _edge_list(pred, p2g)
    cg, cp = Counter((u, v) for u, v, _ in ge), Counter((u, v) for u, v, _ in pe)
    tp_d = sum((cg & cp).values())
    res["edges_directed"] = prf(tp_d, len(pe) - tp_d, len(ge) - tp_d)
    und = lambda u, v: tuple(sorted((u, v)))
    ug, up = Counter(und(u, v) for u, v, _ in ge), Counter(und(u, v) for u, v, _ in pe)
    tp_u = sum((ug & up).values())
    res["edges_undirected"] = prf(tp_u, len(pe) - tp_u, len(ge) - tp_u)

    # per-edge assignment for direction breakdown and error attribution
    free_g = list(range(len(ge)))
    assigned = {}                                   # pred index -> gt index
    for want_same in (True, False):
        for k, (u, v, e) in enumerate(pe):
            if k in assigned:
                continue
            for gi in free_g:
                gu, gv, _ = ge[gi]
                if (want_same and (gu, gv) == (u, v)) or (not want_same and (gu, gv) == (v, u)):
                    assigned[k] = gi
                    free_g.remove(gi)
                    break
    by_src, by_ev = {}, {}
    for k, gi in assigned.items():
        u, v, e = pe[k]
        gu, gv, ge_ = ge[gi]
        ok = (gu, gv) == (u, v)
        src = e.get("direction_source", "unknown")
        by_src.setdefault(src, []).append(ok)
        by_ev.setdefault(ge_.get("direction_evidence", "unknown"), []).append(ok)
    res["direction_acc"] = _acc([ok for v in by_src.values() for ok in v])
    res["direction_by_source"] = {s: {"n": len(v), "correct": int(sum(v))} for s, v in by_src.items()}
    res["direction_by_gt_evidence"] = {s: {"n": len(v), "correct": int(sum(v))} for s, v in by_ev.items()}
    res["pred_edges_by_source"] = dict(Counter(e.get("direction_source", "unknown") for _, _, e in pe))
    res["ambiguous_pred_edges"] = sum(e.get("status") == "ambiguous" for _, _, e in pe)

    # error attribution
    matched_gt_nodes = set(p2g.values())
    fn_err, fp_err = Counter(), Counter()
    gt_left = Counter(cg)
    for key in cp:
        gt_left[key] -= min(cg[key], cp[key])
    pred_left = Counter(cp)
    for key in cg:
        pred_left[key] -= min(cg[key], cp[key])
    for (u, v), n in gt_left.items():
        for _ in range(max(n, 0)):
            if u not in matched_gt_nodes or v not in matched_gt_nodes:
                fn_err["detection"] += 1
            elif pred_left.get((v, u), 0) > 0:
                fn_err["direction"] += 1
            elif any(pred_left.get(k, 0) > 0 and ((k[0] == u) != (k[1] == v)) for k in pred_left):
                fn_err["port_association"] += 1
            else:
                fn_err["path_tracing"] += 1
    for (u, v), n in pred_left.items():
        for _ in range(max(n, 0)):
            if str(u).startswith("pred:") or str(v).startswith("pred:"):
                fp_err["spurious_node"] += 1
            elif gt_left.get((v, u), 0) > 0:
                fp_err["direction"] += 1
            elif any(gt_left.get(k, 0) > 0 and ((k[0] == u) != (k[1] == v)) for k in gt_left):
                fp_err["port_association"] += 1
            else:
                fp_err["spurious_edge"] += 1
    res["fn_edge_errors"] = dict(fn_err)
    res["fp_edge_errors"] = dict(fp_err)

    # --- graph-level
    n_gt_nodes = len(gb) + len(gp)
    n_fp_nodes = (len(pb) - len(bpairs)) + (len(pp) - len(ppairs))
    n_fn_nodes = n_gt_nodes - len(bpairs) - len(ppairs)
    res["graph_exact"] = bool(n_fp_nodes == 0 and n_fn_nodes == 0 and cg == cp)
    ged = n_fp_nodes + n_fn_nodes + (len(pe) - tp_d) + (len(ge) - tp_d)
    res["graph_edit_distance"] = ged
    res["graph_edit_distance_norm"] = round(ged / max(n_gt_nodes + len(ge), 1), 4)
    Gg, Gp = nx.MultiDiGraph(), nx.MultiDiGraph()
    Gg.add_nodes_from([b["id"] for b in gb] + [p["id"] for p in gp])
    Gg.add_edges_from((u, v) for u, v, _ in ge)
    Gp.add_nodes_from([b["id"] for b in pb] + [p["id"] for p in pp])
    Gp.add_edges_from((e["from"], e["to"]) for e in pred.get("signal_edges", []))
    res["topology_isomorphic"] = bool(len(Gg) == len(Gp) and Gg.number_of_edges() == Gp.number_of_edges()
                                      and nx.is_isomorphic(Gg, Gp))
    # feedback-loop recall: GT loop recovered if all its nodes are in one predicted SCC
    Gm = nx.DiGraph()
    Gm.add_edges_from((u, v) for u, v, _ in pe)
    sccs = [set(c) for c in nx.strongly_connected_components(Gm) if len(c) > 1]
    loops = gt.get("feedback_loops", [])
    res["loops"] = {"n": len(loops), "recovered": sum(any(set(l) <= c for c in sccs) for l in loops)}
    return res


def _acc(xs):
    return round(sum(xs) / len(xs), 4) if xs else None


def aggregate(results, n_boot=1000, seed=0):
    """Micro-averaged P/R/F1 (summed counts), macro means, bootstrap 95% CI of directed-edge F1."""
    out = {"n_images": len(results)}
    for key in ("blocks", "ports", "subsystems", "rails", "edges_directed", "edges_undirected"):
        tp = sum(r[key]["tp"] for r in results)
        fp = sum(r[key]["fp"] for r in results)
        fn = sum(r[key]["fn"] for r in results)
        out[key] = prf(tp, fp, fn)
        out[key]["macro_f1"] = round(float(np.mean([r[key]["f1"] for r in results])), 4) if results else None
    for key in ("shape_acc", "orientation_acc", "port_kind_acc", "block_label_acc", "parent_acc", "direction_acc"):
        vals = [r[key] for r in results if r.get(key) is not None]
        out[key] = round(float(np.mean(vals)), 4) if vals else None
    cers = [r["block_label_cer"] for r in results if r.get("block_label_cer") is not None]
    out["block_label_cer"] = round(float(np.mean(cers)), 4) if cers else None
    for key in ("direction_by_source", "direction_by_gt_evidence"):
        agg = {}
        for r in results:
            for s, v in r[key].items():
                a = agg.setdefault(s, {"n": 0, "correct": 0})
                a["n"] += v["n"]
                a["correct"] += v["correct"]
        for s, a in agg.items():
            a["acc"] = round(a["correct"] / a["n"], 4) if a["n"] else None
        out[key] = agg
    out["pred_edges_by_source"] = dict(sum((Counter(r["pred_edges_by_source"]) for r in results), Counter()))
    out["fn_edge_errors"] = dict(sum((Counter(r["fn_edge_errors"]) for r in results), Counter()))
    out["fp_edge_errors"] = dict(sum((Counter(r["fp_edge_errors"]) for r in results), Counter()))
    out["graph_exact_rate"] = round(float(np.mean([r["graph_exact"] for r in results])), 4) if results else None
    out["topology_isomorphic_rate"] = round(float(np.mean([r["topology_isomorphic"] for r in results])), 4) if results else None
    out["graph_edit_distance_norm"] = round(float(np.mean([r["graph_edit_distance_norm"] for r in results])), 4) if results else None
    n_l = sum(r["loops"]["n"] for r in results)
    out["loop_recall"] = round(sum(r["loops"]["recovered"] for r in results) / n_l, 4) if n_l else None
    if results and n_boot:
        rng = np.random.default_rng(seed)
        f1s = []
        for _ in range(n_boot):
            idx = rng.integers(0, len(results), len(results))
            tp = sum(results[i]["edges_directed"]["tp"] for i in idx)
            fp = sum(results[i]["edges_directed"]["fp"] for i in idx)
            fn = sum(results[i]["edges_directed"]["fn"] for i in idx)
            f1s.append(prf(tp, fp, fn)["f1"])
        out["edges_directed"]["f1_ci95"] = [round(float(np.percentile(f1s, 2.5)), 4),
                                            round(float(np.percentile(f1s, 97.5)), 4)]
    return out
