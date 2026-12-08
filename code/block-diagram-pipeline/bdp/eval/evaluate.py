"""Score a directory of predicted graphs against ground truth.

    python evaluate.py --gt data/test_common/gt --pred runs/x/pred --out runs/x/report.json
"""
from __future__ import annotations

import argparse
from pathlib import Path

from ..common import load_json, save_json
from .metrics import aggregate, score


def empty_pred(gt):
    return {"image_id": gt["image_id"], "image_size": gt["image_size"], "blocks": [], "ports": [],
            "signal_edges": [], "power_rails": [], "subsystems": []}


def evaluate_dirs(gt_dir, pred_dir, pattern="*.json", only_predicted=False):
    results, missing = [], []
    for gp in sorted(Path(gt_dir).glob(pattern)):
        gt = load_json(gp)
        pp = Path(pred_dir) / gp.name
        if pp.exists():
            pred = load_json(pp)
        elif only_predicted:
            continue
        else:
            missing.append(gp.name)
            pred = empty_pred(gt)
        results.append(score(gt, pred))
    return results, missing


def markdown(agg):
    L = ["| metric | P | R | F1 |", "|---|---|---|---|"]
    for k in ("blocks", "ports", "subsystems", "rails", "edges_undirected", "edges_directed"):
        m = agg[k]
        ci = f" (95% CI {m['f1_ci95'][0]:.3f}–{m['f1_ci95'][1]:.3f})" if "f1_ci95" in m else ""
        L.append(f"| {k} | {m['precision']:.3f} | {m['recall']:.3f} | {m['f1']:.3f}{ci} |")
    L += ["", "| accuracy | value |", "|---|---|"]
    for k in ("shape_acc", "orientation_acc", "block_label_acc", "block_label_cer", "port_kind_acc", "parent_acc",
              "direction_acc", "graph_exact_rate", "topology_isomorphic_rate", "graph_edit_distance_norm",
              "loop_recall"):
        v = agg.get(k)
        L.append(f"| {k} | {'—' if v is None else f'{v:.3f}'} |")
    L += ["", "| direction source (pred) | n | correct | acc |", "|---|---|---|---|"]
    for s, v in sorted(agg["direction_by_source"].items()):
        L.append(f"| {s} | {v['n']} | {v['correct']} | {v['acc']:.3f} |")
    L += ["", "| GT direction evidence | n | correct | acc |", "|---|---|---|---|"]
    for s, v in sorted(agg["direction_by_gt_evidence"].items()):
        L.append(f"| {s} | {v['n']} | {v['correct']} | {v['acc']:.3f} |")
    L += ["", f"FN edge errors: {agg['fn_edge_errors']}", f"FP edge errors: {agg['fp_edge_errors']}"]
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--gt", required=True)
    ap.add_argument("--pred", required=True)
    ap.add_argument("--out", help="write per-image + aggregate JSON here")
    ap.add_argument("--md", help="write a markdown summary here")
    ap.add_argument("--only-predicted", action="store_true",
                    help="score only images that have a prediction (default: missing ones score as empty)")
    a = ap.parse_args(argv)
    results, missing = evaluate_dirs(a.gt, a.pred, only_predicted=a.only_predicted)
    agg = aggregate(results)
    agg["missing_predictions"] = missing
    if a.out:
        save_json({"aggregate": agg, "per_image": results}, a.out)
    md = markdown(agg)
    if a.md:
        Path(a.md).write_text(md + "\n")
    print(md)


if __name__ == "__main__":
    main()
