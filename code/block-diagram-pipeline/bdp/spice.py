"""SPICE-style hierarchical skeleton from an extracted (or ground-truth) block-diagram graph.

    .SUBCKT <SUBSYSTEM> <interface inputs> <interface outputs> <rails>
    X<block> <input nets> <output nets> <rails> <TYPE>
    .ENDS

Nets are named from wire labels when available, otherwise from the external port they connect to,
otherwise N<k>. With stubs=True every block TYPE gets a placeholder subcircuit (each pin tied to ground
through 1 GOhm) so `ngspice -b` can check that the deck parses and an operating point exists; that
shows the netlist is well-formed, not that the circuit is correct.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from collections import OrderedDict
from pathlib import Path


def _ident(s, fallback):
    s = re.sub(r"[^0-9A-Za-z]+", "_", (s or "").replace("Σ", "SIGMA").replace("Δ", "DELTA")
               .replace("÷", "DIV")).strip("_").upper()
    if not s or s[0].isdigit():
        s = f"{fallback}_{s}" if s else fallback
    return s


def net_names(doc):
    """Map each net id to a SPICE node name."""
    ports = {p["id"] for p in doc.get("ports", [])}
    by_net = OrderedDict()
    for e in doc.get("signal_edges", []):
        by_net.setdefault(e.get("net") or f"{e['from']}->", []).append(e)
    names, used = {}, set()
    for k, (nid, edges) in enumerate(by_net.items(), 1):
        label = next((e.get("label") for e in edges if e.get("label")), None)
        port = next((x for e in edges for x in (e["from"], e["to"]) if x in ports), None)
        base = _ident(label, f"N{k}") if label else (_ident(port, f"N{k}") if port else f"N{k}")
        name, j = base, 2
        while name in used or name == "0":
            name, j = f"{base}_{j}", j + 1
        used.add(name)
        names[nid] = name
    return names, by_net


def skeleton(doc, top_name="TOP", stubs=False):
    blocks = {b["id"]: b for b in doc.get("blocks", [])}
    subs = {s["id"]: s for s in doc.get("subsystems", [])}
    names, by_net = net_names(doc)
    rails = OrderedDict((r["name"], r) for r in doc.get("power_rails", []))
    rail_of_block = {}
    for r in rails.values():
        for b in r.get("attached_to", []):
            rail_of_block.setdefault(b, []).append(r["name"])
    ins, outs = {b: [] for b in blocks}, {b: [] for b in blocks}
    for nid, edges in by_net.items():
        n = names[nid]
        for e in edges:
            if e["from"] in blocks and n not in outs[e["from"]]:
                outs[e["from"]].append(n)
            if e["to"] in blocks and n not in ins[e["to"]]:
                ins[e["to"]].append(n)

    def parent(b):
        return blocks[b].get("parent") if b in blocks else None

    types = OrderedDict()
    lines = [f"* skeleton extracted from {doc.get('image_id', '?')} ({doc.get('kind', '')})",
             "* pin order: inputs, outputs, rails"]

    def inst(bid):
        b = blocks[bid]
        t = _ident(b.get("label"), f"{b['shape'].upper()}_{bid}")
        pins = ins[bid] + outs[bid] + [_ident(r, "RAIL") for r in rail_of_block.get(bid, [])]
        if not pins:
            return f"* X{bid} {t} (unconnected)"
        # one subcircuit type per (label, pin count): two "Σ" nodes with 2 and 3 inputs are different types
        same = [k for k, n in types.items() if k == t or k.startswith(f"{t}_P")]
        hit = next((k for k in same if types[k] == len(pins)), None)
        if hit is None:
            hit = t if t not in types else f"{t}_P{len(pins)}"
            types[hit] = len(pins)
        return f"X{_ident(bid, 'B')} {' '.join(pins)} {hit}"

    def interface(sid):
        members = {b for b in blocks if parent(b) == sid}
        i_pins, o_pins = [], []
        for nid, edges in by_net.items():
            n = names[nid]
            for e in edges:
                fin, tin = e["from"] in members, e["to"] in members
                if tin and not fin and n not in i_pins:
                    i_pins.append(n)
                if fin and not tin and n not in o_pins:
                    o_pins.append(n)
        r = []
        for b in members:
            for x in rail_of_block.get(b, []):
                if _ident(x, "RAIL") not in r:
                    r.append(_ident(x, "RAIL"))
        return members, i_pins, o_pins, r

    for sid, s in subs.items():
        members, i_pins, o_pins, r = interface(sid)
        name = _ident(s.get("label"), sid)
        lines.append(f".SUBCKT {name} {' '.join(i_pins + o_pins + r)}")
        lines += [inst(b) for b in blocks if b in members]
        lines.append(f".ENDS {name}")
        s["_spice_name"], s["_pins"] = name, i_pins + o_pins + r
    port_pins = [names[nid] for nid, edges in by_net.items()
                 if any(x in {p["id"] for p in doc.get("ports", [])} for e in edges for x in (e["from"], e["to"]))]
    top_pins = list(dict.fromkeys(port_pins + [_ident(r, "RAIL") for r in rails]))
    lines.append(f".SUBCKT {top_name} {' '.join(top_pins)}")
    for sid, s in subs.items():
        if s.get("_pins"):
            lines.append(f"X{_ident(sid, 'S')} {' '.join(s['_pins'])} {s['_spice_name']}")
    lines += [inst(b) for b in blocks if not parent(b)]
    lines.append(f".ENDS {top_name}")
    if stubs:
        lines.append("* --- placeholder block models (structure check only) ---")
        for t, n in types.items():
            pins = [f"P{i}" for i in range(1, n + 1)]
            lines.append(f".SUBCKT {t} {' '.join(pins)}")
            lines += [f"R{i} P{i} 0 1G" for i in range(1, n + 1)]
            lines.append(f".ENDS {t}")
        lines.append(f"XTOP {' '.join(top_pins)} {top_name}")
        lines += [f"RT{i} {p} 0 1G" for i, p in enumerate(top_pins, 1)]
        lines += [".op", ".end"]
    return "\n".join(lines) + "\n"


def check_with_ngspice(deck, timeout=30):
    """Run ngspice in batch mode. Returns (ok, message); (None, reason) when ngspice is not installed."""
    exe = os.environ.get("NGSPICE") or shutil.which("ngspice")
    local = Path(__file__).resolve().parents[4] / ".ngspice" / "bin" / "ngspice"   # project-local conda prefix
    if not exe and local.exists():
        exe = str(local)
    if not exe:
        return None, "ngspice not installed"
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "deck.cir"
        p.write_text("* structural check\n" + deck)
        r = subprocess.run([exe, "-b", str(p)], capture_output=True, text=True, timeout=timeout)
        txt = r.stdout + r.stderr
        ok = r.returncode == 0 and "error" not in txt.lower()
        return ok, txt[-2000:]
