#!/usr/bin/env python3
"""Behavioral ngspice simulation of an extracted block-diagram graph with a parameter sheet (see bdp/behavioral.py).

    python simulate_behavioral.py --graph DATA/test_common/gt/tc08.json --sheet sim/tc08_ctsd.json --config order3 --out runs/sim
    python simulate_behavioral.py --graph runs/.../pred/tc08.json --map-to-gt DATA/test_common/gt/tc08.json ...  # from a prediction
Runs an input-amplitude sweep, measures in-band SQNR and noise-shaping slope from the 1-bit output, and checks the
sheet's claims. A graph that is missing connections the sheet needs is reported as an extraction failure.
"""
import argparse
import json
import math
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from bdp.behavioral import SpecError, build_netlist, noise_slope, specialize, sqnr
from bdp.common import load_json, save_json
from bdp.eval.metrics import match_boxes, match_ports

NGSPICE = None


def ngspice():
    global NGSPICE
    if NGSPICE is None:
        import shutil
        import os
        local = Path(__file__).resolve().parents[3] / ".ngspice" / "bin" / "ngspice"
        NGSPICE = os.environ.get("NGSPICE") or shutil.which("ngspice") or (str(local) if local.exists() else None)
    return NGSPICE


def map_to_gt(pred, gt):
    """Rename predicted blocks/ports to the GT ids they match (IoU / name), so the sheet applies."""
    ren = {}
    for i, j in match_boxes(gt["blocks"], pred["blocks"], 0.5):
        ren[pred["blocks"][j]["id"]] = gt["blocks"][i]["id"]
    W, H = gt["image_size"]
    for i, j in match_ports(gt["ports"], pred["ports"], math.hypot(W, H)):
        ren[pred["ports"][j]["id"]] = gt["ports"][i]["id"]
    out = json.loads(json.dumps(pred))
    for b in out["blocks"]:
        b["id"] = ren.get(b["id"], "pred:" + b["id"])
    for p in out["ports"]:
        p["label_raw"] = next((g["label_raw"] for g in gt["ports"] if g["id"] == ren.get(p["id"])), p.get("label_raw"))
        p["id"] = ren.get(p["id"], "pred:" + p["id"])
    for e in out["signal_edges"]:
        e["from"], e["to"] = ren.get(e["from"], "pred:" + e["from"]), ren.get(e["to"], "pred:" + e["to"])
    return out


def resolve_ports(doc, sheet_ports):
    """Sheet ports are keyed by printed label; map them to graph port ids."""
    out = {}
    for p in doc.get("ports", []):
        for key in (p.get("label_raw"), p["id"]):
            if key in sheet_ports:
                out[p["id"]] = sheet_ports[key]
    return out


TSTEP_DIV = 40


