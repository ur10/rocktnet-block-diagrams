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

Discrete-time sigma-delta (build_dt_netlist): "dt_integrator" (delaying z^-1/(1-z^-1) or non-delaying
1/(1-z^-1)) as clocked track-and-hold registers (ideal switches, capacitors and buffers); "quantizer" with
N levels at odd integers (a comparator bank plus D flip-flops); "dac" with the quantizer's levels.

PLL phase domain (build_pll_netlist): "phase_detector" (summer of phases), "charge_pump" (current
Icp/(2*pi) per radian into the loop filter), "rc_loop_filter" (R in series with C1, C2 in parallel, as real
R and C elements), "vco_phase" (2*pi*Kvco/s), "divider" (1/N). Port "phase_source" is the reference.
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
    keep = spec.get("keep_nodes")
    if keep is not None:                         # extract one subsystem: drop every other node
        rm |= {b["id"] for b in doc["blocks"] if b["id"] not in keep}
        rm |= {p["id"] for p in doc.get("ports", []) if p["id"] not in keep}
    blocks = [b for b in doc["blocks"] if b["id"] not in rm]
    doc = {**doc, "ports": [p for p in doc.get("ports", []) if p["id"] not in rm]}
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


def _graph(doc, sheet, need):
    """Shared checks: every node has a model, and each model gets the number of inputs it needs."""
    params, ports = sheet["blocks"], sheet["ports"]
    preds = defaultdict(list)
    for e in doc["signal_edges"]:
        preds[e["to"]].append(e["from"])
    nodes = [b["id"] for b in doc["blocks"]] + [p["id"] for p in doc.get("ports", [])]
    missing = [n for n in nodes if n not in params and n not in ports]
    if missing:
        raise SpecError(f"no model/parameters for: {missing}")
    for n in nodes:
        m = params.get(n, {}).get("model")
        if m in need and len(preds[n]) != need[m]:
            raise SpecError(f"{n} ({m}) needs {need[m]} input(s), graph gives {preds[n]}")
        if m == "summer" and not preds[n]:
            raise SpecError(f"{n} (summer) has no inputs")
    for n in params:
        if n not in nodes:
            raise SpecError(f"the graph lacks block {n}, which the sheet needs")
    return params, ports, preds, nodes, {n: f"n_{_ident(n)}" for n in nodes}


def _summer_gain(L, tag, ins, preds_n, neg, out):
    if len(ins) == 1:                                # XSPICE summer needs two or more inputs
        k = -1.0 if preds_n[0] in neg else 1.0
        L += [f"A_{tag} {ins[0]} {out} s_{tag}", f".model s_{tag} gain(gain={k})"]
        return
    g = " ".join("-1.0" if x in neg else "1.0" for x in preds_n)
    L += [f"A_{tag} [{' '.join(ins)}] {out} s_{tag}", f".model s_{tag} summer(in_gain=[{g}])"]


