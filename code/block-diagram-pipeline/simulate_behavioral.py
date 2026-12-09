#!/usr/bin/env python3
"""Behavioral ngspice simulation of an extracted block-diagram graph with a parameter sheet (see bdp/behavioral.py).

    python simulate_behavioral.py --graph DATA/test_common/gt/tc08.json --sheet sim/tc08_ctsd.json --config order3 --out runs/sim
    python simulate_behavioral.py --graph runs/.../pred/tc08.json --map-to-gt DATA/test_common/gt/tc08.json ...  # from a prediction
The config's "analysis" picks the experiment:
  ct_sigma_delta (default)  input-amplitude sweep; in-band SQNR and noise-shaping slope of the 1-bit output
  dt_sigma_delta            input-amplitude sweep of a discrete-time multi-bit modulator; SQNR and ENOB
  pll_phase                 loop-filter R sweep; open-loop AC (phase margin, crossover) and closed-loop
                            frequency-step transient (decaying-sinusoid fit: damping time, natural frequency)
and checks the sheet's claims. A graph that is missing connections the sheet needs is reported as an extraction
failure.
"""
import argparse
import json
import math
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from bdp.behavioral import (SpecError, build_dt_netlist, build_netlist, build_pll_netlist, noise_slope, specialize,
                            sqnr)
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


def run_deck(deck, timeout=1800):
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "deck.cir").write_text(deck.replace("wrdata OUT", f"wrdata {d}/out.txt"))
        r = subprocess.run([ngspice(), "-b", str(Path(d) / "deck.cir")], capture_output=True, text=True, timeout=timeout)
        if r.returncode != 0 or not (Path(d) / "out.txt").exists():
            raise RuntimeError("ngspice failed: " + (r.stdout + r.stderr)[-800:])
        return np.loadtxt(Path(d) / "out.txt")


def diagnose(res, doc, gt_path, cfg):
    """Extraction error vs missing information: which required connections the extracted graph lacks."""
    from collections import Counter
    ref = specialize(load_json(gt_path), cfg["specialize"])
    need = Counter((e["from"], e["to"]) for e in ref["signal_edges"])
    have = Counter((e["from"], e["to"]) for e in doc["signal_edges"])
    res["required_edges"] = sum(need.values())
    res["required_edges_found"] = sum((need & have).values())
    res["missing_edges"] = sorted(f"{u}->{v}" for (u, v), n in (need - have).items() for _ in range(n))
    res["extra_nodes"] = sorted(n for n in [b["id"] for b in doc["blocks"]] + [p["id"] for p in doc["ports"]]
                                if n.startswith("pred:"))
    res["diagnosis"] = "extraction error: the sheet fully specifies this circuit, but the extracted graph " \
                       "is missing required connections and/or has nodes the sheet cannot map"


