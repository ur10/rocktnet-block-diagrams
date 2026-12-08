#!/usr/bin/env python3
"""Write SPICE skeletons for every graph JSON in a directory (see bdp/spice.py).

    python export_spice.py --graphs runs/x/pred --out runs/x/spice --stubs --check
--check runs `ngspice -b` on each deck (structure check with placeholder models) and writes a summary.
"""
import argparse
import json
from pathlib import Path

from bdp.common import load_json
from bdp.spice import check_with_ngspice, skeleton


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--graphs", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--stubs", action="store_true", help="append placeholder subcircuits + .op")
    ap.add_argument("--check", action="store_true", help="run ngspice -b on each deck (implies --stubs)")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    summary = {}
    for p in sorted(Path(a.graphs).glob("*.json")):
        doc = load_json(p)
        deck = skeleton(doc, stubs=a.stubs or a.check)
        (out / f"{p.stem}.cir").write_text(deck)
        if a.check:
            if not doc.get("signal_edges"):
                summary[p.stem] = {"ok": None, "tail": "empty graph: no signal edges, nothing to check"}
                continue
            ok, msg = check_with_ngspice(deck)
            summary[p.stem] = {"ok": ok, "tail": msg[-300:] if msg else None}
    if a.check:
        (out / "ngspice_check.json").write_text(json.dumps(summary, indent=1))
        oks = [v["ok"] for v in summary.values() if v["ok"] is not None]
        empty = sum(1 for v in summary.values() if v["ok"] is None)
        print(f"ngspice: {sum(oks)}/{len(oks)} non-empty decks parse and solve ({empty} empty graphs)" if oks
              else "ngspice not installed: decks written, not checked")
    print(f"wrote {len(list(out.glob('*.cir')))} decks to {out}")


if __name__ == "__main__":
    main()