def build_dt_netlist(doc, sheet, amplitude, f_in, n_cycles):
    """Discrete-time sigma-delta netlist. Each clock period Ts has six phases: sample the input (S), clock
    the quantizer (Q), update then transfer the delaying integrators (UA, TA), then the non-delaying ones
    (UB, TB), which therefore see the delaying integrators' new values.

    A discrete-time loop depends only on f/fs, so the netlist runs on a 1 us clock (fs_sim = 1 MHz) and f_in is
    scaled to it; XSPICE's digital-to-analog handoff is unreliable at picosecond delays. Returns
    (deck, dac net, simulated clock period)."""
    fs = float(sheet["fs"])
    Ts = 1e-6
    f_in = f_in * (1.0 / Ts) / fs
    params, ports, preds, nodes, net = _graph(doc, sheet, {"gain": 1, "dt_integrator": 1, "quantizer": 1, "dac": 1})
    for n in nodes:
        if params.get(n, {}).get("model") == "dac" and params.get(preds[n][0], {}).get("model") != "quantizer":
            raise SpecError(f"{n} (dac) must be driven by the quantizer, graph gives {preds[n]}")
    d = Ts / 1000                                            # digital delays and switch edges
    L = [f"* behavioral netlist (discrete time): {sheet['name']}", f"* parameters from {sheet['source']['paper']}",
         ".model swm sw(vt=0.5 vh=0 ron=1 roff=1e12)"]
    phases = {"S": (0.00, 0.06), "Q": (0.10, 0.40), "UA": (0.20, 0.13), "TA": (0.38, 0.13),
              "UB": (0.56, 0.13), "TB": (0.74, 0.13)}
    for k, (t0, w) in phases.items():
        L.append(f"V_ph{k} ph{k} 0 PULSE(0 1 {t0 * Ts:.6g} {d:.4g} {d:.4g} {w * Ts:.6g} {Ts:.6g})")
    L += ["A_clkq [phQ] [clkq] clkbr", f".model clkbr adc_bridge(in_low=0.5 in_high=0.5 rise_delay={d:.4g} fall_delay={d:.4g})"]
    for p, v in ports.items():
        if v["model"] == "sine":                             # input, sampled and held at the start of each period
            L += [f"V_{_ident(p)}_raw {net[p]}_raw 0 SIN(0 {amplitude:.6g} {f_in:.9g})",
                  f"S_{_ident(p)} {net[p]}_raw {net[p]}_m phS 0 swm", f"C_{_ident(p)} {net[p]}_m 0 1p IC=0",
                  f"B_{_ident(p)} {net[p]} 0 V=v({net[p]}_m)"]
    states = []
    for n in nodes:
        if n not in params:
            continue
        p, m, out, ins = params[n], params[n]["model"], net[n], [net[x] for x in preds[n]]
        tag = _ident(n)
        if m == "gain":
            L += [f"A_{tag} {ins[0]} {out} g_{tag}", f".model g_{tag} gain(gain={float(p['gain']):.6g})"]
        elif m == "summer":
            _summer_gain(L, tag, ins, preds[n], set(p.get("neg_from", [])), out)
        elif m == "dt_integrator":
            u, t = ("UA", "TA") if p.get("delaying", True) else ("UB", "TB")
            L += [f"B_{tag}_t {out}_t 0 V=v({out})+v({ins[0]})", f"S_{tag}_m {out}_t {out}_m ph{u} 0 swm",
                  f"C_{tag}_m {out}_m 0 1p IC=0", f"B_{tag}_b {out}_b 0 V=v({out}_m)",
                  f"S_{tag}_s {out}_b {out}_s ph{t} 0 swm", f"C_{tag}_s {out}_s 0 1p IC=0",
                  f"B_{tag} {out} 0 V=v({out}_s)"]
            states.append(out)
        elif m == "quantizer":
            nlev = int(p["levels"])
            thr = list(range(-(nlev - 2), nlev - 1, 2))      # 8 levels: thresholds -6..6, outputs ±1..±7
            outs = []
            for j, th in enumerate(thr):
                L += [f"A_{tag}_c{j} [{ins[0]}] [{out}_d{j}] cmp_{tag}_{j}",
                      f".model cmp_{tag}_{j} adc_bridge(in_low={th} in_high={th} rise_delay={d:.4g} fall_delay={d:.4g})",
                      f"A_{tag}_f{j} {out}_d{j} clkq NULL NULL {out}_q{j} {out}_qn{j} ff_{tag}",
                      f"A_{tag}_a{j} [{out}_q{j}] [{out}_v{j}] da_{tag}"]
                outs.append(f"{out}_v{j}")
            L += [f".model ff_{tag} d_dff(clk_delay={d:.4g} set_delay={d:.4g} reset_delay={d:.4g})",
                  f".model da_{tag} dac_bridge(out_low=-1 out_high=1 t_rise={d:.4g} t_fall={d:.4g})",
                  f"A_{tag} [{' '.join(outs)}] {out} sq_{tag}",
                  f".model sq_{tag} summer(in_gain=[{' '.join(['1.0'] * len(outs))}])"]
        elif m == "dac":                                     # ideal DAC with the quantizer's levels
            L += [f"A_{tag} {ins[0]} {out} g_{tag}", f".model g_{tag} gain(gain=1)"]
        else:
            raise SpecError(f"unknown model {m!r} for {n}")
    dac = next(n for n in nodes if params.get(n, {}).get("model") == "dac")
    t_stop = (n_cycles + 1) * Ts
    L += [f".tran {Ts / 100:.6g} {t_stop:.6g} 0 {Ts / 50:.6g} uic", ".options method=gear", ".control", "run",
          f"wrdata OUT v({net[dac]}) {' '.join(f'v({x})' for x in states)}", "quit", ".endc", ".end"]
    return "\n".join(L) + "\n", net[dac], Ts