def run_dt(doc, sheet, cfg, res, out, a):
    """Discrete-time sigma-delta: amplitude sweep at the claim's input frequency (coherent FFT bin)."""
    fs, full = float(sheet["fs"]), float(cfg.get("full_scale", 1.0))
    claim = next(c for c in cfg["claims"] if "f_in" in c)
    n, settle = a.n, 200
    k = int(round(claim["f_in"] / fs * n)) | 1                    # odd bin: coherent, no common factor with n
    f_in = k * fs / n
    amps = sorted(set([0.1, 0.3, 0.5, 0.6, 0.65, 0.7, 0.75, 0.8] + [c.get("amplitude", 0.7) for c in cfg["claims"]]))
    res.update(full_scale=full, f_in_hz=f_in, osr=a.osr)
    sweep, spec07 = [], None
    for amp in amps:
        deck, dac, Tsim = build_dt_netlist(doc, sheet, amp * full, f_in, n + settle)
        if amp == amps[0]:
            (out / f"{a.config}.cir").write_text(deck)
        d = run_deck(deck)
        t = d[:, 0]
        ts = (np.arange(settle, settle + n) + 0.5) * Tsim
        v = np.interp(ts, t, d[:, 1])
        states = d[:, 3::2]
        s, f, P = sqnr(v, fs, f_in, a.osr)
        smax = float(np.abs(states[t > settle * Tsim]).max())
        sweep.append({"amplitude_fs": amp, "sqnr_db": round(s, 2), "enob": round((s - 1.76) / 6.02, 2),
                      "max_state": round(smax, 3)})
        if abs(amp - claim.get("amplitude", 0.7)) < 1e-9:
            spec07 = (f, P)
        print(f"{a.config}: {amp:.2f} FS  SQNR {s:6.2f} dB  ENOB {(s - 1.76) / 6.02:5.2f}  max|state| {smax:.2f}")
    res.update(status="simulated", sweep=sweep)
    at = {r["amplitude_fs"]: r for r in sweep}
    checks = []
    for c in cfg["claims"]:
        r = at[c.get("amplitude", 0.7)]
        if c["id"] == "sqnr_reported":
            checks.append({**c, "measured": f"SQNR {r['sqnr_db']:.1f} dB (ENOB {r['enob']:.2f}) at {r['amplitude_fs']} FS",
                           "pass": abs(r["sqnr_db"] - c["target_db"]) <= c["tolerance_db"]})
        elif c["id"] == "enob_requirement":
            checks.append({**c, "measured": f"ENOB {r['enob']:.2f}", "pass": r["enob"] >= c["min_enob"]})
        elif c["id"] == "stable":
            checks.append({**c, "measured": f"max |state| {r['max_state']:.2f}, SQNR {r['sqnr_db']:.1f} dB",
                           "pass": r["max_state"] < 10 and r["sqnr_db"] > 20})
    res["claims"] = checks
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(1, 2, figsize=(11, 3.8))
        f, P = spec07
        Pn = P / P.max()
        ax[0].semilogx(f[1:] / 1e6, 10 * np.log10(Pn[1:] + 1e-30), lw=0.6)
        ax[0].axvline(fs / (2 * a.osr) / 1e6, color="gray", ls="--", lw=0.8)
        ax[0].set(xlabel="frequency (MHz)", ylabel="dB (normalized)",
                  title=f"{a.config}: output spectrum, {claim.get('amplitude', 0.7)} FS, {f_in / 1e6:.1f} MHz")
        ax[1].plot([r["amplitude_fs"] for r in sweep], [r["sqnr_db"] for r in sweep], "o-")
        ax[1].axhline(claim["target_db"], color="gray", ls="--", lw=0.8)
        ax[1].set(xlabel="input amplitude (fraction of full scale)", ylabel=f"SQNR (dB), OSR {a.osr}",
                  title="SQNR vs input amplitude (dashed: paper)")
        ax[1].grid(alpha=0.3)
        fig.tight_layout()
        fig.savefig(out / f"{a.config}_sim.png", dpi=130)
    except Exception as e:  # noqa: BLE001
        print("plot skipped:", e)
    return checks


def _fit_ring(t, v, t0):
    """Fit V0 + A exp(-(t-t0)/tau) cos(w0 (t-t0) + phi), as in the paper's Fig. 13."""
    from scipy.optimize import curve_fit
    m = t > t0
    tt, vv = t[m] - t0, v[m]
    V0 = vv[-1]
    f = lambda x, A, tau, w0, phi, V: V + A * np.exp(-x / tau) * np.cos(w0 * x + phi)
    best = None
    for w0 in (1e6, 2e6, 3e6, 5e6):
        try:
            p, _ = curve_fit(f, tt, vv, p0=[-V0, 2e-6, w0, 0.0, V0], maxfev=20000)
        except RuntimeError:
            continue
        err = float(np.mean((f(tt, *p) - vv) ** 2))
        if best is None or err < best[1]:
            best = (p, err)
    p = best[0]
    return {"tau_s": float(abs(p[1])), "omega0_rad_s": float(abs(p[2])), "v_final": float(p[4]),
            "fit_rms": float(np.sqrt(best[1]))}, f, p


