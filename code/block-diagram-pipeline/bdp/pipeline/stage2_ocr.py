"""Stage 2a: OCR tokens (EasyOCR, as RoCktNet uses), normalized with a small domain lexicon.

Each token is one text line: {"text", "bbox", "conf"}. The image is magnified before recognition
because subscripts in block diagrams are only a few pixels tall.
"""
from __future__ import annotations

import re

import numpy as np

from ..common import normalize_text

_READER = {}

# OCR confusions common in circuit block diagrams (the default English model has no Greek glyphs)
_FIXES = [
    (re.compile(r"^[EZ2]$"), "Σ"),                  # lone summing-node glyph
    (re.compile(r"^[EZ]-?[A4]\b"), "ΣΔ"),
    (re.compile(r"^\+N$|^:N$|^-N$"), "÷N"),
    (re.compile(r"(?<=\w)\s+(?=\d+\]$)"), ""),
]


def get_reader(gpu=False):
    if gpu not in _READER:
        import easyocr
        _READER[gpu] = easyocr.Reader(["en"], gpu=gpu, verbose=False)
    return _READER[gpu]


def clean(text):
    t = normalize_text(text)
    for pat, rep in _FIXES:
        t = pat.sub(rep, t)
    return t


def ocr_tokens(img, gpu=False, min_conf=0.2, mag_ratio=2.0):
    reader = get_reader(gpu)
    arr = np.asarray(img.convert("RGB"))
    out = []
    for pts, text, conf in reader.readtext(arr, mag_ratio=mag_ratio, text_threshold=0.6, low_text=0.3,
                                           width_ths=0.5, paragraph=False):
        if conf < min_conf or not text.strip():
            continue
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        out.append({"text": clean(text), "raw": text, "bbox": [float(min(xs)), float(min(ys)), float(max(xs)), float(max(ys))],
                    "conf": float(conf)})
    return out
