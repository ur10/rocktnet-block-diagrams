"""Shared constants, geometry, text normalization and I/O for the block-diagram pipeline."""
from __future__ import annotations

import json
import math
import re
import unicodedata
from pathlib import Path

SCHEMA_VERSION = "0.1"

# Stage-1 detector classes (YOLO class index = position in this list).
DET_CLASSES = ["block_rect", "block_triangle", "block_circle", "subsystem",
               "arrowhead", "port_terminal", "junction_dot"]
SHAPE_TO_CLASS = {"rect": "block_rect", "triangle": "block_triangle", "circle": "block_circle"}
CLASS_TO_SHAPE = {v: k for k, v in SHAPE_TO_CLASS.items()}

# evidence that fixed an edge's direction, strongest first
DIRECTION_SOURCES = ["arrowhead", "symbol", "port_label", "side_consistency", "single_driver", "layout", "unresolved"]
EXPLICIT_SOURCES = ("arrowhead", "symbol", "port_label")
SIDES = ("W", "E", "N", "S")
SIDE_VEC = {"W": (-1, 0), "E": (1, 0), "N": (0, -1), "S": (0, 1)}
OPPOSITE = {"W": "E", "E": "W", "N": "S", "S": "N"}
# triangle orientation = direction the apex points; apex side is the output side
ORIENT_TO_APEX_SIDE = {"r": "E", "l": "W", "u": "N", "d": "S"}


# ----------------------------------------------------------------------------- geometry
def area(b):
    return max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])


def inter(a, b):
    return max(0.0, min(a[2], b[2]) - max(a[0], b[0])) * max(0.0, min(a[3], b[3]) - max(a[1], b[1]))


def iou(a, b):
    i = inter(a, b)
    u = area(a) + area(b) - i
    return i / u if u > 0 else 0.0


def frac_inside(a, b):
    """Fraction of box a's area that lies inside box b."""
    return inter(a, b) / max(area(a), 1e-9)


def center(b):
    return ((b[0] + b[2]) / 2.0, (b[1] + b[3]) / 2.0)


def expand(b, m):
    return [b[0] - m, b[1] - m, b[2] + m, b[3] + m]


def union(boxes):
    boxes = list(boxes)
    return [min(b[0] for b in boxes), min(b[1] for b in boxes),
            max(b[2] for b in boxes), max(b[3] for b in boxes)]


def dist(p, q):
    return math.hypot(p[0] - q[0], p[1] - q[1])


def point_box_dist(p, b):
    dx = max(b[0] - p[0], 0.0, p[0] - b[2])
    dy = max(b[1] - p[1], 0.0, p[1] - b[3])
    return math.hypot(dx, dy)


def inside(p, b, pad=0.0):
    return b[0] - pad <= p[0] <= b[2] + pad and b[1] - pad <= p[1] <= b[3] + pad


def nearest_side(p, b):
    """Side of box b nearest to point p (W/E/N/S)."""
    d = {"W": abs(p[0] - b[0]), "E": abs(p[0] - b[2]), "N": abs(p[1] - b[1]), "S": abs(p[1] - b[3])}
    return min(d, key=d.get)


def point_seg_dist(p, a, b):
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    if L2 == 0:
        return dist(p, a)
    t = max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / L2))
    return dist(p, (ax + t * dx, ay + t * dy))


def seg_intersects_box_edge(a, b, box):
    """True if segment a-b crosses the boundary of box (one end inside, one outside)."""
    return inside(a, box) != inside(b, box)


def r1(v):
    return [round(float(x), 1) for x in v]


# ----------------------------------------------------------------------------- text
_DASHES = {"−": "-", "–": "-", "—": "-", "‐": "-", "‑": "-"}


def normalize_text(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "")
    for a, b in _DASHES.items():
        s = s.replace(a, b)
    return " ".join(s.split())


def text_key(s: str) -> str:
    """Comparison key: ignores case, whitespace, underscores (subscripts) and line breaks."""
    return normalize_text(s).replace(" ", "").replace("_", "").upper()


def levenshtein(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def cer(pred: str, ref: str) -> float:
    a, b = text_key(pred), text_key(ref)
    return levenshtein(a, b) / max(len(b), 1)


# ----------------------------------------------------------------------------- lexicons
RAIL_RE = re.compile(r"^[+-]?(?:A|D|IO|P)?V_?(?:DD|CC|SS|EE|BAT)\w*$|^(?:A|D|P)?GND\w*$|^VSS\w*$", re.I)

_PORT_SYNONYMS = [
    (re.compile(r"^(inverting( input)?|in-|inn|inm|vin-|vinn|v_?in-|v_?inn|-in)$", re.I), "IN_MINUS"),
    (re.compile(r"^(non-?inverting( input)?|in\+|inp|vin\+|vinp|v_?in\+|v_?inp|\+in)$", re.I), "IN_PLUS"),
    (re.compile(r"^(output|out|vout|v_?out)$", re.I), "OUT"),
    (re.compile(r"^(input|in|vin|v_?in)$", re.I), "IN"),
]
_INPUT_HINT = re.compile(r"(^|[^A-Z])(IN|INPUT|REF|EN|LO|RF_?IN|FROM)([^A-Z]|$)|^X\[N\]$|^F_?REF$|^FROM\b", re.I)
_OUTPUT_HINT = re.compile(r"(^|[^A-Z])(OUT|OUTPUT|TO)([^A-Z]|$)|^Y\[N\]$|^F_?OUT$|^D_?OUT|^TO\b", re.I)


def is_rail_name(s: str) -> bool:
    k = normalize_text(s).replace(" ", "")
    return bool(RAIL_RE.match(k))


def rail_canonical(s: str) -> str:
    return normalize_text(s).replace(" ", "").replace("_", "").lstrip("+-").upper()


def canonical_port_name(raw: str) -> str:
    s = normalize_text(raw).replace("\n", " ")
    for pat, name in _PORT_SYNONYMS:
        if pat.match(s):
            return name
    s = s.replace("+", "_P").replace("-", "_M") if re.fullmatch(r"[A-Za-z_]+[+-]", s) else s
    s = re.sub(r"[^0-9A-Za-z\[\]:]+", "_", s).strip("_")
    return s.upper() or "PORT"


def port_kind_from_name(raw: str) -> str | None:
    """'input' / 'output' / None from port-label semantics."""
    s = normalize_text(raw)
    name = canonical_port_name(raw)
    if name in ("IN", "IN_MINUS", "IN_PLUS"):
        return "input"
    if name == "OUT":
        return "output"
    out = bool(_OUTPUT_HINT.search(s))
    inn = bool(_INPUT_HINT.search(s))
    if out and not inn:
        return "output"
    if inn and not out:
        return "input"
    return None


# ----------------------------------------------------------------------------- io
def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_json(obj, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=1, ensure_ascii=False)


def handout_projection(doc: dict) -> dict:
    """The handout's minimal ground-truth format: blocks{id,label}, signal_edges{from,to}, power_rails."""
    return {
        "blocks": [{"id": b["id"], "label": b.get("label")} for b in doc.get("blocks", [])],
        "signal_edges": [{"from": e["from"], "to": e["to"]} for e in doc.get("signal_edges", [])],
        "power_rails": sorted({r["name"] for r in doc.get("power_rails", [])}),
    }