def run_once(doc, sheet, amp, f_in, n_samples, settle):
    fs = sheet["fs"]
    Ts = 1 / fs
    t_stop = (n_samples + settle + 1) * Ts
    deck, dac_net = build_netlist(doc, sheet, amp, f_in, t_stop, Ts / TSTEP_DIV)
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "deck.cir").write_text(deck.replace("wrdata OUT", f"wrdata {d}/out.txt"))
        r = subprocess.run([ngspice(), "-b", str(Path(d) / "deck.cir")], capture_output=True, text=True, timeout=900)
        if r.returncode != 0 or not (Path(d) / "out.txt").exists():
            raise RuntimeError("ngspice failed: " + (r.stdout + r.stderr)[-800:])
        data = np.loadtxt(Path(d) / "out.txt")
    t = data[:, 0]
    dac = data[:, 1]
    states = data[:, 3::2] if data.shape[1] > 2 else np.zeros((len(t), 0))
    ts = (np.arange(settle, settle + n_samples) + 0.75) * Ts        # sample after each clock edge
    bits = np.sign(np.interp(ts, t, dac))
    return deck, bits, float(np.abs(states).max()) if states.size else 0.0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--graph", required=True)
    ap.add_argument("--sheet", required=True)
    ap.add_argument("--config", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--map-to-gt", help="GT file: rename predicted ids to GT ids before applying the sheet")
    ap.add_argument("--n", type=int, default=8192, help="output samples analysed")
    ap.add_argument("--osr", type=int, default=64)
    ap.add_argument("--tstep-div", type=int, default=40, help="max transient step = Ts / this")
    ap.add_argument("--amps-dbfs", type=float, nargs="+", default=[-40, -30, -20, -12, -9, -6, -4, -3, -2, -1])
    a = ap.parse_args()
    global TSTEP_DIV
    TSTEP_DIV = a.tstep_div
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    sheet_all = load_json(a.sheet)
    cfg = sheet_all["configs"][a.config]
    doc = load_json(a.graph)
    if a.map_to_gt:
        doc = map_to_gt(doc, load_json(a.map_to_gt))
    doc = specialize(doc, cfg["specialize"])
    sheet = {"name": cfg["name"], "source": sheet_all["source"], "fs": sheet_all["fs"], "blocks": cfg["blocks"],
             "ports": resolve_ports(doc, sheet_all["ports"])}
    res = {"graph": a.graph, "config": a.config, "name": cfg["name"], "evidence": cfg["evidence"], "osr": a.osr,
           "n_samples": a.n}
    fs = sheet["fs"]
    k = 13                                                        # coherent, prime number of input cycles
    f_in = k * fs / a.n
    try:
        deck, _ = build_netlist(doc, sheet, 0.5, f_in, 1e-3, 1e-8)
    except (SpecError, StopIteration) as e:
        res.update(status="not simulatable from this graph", reason=str(e) or "graph lacks a required port")
        if a.map_to_gt:                     # extraction error vs missing information: what exactly is wrong
            from collections import Counter
            ref = specialize(load_json(a.map_to_gt), cfg["specialize"])
            need = Counter((e["from"], e["to"]) for e in ref["signal_edges"])
            have = Counter((e["from"], e["to"]) for e in doc["signal_edges"])
            res["required_edges"] = sum(need.values())
            res["required_edges_found"] = sum((need & have).values())
            res["missing_edges"] = sorted(f"{u}->{v}" for (u, v), n in (need - have).items() for _ in range(n))
            res["extra_nodes"] = sorted(n for n in [b["id"] for b in doc["blocks"]] + [p["id"] for p in doc["ports"]]
                                        if n.startswith("pred:"))
            res["diagnosis"] = "extraction error: the sheet fully specifies this circuit, but the extracted graph " \
                               "is missing required connections and/or has nodes the sheet cannot map"
        save_json(res, out / f"{a.config}_results.json")
        print(json.dumps(res, indent=1))
        return
    (out / f"{a.config}.cir").write_text(deck)
    sweep = []
    spectra = {}
    full = float(cfg.get("full_scale", 1.0))
    res["full_scale"] = full
    res["full_scale_derivation"] = cfg.get("full_scale_derivation")
    for db in a.amps_dbfs:
        amp = full * 10 ** (db / 20)
        _, bits, smax = run_once(doc, sheet, amp, f_in, a.n, 200)
        s, f, P = sqnr(bits, fs, f_in, a.osr)
        sweep.append({"amp_dbfs": db, "sqnr_db": round(s, 2), "max_state": round(smax, 3)})
        spectra[db] = (f, P)
        print(f"{a.config}: {db:6.1f} dBFS  SQNR {s:6.2f} dB  max|state| {smax:.2f}")
    ref = -6.0 if -6.0 in spectra else a.amps_dbfs[len(a.amps_dbfs) // 2]
    # noise-shaping slope: separate run, low-frequency tone, Blackman-Harris window (-92 dB sidelobes) so tone
    # leakage stays below the shaped noise; fit well above the tone and below the NTF corner
    n_shape = 16384
    f_lo_tone = 3 * fs / n_shape
    _, bits_s, _ = run_once(doc, sheet, full * 10 ** (-20 / 20), f_lo_tone, n_shape, 200)
    m = np.arange(n_shape)
    w = (0.35875 - 0.48829 * np.cos(2 * np.pi * m / n_shape) + 0.14128 * np.cos(4 * np.pi * m / n_shape)
         - 0.01168 * np.cos(6 * np.pi * m / n_shape))
    Ps = np.abs(np.fft.rfft(bits_s * w)) ** 2
    fsh = np.fft.rfftfreq(n_shape, 1 / fs)
    slope = noise_slope(fsh, Ps, fs, fs / 400, fs / 40, f_lo_tone)
    f, P = fsh, Ps
    best = max(sweep, key=lambda r: r["sqnr_db"])
    res.update(status="simulated", f_in_hz=f_in, sweep=sweep, noise_slope_db_per_decade=round(slope, 1),
               peak_sqnr_db=best["sqnr_db"], peak_at_dbfs=best["amp_dbfs"])
    checks = []
    for c in cfg["claims"]:
        if c["id"] == "noise_shaping":
            target = 20 * c["order"]
            checks.append({**c, "measured": f"{slope:.1f} dB/decade", "pass": abs(slope - target) <= 8})
        elif c["id"] == "peak_sqnr_near_fs":
            checks.append({**c, "measured": f"peak {best['sqnr_db']:.1f} dB at {best['amp_dbfs']} dBFS",
                           "pass": best["amp_dbfs"] >= -3})
        elif c["id"] == "single_bit_stable":
            ok = [r for r in sweep if r["amp_dbfs"] <= -3]
            stable = all(r["max_state"] < 50 and r["sqnr_db"] > 20 for r in ok)
            checks.append({**c, "measured": f"max |state| {max(r['max_state'] for r in ok):.2f} up to -3 dBFS",
                           "pass": stable})
    res["claims"] = checks
    save_json(res, out / f"{a.config}_results.json")
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(1, 2, figsize=(11, 3.8))
        Pn = P / P.max()
        ax[0].semilogx(f[1:], 10 * np.log10(Pn[1:] + 1e-30), lw=0.6)
        ax[0].axvline(fs / (2 * a.osr), color="gray", ls="--", lw=0.8)
        ax[0].set(xlabel="frequency (Hz)", ylabel="dB (normalized)",
                  title=f"{a.config}: output spectrum (-20 dBFS), noise slope {slope:.0f} dB/dec")
        ax[1].plot([r["amp_dbfs"] for r in sweep], [r["sqnr_db"] for r in sweep], "o-")
        ax[1].set(xlabel="input amplitude (dBFS)", ylabel=f"SQNR (dB), OSR {a.osr}", title="SQNR vs input amplitude")
        ax[1].grid(alpha=0.3)
        fig.tight_layout()
        fig.savefig(out / f"{a.config}_sim.png", dpi=130)
    except Exception as e:  # noqa: BLE001
        print("plot skipped:", e)
    print(json.dumps({k: res[k] for k in ("status", "noise_slope_db_per_decade", "peak_sqnr_db", "peak_at_dbfs")}, indent=1))
    for c in checks:
        print(("PASS " if c["pass"] else "FAIL ") + c["text"] + " — " + c["measured"])


if __name__ == "__main__":
    main()
