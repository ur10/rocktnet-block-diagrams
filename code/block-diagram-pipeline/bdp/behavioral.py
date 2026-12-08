"""Behavioral ngspice (XSPICE) netlist from an extracted block-diagram graph plus a parameter sheet.

The graph supplies connectivity only. Every numeric value comes from the parameter sheet, which records where
it was stated (paper, page, quote), so missing information stays visible instead of being filled in.

Supported block models (sheet "model" field):
  gain        out = k * in                               XSPICE gain
  summer      out = sum(+/- in_i); inputs listed in neg_from enter with -1     XSPICE summer
  integrator  out = (a * fs) * integral(in)               XSPICE int
  comparator  1-bit quantizer, threshold 0 -> digital     adc_bridge
  sampler     clocked by the clock port (D flip-flop)     d_dff
  dac         digital -> analog levels (+/- 1)            dac_bridge
Ports: "sine" (input source), "clock" (sampling clock), "probe" (recorded output).
"""
from __future__ import annotations

import math
import re
from collections import defaultdict


class SpecError(ValueError):
    """The graph or the parameter sheet does not define a simulatable circuit."""


def _ident(s):
    return re.sub(r"[^0-9A-Za-z]+", "_", s).strip("_") or "N"


def specialize(doc, spec):
    """Apply the sheet's specialization (e.g. instantiate a generic n-stage figure at n = 3)."""
    rm = set(spec.get("remove_nodes", []))
    blocks = [b for b in doc["blocks"] if b["id"] not in rm]
    edges = [dict(e) for e in doc["signal_edges"] if e["from"] not in rm and e["to"] not in rm]
    for k, (u, v) in enumerate(spec.get("add_edges", []), 1):
        edges.append({"id": f"X{k}", "from": u, "to": v, "direction_evidence": "implicit"})
    return {**doc, "blocks": blocks, "signal_edges": edges}


def build_netlist(doc, sheet, amplitude, f_in, t_stop, t_step):
    fs = float(sheet["fs"])
    params = sheet["blocks"]
    ports = sheet["ports"]
    preds = defaultdict(list)
    for e in doc["signal_edges"]:
        preds[e["to"]].append(e["from"])
    nodes = [b["id"] for b in doc["blocks"]] + [p["id"] for p in doc.get("ports", [])]
    missing = [n for n in nodes if n not in params and n not in ports]
    if missing:
        raise SpecError(f"no model/parameters for: {missing}")
    for n in nodes:
        m = params.get(n, {}).get("model")
        need = {"gain": 1, "integrator": 1, "comparator": 1, "dac": 1, "sampler": 2}.get(m)
        if need and len(preds[n]) != need:
            raise SpecError(f"{n} ({m}) needs {need} input(s), graph gives {preds[n]}")
        if m == "summer" and not preds[n]:
            raise SpecError(f"{n} (summer) has no inputs")
    clock = next(p for p, v in ports.items() if v["model"] == "clock")
    net = {n: f"n_{_ident(n)}" for n in nodes}
    digital = {n for n in nodes if params.get(n, {}).get("model") in ("comparator", "sampler")}
    digital.add(clock)
    L = [f"* behavioral netlist: {sheet['name']}", f"* parameters from {sheet['source']['paper']}"]
    Ts = 1.0 / fs
    for p, v in ports.items():
        if v["model"] == "sine":
            L.append(f"V_{_ident(p)} {net[p]} 0 SIN(0 {amplitude:.6g} {f_in:.9g})")
        elif v["model"] == "clock":
            L.append(f"V_{_ident(p)} {net[p]}_a 0 PULSE(0 1 0 {Ts / 1000:.4g} {Ts / 1000:.4g} {Ts / 2:.6g} {Ts:.6g})")
            L.append(f"A_{_ident(p)} [{net[p]}_a] [{net[p]}] clkbridge")
    L.append(".model clkbridge adc_bridge(in_low=0.5 in_high=0.5)")
    for n in nodes:
        if n not in params:
            continue
        p, m, out, ins = params[n], params[n]["model"], net[n], [net[x] for x in preds[n]]
        tag = _ident(n)
        if m == "gain":
            L += [f"A_{tag} {ins[0]} {out} g_{tag}", f".model g_{tag} gain(gain={float(p['gain']):.6g})"]
        elif m == "summer":
            neg = set(p.get("neg_from", []))
            g = " ".join("-1.0" if x in neg else "1.0" for x in preds[n])
            L += [f"A_{tag} [{' '.join(ins)}] {out} s_{tag}", f".model s_{tag} summer(in_gain=[{g}])"]
        elif m == "integrator":
            k = float(p.get("a", 1.0)) * fs
            L += [f"A_{tag} {ins[0]} {out} i_{tag}",
                  f".model i_{tag} int(gain={k:.6g} out_lower_limit=-1e9 out_upper_limit=1e9 out_ic=0)"]
        elif m == "comparator":
            L += [f"A_{tag} [{ins[0]}] [{out}] c_{tag}", f".model c_{tag} adc_bridge(in_low=0 in_high=0)"]
        elif m == "sampler":
            data = next(net[x] for x in preds[n] if x != clock)
            L += [f"A_{tag} {data} {net[clock]} NULL NULL {out} {out}_n d_{tag}", f".model d_{tag} d_dff"]
        elif m == "dac":
            lo, hi = p.get("levels", [-1.0, 1.0])
            L += [f"A_{tag} [{ins[0]}] [{out}] da_{tag}", f".model da_{tag} dac_bridge(out_low={lo} out_high={hi})"]
        else:
            raise SpecError(f"unknown model {m!r} for {n}")
    dac = next(n for n in nodes if params.get(n, {}).get("model") == "dac")
    probes = " ".join(f"v({net[n]})" for n in nodes if params.get(n, {}).get("model") == "integrator")
    L += [f".tran {t_step:.6g} {t_stop:.6g} 0 {t_step:.6g}", ".options method=gear", ".control", "run",
          f"wrdata OUT v({net[dac]}) {probes}", "quit", ".endc", ".end"]
    return "\n".join(L) + "\n", net[dac]


def sqnr(bits, fs, f_in, osr, n_sig_bins=3):
    """In-band SQNR (dB) of a +/-1 bitstream, Hann window."""
    import numpy as np
    N = len(bits)
    w = np.hanning(N)
    X = np.fft.rfft(bits * w)
    P = np.abs(X) ** 2
    f = np.fft.rfftfreq(N, 1 / fs)
    band = f <= fs / (2 * osr)
    k = int(round(f_in / fs * N))
    sig = np.zeros_like(band)
    sig[max(k - n_sig_bins, 0):k + n_sig_bins + 1] = True
    noise = band & ~sig
    noise[:3] = False                       # DC
    return 10 * math.log10(P[sig].sum() / P[noise].sum()), f, P


def noise_slope(f, P, fs, f_lo, f_hi, f_in):
    """Least-squares slope (dB/decade) of the smoothed noise PSD between f_lo and f_hi."""
    import numpy as np
    m = (f >= f_lo) & (f <= f_hi) & (np.abs(f - f_in) > 5 * (f[1] - f[0]))
    lf, lp = np.log10(f[m]), 10 * np.log10(P[m] + 1e-30)
    nb = 12
    edges = np.linspace(lf.min(), lf.max(), nb + 1)
    xs, ys = [], []
    for a, b in zip(edges, edges[1:]):
        s = (lf >= a) & (lf < b)
        if s.sum() >= 3:
            xs.append(lf[s].mean())
            ys.append(10 * np.log10(np.mean(10 ** (lp[s] / 10))))
    return float(np.polyfit(xs, ys, 1)[0])
