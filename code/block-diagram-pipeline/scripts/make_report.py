#!/usr/bin/env python3
"""Write the Part B results section (markdown) from the evaluation JSONs, so every number matches a run.

    python scripts/make_report.py --out ../../../report/partB_results.md
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
from bdp.eval.metrics import aggregate  # noqa: E402

DATA = HERE.parents[1] / "data" / "block_diagrams"


def agg(path):
    return json.loads(Path(path).read_text())["aggregate"]


def per(path):
    return json.loads(Path(path).read_text())["per_image"]


def f(x, d=3):
    return "—" if x is None else f"{x:.{d}f}"


def det_table(path):
    rep = json.loads(Path(path).read_text())["iou_0.5"]
    return {c: v["f1"] for c, v in rep.items()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--runs", default=str(HERE / "runs"))
    ap.add_argument("--yolo-tag", default="YOLO11s, synthetic-only training")
    a = ap.parse_args()
    R = Path(a.runs)
    L = []
    w = L.append

    o2, o2n = agg(R / "test_o2_v3/report.json") if (R / "test_o2_v3/report.json").exists() else agg(R / "test_o2/report.json"), \
        agg(R / "test_o2_nolayout/report.json")
    w("## Part B — Block-diagram understanding: results\n")
    w("All runs use the same frozen evaluator (`evaluate.py`). Blocks are matched to the reference by "
      "Hungarian assignment on IoU ≥ 0.5, ports by name then position, and edges are compared through "
      "that matching. Directed-edge F1 carries a bootstrap 95% CI over diagrams.\n")

    # ---------------- synthetic
    w("### Synthetic held-out set (300 diagrams, never used for tuning)\n")
    w("Stages 2–5 with oracle boxes and text (O2), which isolates wire tracing, direction resolution and graph "
      "construction:\n")
    w("| | with layout fallback | without |\n|---|---|---|")
    w(f"| directed-edge F1 | {f(o2['edges_directed']['f1'])} ({f(o2['edges_directed']['f1_ci95'][0])}–{f(o2['edges_directed']['f1_ci95'][1])}) "
      f"| {f(o2n['edges_directed']['f1'])} |")
    w(f"| undirected-edge F1 | {f(o2['edges_undirected']['f1'])} | {f(o2n['edges_undirected']['f1'])} |")
    w(f"| exact-graph rate | {f(o2['graph_exact_rate'])} | {f(o2n['graph_exact_rate'])} |")
    w(f"| feedback-loop recall | {f(o2['loop_recall'])} | {f(o2n['loop_recall'])} |\n")
    w("| direction decided by | edges | accuracy |\n|---|---|---|")
    for s, v in sorted(o2["direction_by_source"].items(), key=lambda kv: -kv[1]["n"]):
        w(f"| {s.replace('_', ' ')} | {v['n']} | {f(v['acc'])} |")
    w("")
    dc = det_table(R / "det_contour_heldout.json")
    dy_path = R / "det_yolo_heldout.json"
    dy = det_table(dy_path) if dy_path.exists() else det_table(R / "det_yolo_snapshot_heldout.json")
    tag = "final weights" if dy_path.exists() else "epoch-16 checkpoint"
    w(f"Stage-1 detection F1 at IoU ≥ 0.5 ({a.yolo_tag}, {tag}, vs. the training-free contour baseline):\n")
    w("| class | contour | YOLO |\n|---|---|---|")
    for c in dc:
        w(f"| {c} | {f(dc[c])} | {f(dy[c])} |")
    w("")
    w("Error attribution on the first 40 held-out diagrams (each row adds one real component):\n")
    w("| boxes / text | blocks F1 | ports F1 | undirected F1 | directed F1 | label acc. | exact graph |")
    w("|---|---|---|---|---|---|---|")
    for m, name in (("oracle", "GT / GT"), ("o1", "GT / OCR"), ("contour_gtext", "contour / GT"), ("contour", "contour / OCR")):
        p = R / "attr40" / m / "report.json"
        if p.exists():
            x = agg(p)
            w(f"| {name} | {f(x['blocks']['f1'])} | {f(x['ports']['f1'])} | {f(x['edges_undirected']['f1'])} | "
              f"{f(x['edges_directed']['f1'])} | {f(x['block_label_acc'])} | {f(x['graph_exact_rate'])} |")
    w("")

    # ---------------- real
    src = {s["image_id"]: s["source"] for s in json.loads((DATA / "test_common/sources.json").read_text())}
    w("### Common test set (18 real diagrams)\n")
    w("The set has 7 arXiv paper figures, 9 Wikimedia Commons diagrams and the 2 handout figures, with 134 blocks, "
      "200 edges and 12 feedback loops (see `annotation/TEST_SET.md`). The GT lists blocks, subsystems, "
      "ports, rails and edges but not every arrowhead, so the real-data oracle `gtblocks` uses GT block and subsystem "
      "boxes with detected arrowheads, dots and terminals.\n")
    w("**v1** is the pipeline frozen before any test result was seen. **v3** adds three generic fixes made after "
      "studying v1's errors on this set:\n"
      "- a port is created only if its wire also reaches a block;\n"
      "- text masking keeps straight wires that pass under a label;\n"
      "- blocks that face each other across a gap too short to survive masking are linked.\n\n"
      "On synthetic data v3 matches v1 (held-out O2 directed F1 "
      f"{f(o2['edges_directed']['f1'])}). Because the fixes were chosen while looking at this set, v3 test numbers are "
      "optimistic; v1 is the unbiased estimate.\n")
    w("| version | boxes | blocks F1 | ports F1 | undirected F1 | directed F1 (95% CI) | label acc. | exact graph |")
    w("|---|---|---|---|---|---|---|---|")
    for ver, d in (("v1", "test_common"), ("v3", "test_common_v3")):
        for m, name in (("gtblocks", "GT"), ("contour", "contour"), ("yolo", "YOLO (epoch-16 checkpoint)"),
                        ("hybrid", "YOLO (epoch 16) + contour"), ("yolo_final", "YOLO (final, 40 epochs)")):
            p = R / d / m / "report.json"
            if not p.exists():
                continue
            x = agg(p)
            ci = x["edges_directed"].get("f1_ci95", [None, None])
            w(f"| {ver} | {name} | {f(x['blocks']['f1'])} | {f(x['ports']['f1'])} | {f(x['edges_undirected']['f1'])} | "
              f"{f(x['edges_directed']['f1'])} ({f(ci[0], 2)}–{f(ci[1], 2)}) | {f(x['block_label_acc'])} | "
              f"{f(x['graph_exact_rate'])} |")
    w("")
    w("By source (v3, directed-edge F1):\n")
    w("| boxes | handout (2) | arXiv (7) | Commons (9) |\n|---|---|---|---|")
    for m, name in (("gtblocks", "GT"), ("yolo_final", "YOLO (final)"), ("yolo", "YOLO (epoch 16)"), ("contour", "contour")):
        p = R / "test_common_v3" / m / "report.json"
        if not p.exists():
            continue
        rs = per(p)
        cells = []
        for s in ("handout", "arxiv", "wikimedia_commons"):
            sub = [r for r in rs if src[r["image_id"]] == s]
            cells.append(f(aggregate(sub, n_boot=0)["edges_directed"]["f1"], 2))
        w(f"| {name} | " + " | ".join(cells) + " |")
    w("")
    g = agg(R / "test_common_v3/gtblocks/report.json")
    w("Direction accuracy on edges whose endpoints were found correctly (v3, GT boxes):\n")
    w("| GT evidence | edges | accuracy |\n|---|---|---|")
    for s, v in g["direction_by_gt_evidence"].items():
        w(f"| {s} | {v['n']} | {f(v['acc'])} |")
    w("")
    w("Edge error attribution (v3, GT boxes): missed edges " +
      ", ".join(f"{k.replace('_', ' ')} {v}" for k, v in sorted(g['fn_edge_errors'].items(), key=lambda kv: -kv[1])) +
      "; extra edges " +
      ", ".join(f"{k.replace('_', ' ')} {v}" for k, v in sorted(g['fp_edge_errors'].items(), key=lambda kv: -kv[1])) + ".\n")
    for name, d in (("GT", "spice_gt"), ("YOLO (epoch 16)", "spice_yolo"), ("YOLO (final)", "spice_yolo_final")):
        p = R / "test_common_v3" / d / "ngspice_check.json"
        if p.exists():
            v = json.loads(p.read_text())
            ok = sum(1 for x in v.values() if x["ok"])
            nonempty = sum(1 for x in v.values() if x["ok"] is not None)
            w(f"SPICE skeletons from {name} graphs: {ok}/{nonempty} non-empty decks parse and reach an operating point "
              f"in ngspice-41 with placeholder block models.")
    w("")
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