def build_pll_netlist(doc, sheet, R, mode, f_step=1e6, t_step_at=0.5e-6, t_stop=15e-6):
    """Linear phase-domain charge-pump PLL. mode "ac": open loop, cut at the phase detector's feedback input,
    which an AC source drives instead; the loop gain is L = -v(feedback node). mode "tran": closed loop, a
    reference frequency step of f_step at t_step_at; Vtune (the loop-filter node) is recorded."""
    params, ports, preds, nodes, net = _graph(doc, sheet, {"charge_pump": 1, "rc_loop_filter": 1, "vco_phase": 1,
                                                           "divider": 1, "phase_detector": 2})
    ref = next((p for p, v in ports.items() if v["model"] == "phase_source"), None)
    if ref is None:
        raise SpecError("the graph lacks the reference port")
    pd = next((n for n in nodes if params.get(n, {}).get("model") == "phase_detector"), None)
    if pd is None:
        raise SpecError("the graph lacks the phase detector")
    fb = [x for x in preds[pd] if x in set(params[pd].get("neg_from", []))]
    if ref not in preds[pd] or len(fb) != 1:
        raise SpecError(f"{pd} needs the reference and the feedback divider as inputs, graph gives {preds[pd]}")
    succ = defaultdict(list)
    for e in doc["signal_edges"]:
        succ[e["from"]].append(e["to"])
    L = [f"* behavioral netlist (PLL phase domain, {mode}): {sheet['name']}, R = {R:g} ohm",
         f"* parameters from {sheet['source']['paper']}"]
    if mode == "ac":
        L += [f"V_ref {net[ref]} 0 DC 0", "V_fbsrc n_fbsrc 0 DC 0 AC 1"]
        pd_in = [net[ref] if x == ref else "n_fbsrc" for x in preds[pd]]
    else:
        ramp = 2 * math.pi * f_step * (t_stop - t_step_at)
        L += [f"V_ref {net[ref]} 0 PWL(0 0 {t_step_at:.6g} 0 {t_stop:.6g} {ramp:.6g})"]
        pd_in = [net[x] for x in preds[pd]]
    _summer_gain(L, _ident(pd), pd_in, preds[pd], set(fb), net[pd])
    vtune = None
    for n in nodes:
        if n not in params or n == pd:
            continue
        p, m, out = params[n], params[n]["model"], net[n]
        ins = [net[x] for x in preds[n]]
        tag = _ident(n)
        if m == "charge_pump":
            lf = [x for x in succ[n] if params.get(x, {}).get("model") == "rc_loop_filter"]
            if len(lf) != 1:
                raise SpecError(f"{n} (charge_pump) must drive the loop filter, graph gives {succ[n]}")
            L.append(f"G_{tag} 0 {net[lf[0]]} {ins[0]} 0 {float(p['icp']) / (2 * math.pi):.6g}")
        elif m == "rc_loop_filter":
            if params.get(preds[n][0], {}).get("model") != "charge_pump":
                raise SpecError(f"{n} (loop filter) must be driven by the charge pump, graph gives {preds[n]}")
            L += [f"R_{tag} {out} {out}_c1 {R:g}", f"C1_{tag} {out}_c1 0 {float(p['c1']):.6g}",
                  f"C2_{tag} {out} 0 {float(p['c2']):.6g}", f"Rleak_{tag} {out} 0 1e12"]
            vtune = out
        elif m == "vco_phase":
            k = 2 * math.pi * float(p["kvco_hz_per_v"])
            L += [f"A_{tag} {ins[0]} {out} i_{tag}",
                  f".model i_{tag} int(gain={k:.6g} out_lower_limit=-1e15 out_upper_limit=1e15 out_ic=0)"]
        elif m == "divider":
            L += [f"A_{tag} {ins[0]} {out} g_{tag}", f".model g_{tag} gain(gain={1 / float(p['n']):.9g})"]
        else:
            raise SpecError(f"unknown model {m!r} for {n}")
    if vtune is None:
        raise SpecError("the graph lacks the loop filter")
    if mode == "ac":
        L += [".ac dec 200 1e3 1e9", ".control", "run", f"wrdata OUT v({net[fb[0]]})", "quit", ".endc", ".end"]
    else:
        L += [f".tran 1e-9 {t_stop:.6g} 0 2e-9", ".control", "run", f"wrdata OUT v({vtune})", "quit", ".endc", ".end"]
    return "\n".join(L) + "\n", vtune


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
