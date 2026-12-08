"""Overlays for ground truth and predictions."""
from __future__ import annotations

from PIL import Image, ImageDraw, ImageFont

SHAPE_COL = {"rect": (0, 110, 255), "triangle": (160, 0, 200), "circle": (0, 160, 160), "component": (120, 120, 0)}
SRC_COL = {"arrowhead": (0, 150, 0), "explicit": (0, 150, 0), "symbol": (0, 120, 200), "port_label": (150, 90, 0),
           "single_driver": (200, 120, 0), "implicit": (230, 120, 0), "layout": (220, 0, 140),
           "unresolved": (230, 0, 0)}


def _font(size=11):
    try:
        return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", size)
    except OSError:
        return ImageFont.load_default()


def _arrow(d, a, b, col, w=2):
    d.line([a, b], fill=col, width=w)
    import math
    L = math.hypot(b[0] - a[0], b[1] - a[1]) or 1
    ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
    s = 7
    d.polygon([b, (b[0] - ux * s - uy * s * 0.5, b[1] - uy * s + ux * s * 0.5),
               (b[0] - ux * s + uy * s * 0.5, b[1] - uy * s - ux * s * 0.5)], fill=col)


def draw_graph(img, doc, title=None):
    """Draw blocks, subsystems, ports and directed edges of a GT or prediction document."""
    im = img.convert("RGB").copy()
    ov = Image.new("RGBA", im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    f = _font(11)
    for s in doc.get("subsystems", []):
        d.rectangle(s["bbox"], outline=(120, 120, 120, 255), width=2)
        d.text((s["bbox"][0] + 2, s["bbox"][3] + 1), f"{s['id']}:{s.get('label')}", fill=(90, 90, 90, 255), font=f)
    for b in doc.get("blocks", []):
        col = SHAPE_COL.get(b["shape"], (0, 0, 0))
        d.rectangle(b["bbox"], outline=col + (255,), width=2)
        tag = f"{b['id']}" + (f"/{b['orientation']}" if b.get("orientation") else "")
        d.text((b["bbox"][0] + 2, b["bbox"][1] - 12), tag, fill=col + (255,), font=f)
    for p in doc.get("ports", []):
        if p.get("bbox"):
            d.rectangle(p["bbox"], outline=(200, 0, 0, 255), width=2)
            d.text((p["bbox"][2] + 2, p["bbox"][3] + 1), p["id"], fill=(200, 0, 0, 255), font=f)
    for e in doc.get("signal_edges", []):
        key = e.get("direction_source") or e.get("direction_evidence") or "explicit"
        col = SRC_COL.get(key, (0, 0, 0)) + (220,)
        pl = e.get("polyline") or []
        if len(pl) >= 2:
            pts = [tuple(p) for p in pl]
            for a, b in zip(pts[:-2], pts[1:-1]):
                d.line([a, b], fill=col, width=2)
            _arrow(d, pts[-2], pts[-1], col)
    for j in doc.get("junction_dots", []):
        x, y = j["xy"]
        d.ellipse([x - 4, y - 4, x + 4, y + 4], outline=(255, 0, 0, 255), width=2)
    for n in doc.get("nets", []):
        for x, y in n.get("crossings", []):
            d.line([(x - 5, y - 5), (x + 5, y + 5)], fill=(255, 0, 255, 255), width=2)
            d.line([(x - 5, y + 5), (x + 5, y - 5)], fill=(255, 0, 255, 255), width=2)
    for r in doc.get("power_rails", []):
        if r.get("bbox"):
            d.rectangle(r["bbox"], outline=(255, 140, 0, 255), width=2)
    for fl in doc.get("flags", []):
        if fl.get("xy"):
            x, y = fl["xy"]
            d.ellipse([x - 7, y - 7, x + 7, y + 7], outline=(255, 0, 0, 255), width=3)
    im = Image.alpha_composite(im.convert("RGBA"), ov).convert("RGB")
    if title:
        canvas = Image.new("RGB", (im.width, im.height + 18), (255, 255, 255))
        canvas.paste(im, (0, 18))
        ImageDraw.Draw(canvas).text((4, 2), title, fill=(0, 0, 0), font=_font(12))
        im = canvas
    return im


def draw_gt(img, gt):
    meta = gt.get("synth_meta", {})
    return draw_graph(img, gt, title=f"{gt['image_id']}  {meta.get('template', '')}  "
                                     f"edges={len(gt['signal_edges'])}  green=arrowhead  orange=implicit")
