#!/usr/bin/env python3
"""Train the Stage-1 YOLO detector on synthetic (and optionally real) block diagrams.

Each dataset dir must contain images/ and labels/ (YOLO txt), as written by make_synth.py
(and by annotation/ls_to_gt.py for real diagrams). The common test set is never used here.

    python train_yolo.py --train data/synth_train --val data/synth_val --model yolo11s.pt \\
        --imgsz 1024 --epochs 80 --batch 16 --device 0 --name synth_v1
    # fine-tune on real diagrams
    python train_yolo.py --train data/real_train --val data/real_val --model runs/detect/synth_v1/weights/best.pt \\
        --epochs 40 --name real_ft
"""
import argparse
from pathlib import Path

from bdp.common import DET_CLASSES


def write_yaml(train, val, out):
    lines = ["train:"] + [f"  - {Path(t).resolve() / 'images'}" for t in train]
    lines += ["val:"] + [f"  - {Path(v).resolve() / 'images'}" for v in val]
    lines += ["names:"] + [f"  {i}: {c}" for i, c in enumerate(DET_CLASSES)]
    Path(out).write_text("\n".join(lines) + "\n")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--train", nargs="+", required=True)
    ap.add_argument("--val", nargs="+", required=True)
    ap.add_argument("--model", default="yolo11s.pt", help="pretrained checkpoint or model yaml")
    ap.add_argument("--imgsz", type=int, default=1024)
    ap.add_argument("--epochs", type=int, default=80)
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--device", default=None, help="0, 0,1, cpu, mps")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--name", default="bd_detector")
    ap.add_argument("--project", default="runs/detect")
    ap.add_argument("--fraction", type=float, default=1.0, help="use a fraction of the training set")
    a = ap.parse_args()
    from ultralytics import YOLO
    data = write_yaml(a.train, a.val, Path(a.project).parent / f"{a.name}_data.yaml"
                      if Path(a.project).parent.exists() else f"{a.name}_data.yaml")
    model = YOLO(a.model)
    model.train(data=str(data), imgsz=a.imgsz, epochs=a.epochs, batch=a.batch, device=a.device, workers=a.workers,
                name=a.name, project=a.project, fraction=a.fraction,
                # diagrams: no colour jitter beyond mild, flips are fine (no direction in any class),
                # mosaic off near the end so full-diagram context is learned
                hsv_h=0.0, hsv_s=0.2, hsv_v=0.2, degrees=0.0, translate=0.05, scale=0.3, shear=0.0,
                perspective=0.0, fliplr=0.5, flipud=0.2, mosaic=0.5, close_mosaic=10, mixup=0.0,
                rect=False, cache=False, plots=True)
    metrics = model.val(data=str(data), imgsz=a.imgsz, device=a.device)
    print(metrics.results_dict)


if __name__ == "__main__":
    main()
