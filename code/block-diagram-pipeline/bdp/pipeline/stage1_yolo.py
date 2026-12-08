"""Stage 1: YOLO detector for block-diagram primitives (classes = bdp.common.DET_CLASSES).

Large figures are run in overlapping tiles as well as whole, then merged with class-wise NMS, so small
arrowheads and junction dots are seen at full resolution.
"""
from __future__ import annotations

import numpy as np

from ..common import DET_CLASSES, iou


def _nms(dets, thr=0.5):
    out = []
    for c in DET_CLASSES:
        cand = sorted((d for d in dets if d["cls"] == c), key=lambda d: -d["conf"])
        keep = []
        for d in cand:
            if all(iou(d["bbox"], k["bbox"]) < thr for k in keep):
                keep.append(d)
        out += keep
    return out


class YoloDetector:
    def __init__(self, weights, imgsz=1024, conf=0.25, device=None, tile=1024, overlap=0.2):
        from ultralytics import YOLO
        self.model = YOLO(weights)
        self.imgsz, self.conf, self.device = imgsz, conf, device
        self.tile, self.overlap = tile, overlap
        names = self.model.names
        self.map = {int(k): v for k, v in (names.items() if isinstance(names, dict) else enumerate(names))}

    def _run(self, arr, ox=0, oy=0):
        r = self.model.predict(arr, imgsz=self.imgsz, conf=self.conf, device=self.device, verbose=False)[0]
        out = []
        for (x1, y1, x2, y2), c, s in zip(r.boxes.xyxy.tolist(), r.boxes.cls.tolist(), r.boxes.conf.tolist()):
            out.append({"cls": self.map[int(c)], "bbox": [x1 + ox, y1 + oy, x2 + ox, y2 + oy], "conf": float(s)})
        return out

    def detect(self, img):
        arr = np.asarray(img.convert("RGB"))[:, :, ::-1]            # ultralytics expects BGR arrays
        H, W = arr.shape[:2]
        dets = self._run(arr)
        if max(H, W) > 1.5 * self.tile:
            step = int(self.tile * (1 - self.overlap))
            for y in range(0, max(H - self.tile, 0) + 1, step):
                for x in range(0, max(W - self.tile, 0) + 1, step):
                    tile = arr[y:y + self.tile, x:x + self.tile]
                    small = [d for d in self._run(tile, x, y) if d["cls"] in ("arrowhead", "junction_dot", "port_terminal")]
                    dets += small
        return _nms(dets)
