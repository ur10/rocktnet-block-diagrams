"""Stage-1 detection scoring: per-class precision/recall/F1 at an IoU threshold (Hungarian matching)."""
from __future__ import annotations

import numpy as np

from ..common import DET_CLASSES, iou
from .metrics import hungarian, prf


def score_detections(gt_dets, pred_dets, thr=0.5, classes=DET_CLASSES):
    out = {}
    for c in classes:
        g = [d for d in gt_dets if d["cls"] == c]
        p = [d for d in pred_dets if d["cls"] == c]
        if g and p:
            M = np.array([[iou(a["bbox"], b["bbox"]) for b in p] for a in g])
            tp = len(hungarian(1 - M, lambda i, j: M[i, j] >= thr))
        else:
            tp = 0
        out[c] = prf(tp, len(p) - tp, len(g) - tp)
    return out


def aggregate_detections(results):
    agg = {}
    for c in DET_CLASSES:
        tp = sum(r[c]["tp"] for r in results)
        fp = sum(r[c]["fp"] for r in results)
        fn = sum(r[c]["fn"] for r in results)
        agg[c] = prf(tp, fp, fn)
    return agg
