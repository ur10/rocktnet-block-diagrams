#!/usr/bin/env python3
"""Stage-1 evaluation: per-class P/R/F1 of a detector against ground-truth boxes.

    python eval_detections.py --gt DATA/gt --images DATA/images --detector contour [--iou 0.5 0.3]
    python eval_detections.py --gt DATA/gt --images DATA/images --detector yolo --weights best.pt
The contour detector is given ground-truth text boxes (to exclude glyphs), so this isolates detection.
"""
import argparse
from pathlib import Path

from PIL import Image

from bdp.common import DET_CLASSES, load_json, save_json
from bdp.eval.detection import aggregate_detections, score_detections
from bdp.pipeline.inputs import detections_from_gt, to_gray, tokens_from_gt
from bdp.pipeline.stage1_contour import detect as contour_detect


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--gt", required=True)
    ap.add_argument("--images", required=True)
    ap.add_argument("--detector", choices=["contour", "yolo"], default="contour")
    ap.add_argument("--weights")
    ap.add_argument("--device", default=None)
    ap.add_argument("--iou", type=float, nargs="+", default=[0.5, 0.3])
    ap.add_argument("--out")
    a = ap.parse_args()
    yolo = None
    if a.detector == "yolo":
        from bdp.pipeline.stage1_yolo import YoloDetector
        yolo = YoloDetector(a.weights, device=a.device)
    pairs = []
    for p in sorted(Path(a.gt).glob("*.json")):
        gt = load_json(p)
        img = Image.open(Path(a.images) / f"{gt['image_id']}.png").convert("RGB")
        pred = contour_detect(to_gray(img), tokens_from_gt(gt)) if yolo is None else yolo.detect(img)
        pairs.append((detections_from_gt(gt), pred))
    report = {}
    for thr in a.iou:
        agg = aggregate_detections([score_detections(g, d, thr) for g, d in pairs])
        report[f"iou_{thr}"] = agg
        print(f"IoU >= {thr}  ({len(pairs)} images)")
        print("| class | P | R | F1 | TP | FP | FN |\n|---|---|---|---|---|---|---|")
        for c in DET_CLASSES:
            v = agg[c]
            print(f"| {c} | {v['precision']:.3f} | {v['recall']:.3f} | {v['f1']:.3f} | {v['tp']} | {v['fp']} | {v['fn']} |")
    if a.out:
        save_json(report, a.out)


if __name__ == "__main__":
    main()
