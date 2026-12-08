"""JSON Schema shared by ground-truth and prediction files (one file per diagram)."""
from __future__ import annotations

from .common import DIRECTION_SOURCES

_BOX = {"type": "array", "items": {"type": "number"}, "minItems": 4, "maxItems": 4}
_PT = {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2}
_NULLSTR = {"type": ["string", "null"]}

DIAGRAM_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "RoCktNet block-diagram graph",
    "type": "object",
    "required": ["schema_version", "image_id", "image_size", "kind", "blocks", "ports", "signal_edges", "power_rails"],
    "properties": {
        "schema_version": {"type": "string"},
        "image_id": {"type": "string"},
        "file": {"type": "string"},
        "image_size": {"type": "array", "items": {"type": "integer"}, "minItems": 2, "maxItems": 2},
        "kind": {"enum": ["ground_truth", "prediction"]},
        "source": {"type": "string"},
        "blocks": {"type": "array", "items": {
            "type": "object", "required": ["id", "label", "shape", "bbox"],
            "properties": {
                "id": {"type": "string"}, "label": _NULLSTR,
                "shape": {"enum": ["rect", "triangle", "circle", "component"]},
                "component_class": _NULLSTR,
                "orientation": {"enum": ["r", "l", "u", "d", None]},
                "bbox": _BOX, "label_bbox": {"anyOf": [_BOX, {"type": "null"}]},
                "parent": _NULLSTR, "conf": {"type": "number"},
            }}},
        "subsystems": {"type": "array", "items": {
            "type": "object", "required": ["id", "bbox"],
            "properties": {"id": {"type": "string"}, "label": _NULLSTR, "bbox": _BOX, "parent": _NULLSTR,
                           "shape": {"enum": ["rect", "triangle"]},
                           "interface": {"type": "array"}}}},
        "ports": {"type": "array", "items": {
            "type": "object", "required": ["id", "kind"],
            "properties": {"id": {"type": "string"}, "label_raw": _NULLSTR,
                           "kind": {"enum": ["input", "output", "inout", "unknown"]},
                           "bbox": {"anyOf": [_BOX, {"type": "null"}]},
                           "terminal": {"enum": ["circle", "square", "none"]},
                           "parent": _NULLSTR}}},
        "power_rails": {"type": "array", "items": {
            "type": "object", "required": ["name"],
            "properties": {"name": {"type": "string"}, "attached_to": {"type": "array", "items": {"type": "string"}},
                           "bbox": {"anyOf": [_BOX, {"type": "null"}]}}}},
        "signal_edges": {"type": "array", "items": {
            "type": "object", "required": ["id", "from", "to"],
            "properties": {"id": {"type": "string"}, "from": {"type": "string"}, "to": {"type": "string"},
                           "net": _NULLSTR, "label": _NULLSTR,
                           "direction_evidence": {"enum": ["explicit", "implicit"]},
                           "direction_source": {"enum": DIRECTION_SOURCES},
                           "status": {"enum": ["resolved", "ambiguous"]},
                           "polyline": {"type": "array", "items": _PT}}}},
        "nets": {"type": "array", "items": {
            "type": "object", "required": ["id"],
            "properties": {"id": {"type": "string"}, "label": _NULLSTR,
                           "endpoints": {"type": "array"}, "segments": {"type": "array"},
                           "junctions": {"type": "array", "items": _PT},
                           "crossings": {"type": "array", "items": _PT}}}},
        "arrowheads": {"type": "array"},
        "junction_dots": {"type": "array"},
        "port_terminals": {"type": "array"},
        "texts": {"type": "array"},
        "feedback_loops": {"type": "array", "items": {"type": "array", "items": {"type": "string"}}},
        "flags": {"type": "array"},
    },
}


def validate(doc: dict) -> list[str]:
    """Return a list of error messages (empty list = valid). Also checks edge endpoint references."""
    errors = []
    try:
        import jsonschema
        v = jsonschema.Draft202012Validator(DIAGRAM_SCHEMA)
        errors += [f"{'/'.join(map(str, e.path))}: {e.message}" for e in v.iter_errors(doc)]
    except ImportError:  # schema check is optional; reference check below always runs
        pass
    ids = [b["id"] for b in doc.get("blocks", [])] + [p["id"] for p in doc.get("ports", [])]
    dup = {i for i in ids if ids.count(i) > 1}
    if dup:
        errors.append(f"duplicate node ids: {sorted(dup)}")
    known = set(ids)
    for e in doc.get("signal_edges", []):
        for end in ("from", "to"):
            if e.get(end) not in known:
                errors.append(f"edge {e.get('id')}: unknown {end} node {e.get(end)!r}")
    subs = {s["id"] for s in doc.get("subsystems", [])}
    for b in doc.get("blocks", []):
        if b.get("parent") and b["parent"] not in subs:
            errors.append(f"block {b['id']}: unknown parent {b['parent']!r}")
    return errors
