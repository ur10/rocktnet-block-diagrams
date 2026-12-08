"""Abstract block-diagram specs: architecture templates and a random-graph generator.

A spec is layout-free: blocks (label, shape, row hint, flow direction), external ports, nets
(one driver, one or more sinks; sinks reached through a feedback path are marked), power rails
and subsystems. layout.py turns a spec into geometry; route.py draws the wires.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Block:
    id: str
    label: str | None
    shape: str = "rect"            # rect | triangle | circle
    row: int = 0                   # 0 = main signal row, +1 below, -1 above
    reverse: bool = False          # flows right-to-left (blocks on a feedback path)
    align: str | None = None       # place in the same column as this block
    glyph: str | None = None       # circle glyph: "sigma" | "plus" | "x"
    caption: str | None = None     # label drawn next to (not inside) the symbol


@dataclass
class Port:
    id: str                         # display label, e.g. "V_IN"
    kind: str                       # input | output


@dataclass
class Net:
    id: str
    driver: str                     # block id or port id
    sinks: list
    label: str | None = None
    feedback: set = field(default_factory=set)   # sinks reached through a feedback path
    signs: dict = field(default_factory=dict)    # sink -> "+" / "-" (summing nodes)


@dataclass
class Spec:
    name: str
    blocks: list
    ports: list
    nets: list
    subsystems: list = field(default_factory=list)   # (label, [block ids])
    rails: list = field(default_factory=list)        # (block id, name, "top" | "bottom")

    def block(self, bid):
        return next(b for b in self.blocks if b.id == bid)

    def net_from(self, driver):
        return next((n for n in self.nets if n.driver == driver), None)


class _B:
    """Small builder so templates read like the diagrams they describe."""

    def __init__(self, name, rng):
        self.rng, self.spec = rng, Spec(name, [], [], [])
        self._nb = self._nn = 0

    def pick(self, *opts):
        return opts[int(self.rng.integers(len(opts)))]

    def p(self, prob):
        return bool(self.rng.random() < prob)

    def blk(self, label, shape="rect", **kw):
        self._nb += 1
        b = Block(f"B{self._nb}", label, shape, **kw)
        self.spec.blocks.append(b)
        return b.id

    def port(self, label, kind):
        self.spec.ports.append(Port(label, kind))
        return label

    def net(self, driver, sinks, label=None, feedback=(), signs=None):
        self._nn += 1
        sinks = [sinks] if isinstance(sinks, str) else list(sinks)
        n = Net(f"N{self._nn}", driver, sinks, label, set(feedback), dict(signs or {}))
        self.spec.nets.append(n)
        return n

    def chain(self, nodes, labels=None):
        labels = labels or [None] * (len(nodes) - 1)
        return [self.net(a, b, lab) for a, b, lab in zip(nodes, nodes[1:], labels)]

    def sub(self, label, members):
        self.spec.subsystems.append((label, list(members)))

    def rail(self, bid, name, where="top"):
        self.spec.rails.append((bid, name, where))


# ----------------------------------------------------------------------------- templates
def pll(rng):
    t = _B("pll", rng)
    nodes = [t.port(t.pick("f_REF", "REF", "CLK_REF", "f_IN"), "input")]
    if t.p(0.4):
        nodes.append(t.blk(t.pick("Ref\nBuffer", "Buffer", "Ref.\nDivider")))
    pfd = t.blk(t.pick("PFD", "Phase-Freq.\nDetector", "Phase\nDetector"))
    cp = t.blk(t.pick("CP", "Charge\nPump", "Charge Pump"))
    lpf = t.blk(t.pick("LPF", "Loop\nFilter", "Loop Filter"))
    vco = t.blk(t.pick("VCO", "DCO", "Ring\nVCO", "LC-VCO"))
    nodes += [pfd, cp, lpf, vco]
    nets = t.chain(nodes)
    nets[-3].label = t.pick(None, "UP/DN", "UP, DN")
    nets[-2].label = t.pick(None, "I_CP")
    nets[-1].label = t.pick(None, "V_CTRL", "V_TUNE", "V_C")
    out = t.port(t.pick("f_OUT", "OUT", "CLK_OUT", "f_VCO"), "output")
    div = t.blk(t.pick("÷N", "÷N\nDivider", "Divider", "1/N", "Frequency\nDivider"), row=1, reverse=True, align=lpf)
    if t.p(0.4):
        buf = t.blk(t.pick("Buffer", "Output\nBuffer", "BUF"))
        t.net(vco, [buf, div], feedback=[div])
        t.net(buf, out)
    else:
        t.net(vco, [out, div], feedback=[div])
    t.net(div, pfd, t.pick(None, "f_DIV", "f_FB", "CLK_FB"), feedback=[pfd])
    if t.p(0.35):
        dsm = t.blk(t.pick("ΣΔ\nModulator", "ΔΣ\nMod.", "MASH"), row=2, reverse=True, align=div)
        t.net(t.port(t.pick("FCW", "N.F", "N_FRAC"), "input"), dsm)
        t.net(dsm, div, t.pick(None, "N[k]", "N_DIV"))
    if t.p(0.6):
        t.sub(t.pick("Analog Core", "Loop", "PLL Core"), [cp, lpf, vco])
    if t.p(0.3):
        t.rail(vco, t.pick("VDD", "V_DD", "AVDD"))
    return t.spec


def sigma_delta(rng):
    t = _B("sigma_delta", rng)
    order = int(t.pick(1, 2, 2, 3))
    x = t.port(t.pick("x[n]", "V_IN", "IN", "u"), "input")
    prev, sums, ints = x, [], []
    for k in range(order):
        s = t.blk("Σ" if t.p(0.5) else None, "circle", glyph=t.pick("sigma", "plus"))
        i = t.blk(t.pick(f"Integrator {k + 1}", f"INT{k + 1}", "∫", f"H_{k + 1}(z)"))
        t.net(prev, s, signs={s: "+"})
        t.net(s, i, t.pick(None, f"e_{k + 1}"))
        sums.append(s)
        ints.append(i)
        prev = i
    q = t.blk(t.pick("Quantizer", "Q", "ADC", "Comparator"))
    t.net(prev, q, t.pick(None, f"v_{order}"))
    y = t.port(t.pick("y[n]", "D_OUT", "OUT", "v"), "output")
    dac = t.blk(t.pick("DAC", "1-bit\nDAC", "Feedback\nDAC"), row=1, reverse=True, align=ints[-1])
    t.net(q, [y, dac], feedback=[dac])
    t.net(dac, sums, t.pick(None, "y_DAC"), feedback=sums, signs={s: "-" for s in sums})
    if t.p(0.5):
        t.sub(t.pick("Loop Filter", "Modulator", "Loop Filter H(z)"), sums + ints)
    return t.spec


def sar_adc(rng):
    t = _B("sar_adc", rng)
    vin = t.port(t.pick("V_IN", "IN", "V_IN+"), "input")
    sh = t.blk(t.pick("S/H", "T/H", "Sampler", "Bootstrap\nSwitch"))
    cmp_ = t.blk(t.pick("CMP", None, "Comp."), "triangle", caption=t.pick(None, "Comparator"))
    sar = t.blk(t.pick("SAR\nLogic", "SAR", "SAR Logic"))
    dac = t.blk(t.pick("CDAC", "DAC", "Cap DAC"), row=1, reverse=True, align=sar)
    t.net(vin, sh)
    t.net(sh, cmp_, t.pick(None, "V_SH", "V_S"))
    t.net(cmp_, sar, t.pick(None, "D_CMP", "COMP"))
    dout = t.port(t.pick("D_OUT", "D_OUT[11:0]", "OUT", "B[9:0]"), "output")
    t.net(sar, [dout, dac], feedback=[dac])
    t.net(dac, cmp_, t.pick(None, "V_DAC", "V_X"), feedback=[cmp_])
    if t.p(0.6):
        clk = t.blk(t.pick("Clock\nGenerator", "CLK Gen.", "Async\nClock"), row=-1, align=sar)
        t.net(clk, sar, t.pick(None, "CLK", "Φ"))
    if t.p(0.4):
        t.net(t.port(t.pick("V_REF", "REF"), "input"), dac)
    if t.p(0.4):
        t.sub(t.pick("Digital", "Digital Control", "Logic"), [sar])
    return t.spec


def ldo(rng):
    t = _B("ldo", rng)
    nodes = [t.port(t.pick("V_REF", "EN", "V_BG"), "input")]
    if t.p(0.5):
        nodes.append(t.blk(t.pick("Bandgap\nReference", "BGR", "Bandgap")))
    ea = t.blk(t.pick("EA", None, "OTA", "A_1"), "triangle", caption=t.pick(None, "Error Amp"))
    nodes.append(ea)
    if t.p(0.5):
        nodes.append(t.blk(t.pick("Buffer", "BUF", "Driver")))
    pas = t.blk(t.pick("Pass\nDevice", "Power\nPMOS", "Pass FET", "M_P"))
    nodes.append(pas)
    nets = t.chain(nodes)
    nets[-1].label = t.pick(None, "V_G", "V_GATE")
    vout = t.port(t.pick("V_OUT", "OUT", "V_LDO"), "output")
    fb = t.blk(t.pick("Feedback\nDivider", "R_1/R_2", "FB Network", "β"), row=1, reverse=True, align=pas)
    t.net(pas, [vout, fb], feedback=[fb])
    t.net(fb, ea, t.pick(None, "V_FB"), feedback=[ea])
    if t.p(0.35):
        cl = t.blk(t.pick("Current\nLimit", "OCP", "I-Sense"), row=-1, reverse=True, align=pas)
        t.net(pas, cl, t.pick(None, "I_SENSE"))
        t.net(cl, nodes[-2], t.pick(None, "LIM"), feedback=[nodes[-2]])
    if t.p(0.5):
        t.rail(pas, t.pick("VDD", "V_DD", "VBAT", "AVDD"))
    if t.p(0.4):
        t.sub(t.pick("Control Loop", "Error Amplifier"), [ea])
    return t.spec


def buck(rng):
    t = _B("buck", rng)
    vref = t.port(t.pick("V_REF", "REF"), "input")
    ea = t.blk(t.pick("EA", None, "G_m"), "triangle", caption=t.pick(None, "Error Amp"))
    comp = t.blk(t.pick("Compensator", "Type-II\nComp.", "Comp.\nNetwork"))
    pwm = t.blk(t.pick("PWM", None, "CMP"), "triangle", caption=t.pick(None, "PWM Comparator"))
    drv = t.blk(t.pick("Gate\nDriver", "Driver", "Dead-time\n& Driver"))
    pst = t.blk(t.pick("Power\nStage", "HS/LS\nSwitches", "Bridge"))
    lc = t.blk(t.pick("LC\nFilter", "L-C Filter", "Output\nFilter"))
    nets = t.chain([vref, ea, comp, pwm, drv, pst, lc])
    labels = [None, t.pick(None, "V_EA"), t.pick(None, "V_C"), t.pick(None, "D", "PWM"),
              t.pick(None, "HS/LS", "G_H, G_L"), t.pick(None, "V_SW", "V_X")]
    for n, lab in zip(nets, labels):
        n.label = lab
    fb = t.blk(t.pick("Feedback\nNetwork", "R_1/R_2", "FB"), row=1, reverse=True, align=drv)
    t.net(lc, [t.port(t.pick("V_OUT", "OUT"), "output"), fb], feedback=[fb])
    t.net(fb, ea, t.pick(None, "V_FB"), feedback=[ea])
    if t.p(0.7):
        osc = t.blk(t.pick("Oscillator", "OSC", "Clock"), row=-1, align=ea)
        ramp = t.blk(t.pick("Ramp\nGenerator", "Ramp Gen.", "Sawtooth"), row=-1, align=comp)
        t.net(osc, ramp, t.pick(None, "CLK"))
        t.net(ramp, pwm, t.pick(None, "V_RAMP"))
        if t.p(0.5):
            t.sub(t.pick("Controller IC", "Controller"), [ea, comp, pwm, drv, osc, ramp])
    elif t.p(0.5):
        t.sub(t.pick("Controller", "Control IC"), [ea, comp, pwm])
    if t.p(0.4):
        t.rail(pst, t.pick("VDD", "V_BAT", "PVDD"))
    return t.spec


def receiver(rng):
    t = _B("receiver", rng)
    nodes = [t.port(t.pick("RF_IN", "RF IN", "ANT", "IN"), "input")]
    if t.p(0.5):
        nodes.append(t.blk(t.pick("BPF", "SAW", "Filter")))
    lna = t.blk(t.pick("LNA", None), "triangle", caption=t.pick(None, "LNA"))
    nodes.append(lna)
    if t.p(0.65):                                    # single path
        mix = t.blk(None, "circle", glyph="x", caption=t.pick(None, "Mixer"))
        lpf = t.blk(t.pick("LPF", "BB Filter", "IF\nFilter", "BPF"))
        nodes += [mix, lpf]
        vga = t.blk(t.pick("VGA", "PGA", None), "triangle") if t.p(0.7) else None
        if vga:
            nodes.append(vga)
        adc = t.blk(t.pick("ADC", "Σ-Δ ADC"))
        nodes.append(adc)
        t.chain(nodes)
        t.spec.net_from(lna).label = t.pick(None, "V_RF")
        t.net(t.blk(t.pick("LO", "LO\nGenerator", "Synth.", "PLL"), row=1, align=mix), mix, t.pick(None, "LO", "f_LO"))
        out = t.port(t.pick("D_OUT", "OUT", "DATA"), "output")
        if t.p(0.5):
            dsp = t.blk(t.pick("DSP", "Digital\nBaseband", "Decimation"))
            t.net(adc, dsp, t.pick(None, "D[9:0]"))
            if vga and t.p(0.6):
                agc = t.blk(t.pick("AGC", "Gain\nControl", "RSSI/AGC"), row=1, reverse=True, align=adc)
                t.net(dsp, [out, agc], feedback=[agc])
                t.net(agc, vga, t.pick(None, "G_CTRL", "GAIN"), feedback=[vga])
            else:
                t.net(dsp, out)
        else:
            t.net(adc, out)
        if t.p(0.5):
            t.sub(t.pick("RF Front-End", "RF FE", "Front End"), nodes[1:nodes.index(mix) + 1])
    else:                                            # I/Q receiver: fan-out into two mixers
        t.chain(nodes)
        mi = t.blk(None, "circle", glyph="x", row=-1)
        mq = t.blk(None, "circle", glyph="x", row=1)
        li, lq = t.blk(t.pick("LPF", "BB Filter"), row=-1), t.blk(t.pick("LPF", "BB Filter"), row=1)
        ai, aq = t.blk("ADC", row=-1), t.blk("ADC", row=1)
        t.net(lna, [mi, mq], t.pick(None, "V_RF"))
        t.chain([mi, li, ai])
        t.chain([mq, lq, aq])
        t.net(ai, t.port("I", "output"))
        t.net(aq, t.port("Q", "output"))
        lo = t.blk(t.pick("0°/90°", "Quadrature\nLO", "÷2 / IQ"), row=0, align=mi)
        t.net(lo, mi, t.pick(None, "LO_I"))
        t.net(lo, mq, t.pick(None, "LO_Q"))
    return t.spec


def transmitter(rng):
    t = _B("transmitter", rng)
    din = t.port(t.pick("D_IN", "DATA", "BB_IN"), "input")
    dac = t.blk(t.pick("DAC", "TX DAC"))
    lpf = t.blk(t.pick("LPF", "Reconstruction\nFilter", "BB Filter"))
    mix = t.blk(None, "circle", glyph="x", caption=t.pick(None, "Up-Mixer", "Mixer"))
    nodes = [din, dac, lpf, mix]
    if t.p(0.5):
        nodes.append(t.blk(t.pick("DA", "Driver", None), "triangle"))
    pa = t.blk(t.pick("PA", None), "triangle", caption=t.pick(None, "PA"))
    nodes.append(pa)
    t.chain(nodes)
    t.net(pa, t.port(t.pick("RF_OUT", "OUT", "ANT"), "output"))
    t.net(t.blk(t.pick("LO", "Synth.", "PLL"), row=1, align=mix), mix, t.pick(None, "LO", "f_LO"))
    if t.p(0.4):
        t.rail(pa, t.pick("VDD", "V_DD,PA", "VCC"))
    if t.p(0.4):
        t.sub(t.pick("RF Transmitter", "TX Chain"), nodes[1:])
    return t.spec


def tia_agc(rng):
    t = _B("tia_agc", rng)
    i_in = t.port(t.pick("IN", "I_IN", "PD"), "input")
    tia = t.blk(t.pick("TIA", None), "triangle", caption=t.pick(None, "TIA"))
    va = t.blk(t.pick("VA", None, "LA"), "triangle", caption=t.pick(None, "Voltage Amplifier", "Limiting Amp"))
    ob = t.blk(t.pick("BUF", None), "triangle", caption=t.pick(None, "Output Buffer", "CML Buffer"))
    t.chain([i_in, tia, va])
    agc = t.blk(t.pick("AGC", "AGC and DC\nOffset Cancel.", "Offset\nCancellation"), row=-1, reverse=True, align=va)
    t.net(va, [ob, agc], feedback=[agc])
    t.net(ob, t.port(t.pick("OUT", "OUT+", "V_OUT"), "output"))
    t.net(agc, tia, t.pick(None, "V_AGC", "G_CTRL"), feedback=[tia])
    if t.p(0.4):
        t.net(agc, t.port(t.pick("RSSI", "RSSI_OUT"), "output"))
    if t.p(0.5):
        t.rail(tia, t.pick("VCC", "VCC_IN", "VDD"))
    if t.p(0.4):
        t.sub(t.pick("Receiver IC", "TIA Chip", "Front-End"), [tia, va, ob, agc])
    return t.spec


def multistage_amp(rng):
    """Handout Fig. 1(a): differential input stage, gain stage, output stage inside one subsystem."""
    t = _B("multistage_amp", rng)
    inm = t.port(t.pick("Inverting input", "IN-", "V_IN-", "INN"), "input")
    inp = t.port(t.pick("Non-inverting input", "IN+", "V_IN+", "INP"), "input")
    s1 = t.blk(t.pick("Differential\namplifier", "Diff.\nStage", "Input\nStage", "G_m1"))
    s2 = t.blk(t.pick("Voltage\namplifier", "Gain\nStage", "Second\nStage", "G_m2"))
    s3 = t.blk(t.pick("Output\namplifier", "Output\nStage", "Class-AB\nOutput", "Buffer"))
    t.net(inm, s1)
    t.net(inp, s1)
    t.chain([s1, s2, s3])
    out = t.port(t.pick("Output", "OUT", "V_OUT"), "output")
    members = [s1, s2, s3]
    if t.p(0.4):
        cc = t.blk(t.pick("C_C", "Miller\nComp.", "Comp."), row=-1, reverse=True, align=s2)
        t.net(s3, [out, cc], feedback=[cc])
        t.net(cc, s2, feedback=[s2])
        members.append(cc)
    else:
        t.net(s3, out)
    t.sub(t.pick("Op Amp", "Amplifier", "OTA"), members)
    if t.p(0.7):
        t.rail(s2, t.pick("+V_CC", "VCC", "VDD"), "top")
        t.rail(s2, t.pick("-V_EE", "VEE", "VSS"), "bottom")
    return t.spec


def cdr(rng):
    t = _B("cdr", rng)
    din = t.port(t.pick("D_IN", "DATA_IN", "RX_IN"), "input")
    pd = t.blk(t.pick("PD", "Phase\nDetector", "Bang-Bang\nPD", "Alexander\nPD"))
    cp = t.blk(t.pick("CP", "V/I", "Charge\nPump"))
    lf = t.blk(t.pick("LF", "Loop\nFilter"))
    vco = t.blk(t.pick("VCO", "DCO"))
    t.chain([din, pd, cp, lf, vco])
    rt = t.blk(t.pick("Retimer", "DFF", "Decision\nCircuit"), row=-1, align=cp)
    t.net(pd, rt, t.pick(None, "D_RT"))
    t.net(rt, t.port(t.pick("D_OUT", "DATA_OUT", "RX_OUT"), "output"))
    t.net(vco, [t.port(t.pick("CLK_OUT", "CLK"), "output"), pd], t.pick(None, "CLK"), feedback=[pd])
    return t.spec


TEMPLATES = {f.__name__: f for f in (pll, sigma_delta, sar_adc, ldo, buck, receiver, transmitter,
                                     tia_agc, multistage_amp, cdr)}

RANDOM_LABELS = [
    "Filter", "Buffer", "Amp", "Gain\nStage", "Integrator", "Comparator", "Driver", "Detector", "Decoder",
    "Encoder", "Latch", "MUX", "DEMUX", "Counter", "Calibration", "Bias\nGen.", "Ref.\nGen.", "Level\nShifter",
    "Sampler", "Equalizer", "CTLE", "DFE", "Serializer", "Deserializer", "Clock\nGen.", "Phase\nInterp.",
    "Delay\nLine", "Limiter", "Rectifier", "Peak\nDetector", "Logic", "Controller", "FSM", "DSP", "Regulator",
    "Oscillator", "Divider", "Prescaler", "Attenuator", "Sensor", "Chopper", "Demodulator", "Modulator",
    "Track &\nHold", "Quantizer", "DEM", "DWA", "PGA", "TDC", "DTC", "Phase\nRotator", "Duty-Cycle\nCorr.",
    "Bandgap", "LDO", "Envelope\nDetector", "Squarer", "H(s)", "K_VCO/s", "1/N", "β", "A_v", "G_m",
]
RANDOM_PORTS_IN = ["IN", "V_IN", "x(t)", "CLK", "REF", "EN", "D_IN", "I_IN", "SENSE", "V_CM", "TRIG"]
RANDOM_PORTS_OUT = ["OUT", "V_OUT", "y(t)", "D_OUT", "CLK_OUT", "FLAG", "READY", "I_OUT", "DATA"]


def random_graph(rng):
    """Random chain with forward signal flow, feedback paths through lower rows and a side input."""
    t = _B("random_graph", rng)
    n = int(rng.integers(3, 8))
    labels = [str(s) for s in rng.choice(RANDOM_LABELS, size=n + 4, replace=False)]
    main = []
    for i in range(n):
        shape = t.pick("rect", "rect", "rect", "rect", "triangle", "circle") if i > 0 else "rect"
        lab = labels[i] if shape != "circle" else ("Σ" if t.p(0.4) else None)
        main.append(t.blk(lab, shape, glyph=t.pick("sigma", "plus", "x") if shape == "circle" else None))
    t.net(t.port(str(rng.choice(RANDOM_PORTS_IN)), "input"), main[0])
    for a, b in zip(main, main[1:]):
        t.net(a, b, t.pick(None, None, "V_" + t.pick("A", "B", "X", "1", "2", "M"), "S_" + t.pick("1", "2", "3")))
    out_net = t.net(main[-1], t.port(str(rng.choice(RANDOM_PORTS_OUT)), "output"))
    for k in range(int(rng.integers(0, 3)) if n >= 3 else 0):
        j = int(rng.integers(2, n))
        i = int(rng.integers(0, j - 1))
        fbb = t.blk(labels[n + k], row=1 + k % 2, reverse=True, align=main[(i + j) // 2])
        drv = out_net if j == n - 1 else t.spec.net_from(main[j])
        if drv is not None and t.p(0.7):
            drv.sinks.append(fbb)
            drv.feedback.add(fbb)
        else:
            t.net(main[j], fbb, feedback=[fbb])
        t.net(fbb, main[i], t.pick(None, "V_FB", "FB", f"C_{k + 1}"), feedback=[main[i]])
    if t.p(0.5) and n >= 2:
        tgt = main[int(rng.integers(1, n))]
        side = t.blk(t.pick("Clock\nGen.", "Bias", "Ref.", "Control", "Calib."), row=-1, align=tgt)
        t.net(side, tgt, t.pick(None, "CLK", "I_B", "CAL"))
    if t.p(0.4) and n >= 3:
        i = int(rng.integers(0, n - 2))
        t.sub(t.pick("Core", "Analog Front-End", "Loop", "Digital", "Signal Path"), main[i:i + int(rng.integers(2, 4))])
    if t.p(0.3):
        t.rail(main[int(rng.integers(0, n))], t.pick("VDD", "V_DD", "AVDD", "VCC"))
    return t.spec


def sample_spec(rng, template=None, p_random=0.3):
    if template is None:
        template = "random_graph" if rng.random() < p_random else str(rng.choice(sorted(TEMPLATES)))
    fn = random_graph if template == "random_graph" else TEMPLATES[template]
    return sanitize(fn(rng))


def sanitize(spec):
    """Drop unknown/duplicate sinks, empty nets, duplicate port labels; circles take at most 3 inputs."""
    uniq, seen = [], set()
    for p in spec.ports:
        if p.id not in seen:
            uniq.append(p)
            seen.add(p.id)
    spec.ports = uniq
    ids = {b.id for b in spec.blocks} | {p.id for p in spec.ports}
    for n in spec.nets:
        keep = []
        for s in n.sinks:
            if s in ids and s not in keep and s != n.driver:
                keep.append(s)
        n.sinks = keep
    for b in spec.blocks:
        if b.shape == "circle":
            for extra in [n for n in spec.nets if b.id in n.sinks][3:]:
                extra.sinks.remove(b.id)
    spec.nets = [n for n in spec.nets if n.sinks and n.driver in ids]
    return spec
