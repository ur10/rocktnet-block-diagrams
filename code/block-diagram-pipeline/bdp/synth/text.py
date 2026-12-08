"""Text measurement and drawing with subscripts ("V_CTRL") and glyph fallback (Σ, Δ, ÷, ∫, φ)."""
from __future__ import annotations

import os
from functools import lru_cache

from PIL import ImageFont

FONT_CANDIDATES = {
    "dejavu_sans": "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "dejavu_serif": "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
    "liberation_sans": "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",      # Arial metrics
    "liberation_serif": "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",    # Times metrics
    "nimbus_sans": "/usr/share/fonts/opentype/urw-base35/NimbusSans-Regular.otf",              # Helvetica clone
    "nimbus_roman": "/usr/share/fonts/opentype/urw-base35/NimbusRoman-Regular.otf",            # Times clone
}
ITALIC = {
    "dejavu_sans": "/usr/share/fonts/truetype/dejavu/DejaVuSans-Oblique.ttf",
    "liberation_sans": "/usr/share/fonts/truetype/liberation/LiberationSans-Italic.ttf",
    "liberation_serif": "/usr/share/fonts/truetype/liberation/LiberationSerif-Italic.ttf",
}
FALLBACK = "dejavu_sans"


def available_fonts():
    return [k for k, p in FONT_CANDIDATES.items() if os.path.exists(p)]


@lru_cache(maxsize=None)
def _cmap(path):
    try:
        from fontTools.ttLib import TTFont
        f = TTFont(path, lazy=True, fontNumber=0)
        return frozenset(f.getBestCmap().keys())
    except Exception:
        return None


@lru_cache(maxsize=None)
def _font(path, size):
    return ImageFont.truetype(path, max(4, int(round(size))))


def rich_segments(text):
    """'V_CTRL' -> [('V',0),('CTRL',1)]; 'R_1/R_2' -> [('R',0),('1',1),('/R',0),('2',1)]."""
    segs, buf, sub = [], "", False
    for ch in text:
        if ch == "_" and not sub:
            if buf:
                segs.append((buf, False))
            buf, sub = "", True
        elif sub and ch in " ([/)":
            segs.append((buf, True))
            buf, sub = ch, False
        else:
            buf += ch
    if buf:
        segs.append((buf, sub))
    return segs


def plain(text):
    """Text as a reader would type it: subscript markers removed, lines joined by spaces."""
    return " ".join(text.replace("_", "").split("\n")).strip()


class TextEngine:
    def __init__(self, family="dejavu_sans", italic=False):
        path = (ITALIC.get(family) if italic else None) or FONT_CANDIDATES.get(family) or FONT_CANDIDATES[FALLBACK]
        if not os.path.exists(path):
            path = FONT_CANDIDATES[FALLBACK]
        self.path = path
        self.fallback = FONT_CANDIDATES[FALLBACK]
        self.cmap = _cmap(path)

    def _path_for(self, seg):
        if self.cmap is None or all(ord(c) in self.cmap for c in seg if not c.isspace()):
            return self.path
        return self.fallback

    def _line_items(self, line, size):
        """Glyph runs of one line: (text, font, x offset, baseline dy)."""
        items, x = [], 0.0
        for seg, is_sub in rich_segments(line):
            fs = size * 0.68 if is_sub else size
            dy = size * 0.28 if is_sub else 0.0
            # split runs by font (fallback for missing glyphs)
            run, run_path = "", None
            for ch in seg:
                p = self._path_for(ch)
                if run and p != run_path:
                    f = _font(run_path, fs)
                    items.append((run, f, x, dy))
                    x += f.getlength(run)
                    run = ""
                run += ch
                run_path = p
            if run:
                f = _font(run_path, fs)
                items.append((run, f, x, dy))
                x += f.getlength(run)
        return items, x

    def measure_line(self, line, size):
        items, w = self._line_items(line, size)
        asc = size * 0.78
        desc = max([size * 0.22] + [dy + it[1].size * 0.22 for it in items for dy in [it[3]]])
        return w, asc, desc

    def measure(self, text, size, spacing=1.2):
        lines = text.split("\n")
        ws = [self.measure_line(ln, size)[0] for ln in lines]
        h = size * (1.0 + spacing * (len(lines) - 1)) + size * 0.25
        return max(ws), h

    def draw(self, d, text, pos, size, anchor="mm", fill=0, scale=1.0, spacing=1.2):
        """Draw (possibly multi-line) text. pos/size are in 1x units; d draws at `scale`.
        anchor: 'mm' center, 'lm' left-middle, 'rm' right-middle, 'la' left-top, 'ma' center-top, 'md' center-bottom.
        Returns (overall_bbox, [line_bboxes]) in 1x units, measured from the rendered ink extents."""
        lines = text.split("\n")
        w_all, h_all = self.measure(text, size, spacing)
        px, py = pos
        top = {"m": py - h_all / 2, "a": py, "d": py - h_all}[anchor[1]]
        boxes = []
        for i, ln in enumerate(lines):
            items, w = self._line_items(ln, size)
            left = {"m": px - w / 2, "l": px, "r": px - w}[anchor[0]]
            base = top + size * 0.85 + i * size * spacing
            lb = None
            for run, f, dx, dy in items:
                fs = _font(f.path, f.size * scale)
                xy = ((left + dx) * scale, (base + dy) * scale)
                d.text(xy, run, font=fs, fill=fill, anchor="ls")
                b = d.textbbox(xy, run, font=fs, anchor="ls")
                b = [b[0] / scale, b[1] / scale, b[2] / scale, b[3] / scale]
                lb = b if lb is None else [min(lb[0], b[0]), min(lb[1], b[1]), max(lb[2], b[2]), max(lb[3], b[3])]
            if lb is not None:
                boxes.append(lb)
        if not boxes:
            return None, []
        overall = [min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)]
        return overall, boxes

    def box_at(self, text, pos, size, anchor="mm", spacing=1.2):
        """Predicted bbox (layout estimate) of text drawn at pos — used for collision checks before drawing."""
        w, h = self.measure(text, size, spacing)
        px, py = pos
        x1 = {"m": px - w / 2, "l": px, "r": px - w}[anchor[0]]
        y1 = {"m": py - h / 2, "a": py, "d": py - h}[anchor[1]]
        return [x1, y1, x1 + w, y1 + h]