def run_pll(doc, sheet, cfg, res, out, a):
    rows, curves = [], []
    for R in cfg["R_sweep"]:
        deck, _ = build_pll_netlist(doc, sheet, R, "ac")
        if R == cfg["R_sweep"][0]:
            (out / f"{a.config}_ac.cir").write_text(deck)
        d = run_deck(deck)
        f, Lg = d[:, 0], -(d[:, 1] + 1j * d[:, 2])
        k = int(np.argmin(abs(np.abs(Lg) - 1)))
        pm = 180 + float(np.degrees(np.angle(Lg[k])))
        deck, _ = build_pll_netlist(doc, sheet, R, "tran")
        if R == cfg["R_sweep"][0]:
            (out / f"{a.config}_tran.cir").write_text(deck)
        d2 = run_deck(deck)
        fit, ff, p = _fit_ring(d2[:, 0], d2[:, 1], 0.5e-6)
        rows.append({"R_ohm": R, "crossover_hz": round(float(f[k]), 1), "phase_margin_deg": round(pm, 2),
                     "tau_s": fit["tau_s"], "omega0_rad_s": fit["omega0_rad_s"], "fit_rms_v": fit["fit_rms"]})
        curves.append((R, f, Lg, d2[:, 0], d2[:, 1], ff, p))
        print(f"{a.config}: R={R:5g}  crossover {f[k] / 1e6:.3f} MHz  PM {pm:6.2f} deg  "
              f"tau {fit['tau_s'] * 1e6:.2f} us  w0 {fit['omega0_rad_s']:.3e} rad/s")
    res.update(status="simulated", sweep=rows)
    checks = []
    for c in cfg["claims"]:
        if c["id"] == "phase_margin":
            lo, hi = min(r["phase_margin_deg"] for r in rows), max(r["phase_margin_deg"] for r in rows)
            checks.append({**c, "measured": f"PM {lo:.1f}-{hi:.1f} deg over R = {rows[0]['R_ohm']}-{rows[-1]['R_ohm']} ohm",
                           "pass": lo - c["tolerance_deg"] <= c["target_deg"] <= hi + c["tolerance_deg"]})
        elif c["id"] == "omega0":
            w = [r["omega0_rad_s"] for r in rows]
            checks.append({**c, "measured": f"omega0 {min(w):.3e}-{max(w):.3e} rad/s",
                           "pass": any(abs(x / c["target"] - 1) <= c["tolerance_rel"] for x in w)})
        elif c["id"] == "damping_time":
            ts = [r["tau_s"] for r in rows]
            checks.append({**c, "measured": f"tau {min(ts) * 1e6:.2f}-{max(ts) * 1e6:.2f} us",
                           "pass": any(c["range_s"][0] <= x <= c["range_s"][1] for x in ts)})
    res["claims"] = checks
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(1, 3, figsize=(14, 3.8))
        for R, f, Lg, t, v, ff, p in curves:
            ax[0].semilogx(f, 20 * np.log10(np.abs(Lg)), lw=0.9, label=f"R = {R:g} Ω")
            ax[1].semilogx(f, np.degrees(np.angle(Lg)), lw=0.9, label=f"R = {R:g} Ω")
            ax[2].plot(t * 1e6, v, lw=0.8, label=f"R = {R:g} Ω")
        ax[0].axhline(0, color="gray", lw=0.6)
        ax[0].set(xlabel="frequency (Hz)", ylabel="|L| (dB)", title="open-loop gain", ylim=(-60, 80))
        ax[1].axhline(-180 + 50.13, color="gray", ls="--", lw=0.8)
        ax[1].set(xlabel="frequency (Hz)", ylabel="phase of L (deg)", title="open-loop phase (dashed: PM 50.13°)")
        ax[2].set(xlabel="time (µs)", ylabel="Vtune (V)", title="1 MHz reference frequency step")
        for x in ax:
            x.grid(alpha=0.3)
        ax[2].legend(fontsize=7)
        fig.tight_layout()
        fig.savefig(out / f"{a.config}_sim.png", dpi=130)
    except Exception as e:  # noqa: BLE001
        print("plot skipped:", e)
    return checks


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
    analysis = cfg.get("analysis", "ct_sigma_delta")
    res["analysis"] = analysis
    if analysis in ("dt_sigma_delta", "pll_phase"):
        try:
            if analysis == "dt_sigma_delta":
                build_dt_netlist(doc, sheet, 0.5, 1e6, 10)
            else:
                build_pll_netlist(doc, sheet, cfg["R_sweep"][0], "ac")
        except (SpecError, StopIteration) as e:
            res.update(status="not simulatable from this graph", reason=str(e) or "graph lacks a required port")
            if a.map_to_gt:
                diagnose(res, doc, a.map_to_gt, cfg)
            save_json(res, out / f"{a.config}_results.json")
            print(json.dumps(res, indent=1))
            return
        checks = (run_dt if analysis == "dt_sigma_delta" else run_pll)(doc, sheet, cfg, res, out, a)
        save_json(res, out / f"{a.config}_results.json")
        for c in checks:
            print(("PASS " if c["pass"] else "FAIL ") + c["text"] + " — " + c["measured"])
        return
    fs = sheet["fs"]
    k = 13                                                        # coherent, prime number of input cycles
    f_in = k * fs / a.n
    try:
        deck, _ = build_netlist(doc, sheet, 0.5, f_in, 1e-3, 1e-8)
    except (SpecError, StopIteration) as e:
        res.update(status="not simulatable from this graph", reason=str(e) or "graph lacks a required port")
        if a.map_to_gt:                     # extraction error vs missing information: what exactly is wrong
            diagnose(res, doc, a.map_to_gt, cfg)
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
