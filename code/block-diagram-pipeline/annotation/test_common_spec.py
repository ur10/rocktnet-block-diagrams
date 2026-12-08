"""Ground truth for the common test set (data/block_diagrams/test_common), written from the images.

Conventions (see annotation/GUIDE.md):
- block box: "D<k>" = detection k of annotation/draft_view.py (checked by eye), or an explicit box.
  shape: rect | triangle | circle | component (R, C, sources, gates drawn as symbols).
- edge: (from, to, evidence) with evidence "e" (arrowhead or port pin shows direction) or "i" (implied).
  One edge per driver->sink wire; parallel wires (differential pairs, 2-wire power connections)
  are separate edges. Supply connections are rails, never signal edges.
- port: (label as printed, kind, (x, y) wire end). Its id is the canonical name of the label.
- passive components appear only where they are on the signal path; supply filtering networks
  are omitted.
"""

SPEC = {
    # ------------------------------------------------------------------ handout Fig. 1(a)
    "tc01": dict(
        notes="Handout example; matches the handout's ground truth (blocks, edges, rails VCC/VEE). "
              "The op-amp triangle outline is not annotated as a subsystem, as in the handout.",
        blocks=[("B1", "Differential amplifier", "rect", "D2"), ("B2", "Voltage amplifier", "rect", "D1"),
                ("B3", "Output amplifier", "rect", "D0")],
        ports=[("Inverting input", "input", (103, 123)), ("Non-inverting input", "input", (103, 315)),
               ("Output", "output", (549, 219))],
        edges=[("IN_MINUS", "B1", "i"), ("IN_PLUS", "B1", "i"), ("B1", "B2", "i"), ("B2", "B3", "i"),
               ("B3", "OUT", "i")],
        rails=[("+V_CC", ["B1", "B2", "B3"]), ("-V_EE", ["B1", "B2", "B3"])],
    ),
    # ------------------------------------------------------------------ handout Fig. 1(b)
    "tc02": dict(
        notes="Datasheet-style TIA with AGC. Functional-level annotation: the 220-ohm/capacitor supply "
              "filter is omitted; VCC_IN, VCC_OUT, GND are rails; Rf and the offset-cancellation current "
              "source are on the signal path. The voltage amplifier's differential outputs are two edges.",
        blocks=[("B1", "TIA", "triangle", (145, 246, 192, 293)),
                ("B2", "Voltage Amplifier", "triangle", (280, 246, 328, 293)),
                ("B3", "CML Output Buffer", "triangle", (383, 246, 431, 293)),
                ("B4", "AGC and DC Offset Cancellation", "rect", (236, 132, 311, 182)),
                ("B5", "Rf", "component", (160, 218, 179, 232)),
                ("B6", None, "component", (98, 291, 121, 314))],
        ports=[("IN", "input", (62, 270)), ("OUT+", "output", (470, 258)), ("OUT-", "output", (472, 281)),
               ("RSSI_IB", "output", (474, 143)), ("RSSI_EB", "output", (472, 360)),
               ("FILTER1/2", "inout", (63, 142))],
        edges=[("IN", "B1", "e"), ("B1", "B2", "e"), ("B1", "B5", "i"), ("B5", "B1", "i"),
               ("B2", "B3", "e"), ("B2", "B3", "e"), ("B2", "B4", "e"), ("B2", "B4", "e"),
               ("B4", "B5", "e"), ("B4", "B6", "e"), ("B6", "B1", "i"), ("B6", "RSSI_EB", "e"),
               ("B4", "RSSI_IB", "e"), ("B3", "OUT+", "e"), ("B3", "OUT-", "e")],
        rails=[("VCC_IN", ["B1"]), ("VCC_OUT", ["B2", "B3"]), ("GND", [])],
    ),
    # ------------------------------------------------------------------ arXiv 1607.05185 Fig. 1 (TDTL)
    "tc04": dict(
        blocks=[("B1", "Time Delay", "rect", "D5"), ("B2", "S/H 1", "rect", "D4"), ("B3", "S/H 2", "rect", "D0"),
                ("B4", "DCO", "rect", "D1"), ("B5", "Loop Filter", "rect", "D3"),
                ("B6", "tan^-1 (Y/X)", "rect", "D2")],
        ports=[("Input Signal", "input", (50, 130)), ("Output Signal", "output", (452, 178))],
        edges=[("INPUT_SIGNAL", "B1", "e"), ("INPUT_SIGNAL", "B3", "e"), ("B1", "B2", "e"), ("B2", "B6", "e"),
               ("B3", "B6", "e"), ("B6", "B5", "e"), ("B5", "B4", "e"), ("B5", "OUTPUT_SIGNAL", "e"),
               ("B4", "B2", "e"), ("B4", "B3", "e")],
    ),
    # ------------------------------------------------------------------ arXiv 1802.07159 Fig. 8
    "tc05": dict(
        notes="Power-flow diagram: every two-wire connection is two parallel edges; directions implied "
              "by the source on the left and the load on the right.",
        blocks=[("B1", "V_in1", "component", (66, 172, 110, 197)), ("B2", "Converter 1", "rect", "D3"),
                ("B3", "Converter 2", "rect", "D2"), ("B4", "Load", "rect", "D0")],
        ports=[],
        edges=[("B1", "B2", "i"), ("B1", "B2", "i"), ("B2", "B3", "i"), ("B2", "B3", "i"),
               ("B3", "B4", "i"), ("B3", "B4", "i")],
    ),
    # ------------------------------------------------------------------ arXiv 2001.03553 Fig. 4 (CDR)
    "tc06": dict(
        notes="Gate-level CDR. Flip-flops are rect blocks, XOR gates and R/C are components. 'Clock' labels "
              "the VCO net (not a port); the clock edges carry mid-wire arrowheads, so they count as explicit. "
              "FF2.Q hops over FF4.Q's wire (crossing, not a junction).",
        blocks=[("B1", "F1", "rect", "D6"), ("B2", None, "rect", "D5"), ("B3", "F2", "rect", "D3"),
                ("B4", None, "rect", "D2"), ("B5", None, "component", (380, 42, 463, 105)),
                ("B6", None, "component", (380, 155, 460, 218)), ("B7", "Charge pump", "rect", "D4"),
                ("B8", "VCO", "circle", "D0"), ("B9", "\u03a3", "circle", "D1"),
                ("B10", "R", "component", (697, 127, 713, 195)), ("B11", "C", "component", (683, 222, 725, 236))],
        ports=[("Data", "input", (50, 62)), ("V_off", "input", (111, 248))],
        edges=[("DATA", "B1", "e"), ("DATA", "B9", "i"), ("V_OFF", "B9", "e"), ("B9", "B3", "i"),
               ("B1", "B2", "i"), ("B1", "B5", "i"), ("B3", "B4", "i"), ("B2", "B6", "i"), ("B4", "B6", "i"),
               ("B4", "B5", "i"), ("B5", "B7", "e"), ("B6", "B7", "e"), ("B7", "B8", "e"), ("B7", "B10", "i"),
               ("B10", "B11", "i"), ("B8", "B1", "e"), ("B8", "B2", "e"), ("B8", "B3", "e"), ("B8", "B4", "e")],
        rails=[("GND", ["B11"])],
    ),
    # ------------------------------------------------------------------ arXiv 2305.12503 Fig. 1
    "tc07": dict(
        notes="Glucose sensor readout. Two dashed subsystems. PTBTA and TA currents sum at the I-V input "
              "(a net with two drivers). Control lines C1..Cp are four parallel edges.",
        blocks=[("B1", "Bandgap Reference Potentiostat", "rect", "D2"), ("B2", "Current-Conveyor", "rect", "D4"),
                ("B3", "PTBTA (G_m1)", "rect", "D3"), ("B4", "I-V (A)", "rect", "D1"), ("B5", "TA (G_m2)", "rect", "D0"),
                ("B6", "PTBTA Control Circuit", "rect", "D5"), ("B7", None, "component", (260, 483, 320, 557)),
                ("B8", "R_Z", "component", (585, 420, 606, 470))],
        subsystems=[("S1", "Glucose Sensor", (183, 440, 352, 637), ["B7"]),
                    ("S2", "Readout (PTIA) circuit", (363, 288, 1077, 636), ["B2", "B3", "B4", "B5", "B8"])],
        ports=[("S_1", "input", (618, 58)), ("S_2", "input", (653, 58)), ("S_3", "input", (680, 58)),
               ("S_n", "input", (768, 58)), ("V_O", "output", (1112, 369))],
        edges=[("S_1", "B6", "e"), ("S_2", "B6", "e"), ("S_3", "B6", "e"), ("S_n", "B6", "e"),
               ("B6", "B3", "e"), ("B6", "B3", "e"), ("B6", "B3", "e"), ("B6", "B3", "e"),
               ("B1", "B7", "e"), ("B7", "B2", "e"), ("B2", "B3", "e"), ("B2", "B8", "i"), ("B3", "B4", "e"),
               ("B5", "B4", "e"), ("B4", "B5", "e"), ("B4", "V_O", "e")],
        rails=[("GND", ["B7", "B8"])],
    ),
    # ------------------------------------------------------------------ arXiv 2311.06983 Fig. 28 (CTSD)
    "tc08": dict(
        notes="CIFB continuous-time sigma-delta modulator, signal-flow style. The '...' gaps stand for omitted "
              "stages and are annotated as continuous connections (I3 -> sum_n, x(t) -> c_n, DAC -> b_n).",
        blocks=[("S1", None, "circle", (54, 80, 76, 102)), ("S2", None, "circle", (176, 80, 200, 102)),
                ("S3", None, "circle", (297, 80, 320, 102)), ("S4", None, "circle", (460, 80, 483, 102)),
                ("A1", "a_1", "triangle", (92, 79, 113, 103)), ("A2", "a_2", "triangle", (214, 79, 235, 103)),
                ("A3", "a_3", "triangle", (335, 79, 356, 103)), ("A4", "a_n", "triangle", (499, 79, 520, 103)),
                ("I1", "1/s", "rect", "D4"), ("I2", "1/s", "rect", "D3"), ("I3", "1/s", "rect", "D2"),
                ("I4", "1/s", "rect", "D1"), ("Q", "Q", "rect", "D0"),
                ("SMP", None, "rect", (644, 66, 697, 114)),
                ("C1", "c_1", "triangle", (54, 41, 78, 64)), ("C2", "c_2", "triangle", (176, 41, 200, 64)),
                ("C3", "c_3", "triangle", (297, 41, 321, 64)), ("C4", "c_n", "triangle", (462, 41, 485, 64)),
                ("G1", "b_1", "triangle", (54, 117, 77, 140)), ("G2", "b_2", "triangle", (176, 117, 200, 140)),
                ("G3", "b_3", "triangle", (297, 117, 321, 140)), ("G4", "b_n", "triangle", (462, 117, 484, 140)),
                ("DAC", "DAC", "component", (531, 136, 605, 168))],
        orient={"C1": "d", "C2": "d", "C3": "d", "C4": "d", "G1": "u", "G2": "u", "G3": "u", "G4": "u"},
        ports=[("x(t)", "input", (62, 28)), ("y_SD[n]", "output", (726, 90)), ("f_s", "input", (670, 35))],
        edges=[("x(t)", "C1", "i"), ("x(t)", "C2", "i"), ("x(t)", "C3", "i"), ("x(t)", "C4", "i"),
               ("C1", "S1", "e"), ("C2", "S2", "e"), ("C3", "S3", "e"), ("C4", "S4", "e"),
               ("G1", "S1", "e"), ("G2", "S2", "e"), ("G3", "S3", "e"), ("G4", "S4", "e"),
               ("DAC", "G1", "i"), ("DAC", "G2", "i"), ("DAC", "G3", "i"), ("DAC", "G4", "i"),
               ("S1", "A1", "e"), ("S2", "A2", "e"), ("S3", "A3", "e"), ("S4", "A4", "e"),
               ("A1", "I1", "e"), ("A2", "I2", "e"), ("A3", "I3", "e"), ("A4", "I4", "e"),
               ("I1", "S2", "e"), ("I2", "S3", "e"), ("I3", "S4", "e"), ("I4", "Q", "e"), ("Q", "SMP", "e"),
               ("SMP", "y_SD[n]", "e"), ("SMP", "DAC", "i"), ("f_s", "SMP", "i")],
    ),
    # ------------------------------------------------------------------ arXiv 2505.09172 Fig. 2 (SAR ADC)
    "tc09": dict(
        notes="CDAC / Pre-amplifier / Comparator are captions. The pre-amplifier's differential outputs are two "
              "edges; SAR feedback to the S/H switches is two control edges.",
        blocks=[("B1", "SW_S/H", "component", (85, 103, 129, 145)), ("B2", "DAC_p", "rect", "D4"),
                ("B3", "DAC_n", "rect", "D0"), ("B4", "Pre-amplifier", "triangle", "D2"),
                ("B5", "Comparator", "triangle", "D3"), ("B6", "SAR", "rect", "D1")],
        ports=[("V_in", "input", (56, 114)), ("V_ip", "input", (56, 139)), ("Code", "output", (652, 112))],
        edges=[("V_in", "B1", "i"), ("V_ip", "B1", "i"), ("B1", "B2", "i"), ("B1", "B3", "i"), ("B2", "B4", "i"),
               ("B3", "B4", "i"), ("B4", "B5", "i"), ("B4", "B5", "i"), ("B5", "B6", "e"), ("B6", "Code", "e"),
               ("B6", "B1", "e"), ("B6", "B1", "e")],
    ),
    # ------------------------------------------------------------------ arXiv 2511.06580 Fig. 5
    "tc10": dict(
        notes="Transducers (four drawn, more implied by the ellipsis) are component blocks. 'Transducer', "
              "'Signal Reconstruction', 'Image Reconstruction' are captions; ASIC is a subsystem. The output "
              "image is the output port 'Image'.",
        blocks=[("T1", None, "component", (38, 90, 105, 110)), ("T2", None, "component", (38, 128, 105, 148)),
                ("T3", None, "component", (38, 226, 105, 246)), ("T4", None, "component", (38, 263, 105, 284)),
                ("B1", "AFE", "triangle", "D5"), ("B2", "MVM SAR ADC", "rect", "D3"),
                ("B3", "1st Method FISTA 2nd Method INR-based", "rect", "D6"),
                ("B4", "Universal backpropagation", "rect", "D0")],
        subsystems=[("S1", "ASIC", (247, 66, 697, 312), ["B1", "B2"])],
        ports=[("Image", "output", (1340, 186))],
        edges=[("T1", "B1", "e"), ("T2", "B1", "e"), ("T3", "B1", "e"), ("T4", "B1", "e"), ("B1", "B2", "e"),
               ("B2", "B3", "e"), ("B2", "B3", "e"), ("B3", "B4", "e"), ("B3", "B4", "e"), ("B4", "Image", "e")],
    ),
    # ------------------------------------------------------------------ Wikimedia Commons (free licenses)
    "tc12": dict(
        blocks=[("B1", "PFD", "rect", "D4"), ("B2", "Analog Filter", "rect", "D3"), ("B3", "VCO", "rect", "D1"),
                ("B4", "Frequency divider", "rect", "D2")],
        subsystems=[("S1", "Analog PLL", "D0", ["B1", "B2", "B3", "B4"])],
        ports=[("Input", "input", (40, 129)), ("Output", "output", (908, 145))],
        edges=[("Input", "B1", "e"), ("B1", "B2", "e"), ("B2", "B3", "e"), ("B3", "Output", "e"), ("B3", "B4", "e"),
               ("B4", "B1", "e")],
    ),
    "tc13": dict(
        notes="Freq. Control enters through a hollow bus arrow.",
        blocks=[("B1", "Counter + TDC", "rect", "D2"), ("B2", "Digital operator", "rect", "D1"), ("B3", "DCO", "rect", "D3")],
        subsystems=[("S1", "All Digital PLL", "D0", ["B1", "B2", "B3"])],
        ports=[("Input", "input", (40, 128)), ("Output", "output", (910, 146)), ("Freq. Control", "input", (258, 330))],
        edges=[("Input", "B1", "e"), ("B1", "B2", "e"), ("B2", "B3", "e"), ("B3", "Output", "e"), ("B3", "B1", "e"),
               ("Freq. Control", "B1", "e")],
    ),
    "tc14": dict(
        notes="Block names are captions above icon-filled boxes (the icons ~, ÷m, phase, filter, vco, ÷n are not labels). "
              "'Frequency Control Word' annotates the FCW bus arrow.",
        blocks=[("B1", "Master Oscillator", "rect", "D4"), ("B2", "Fixed Counter", "rect", "D6"),
                ("B3", "Phase Comparator", "rect", "D3"), ("B4", "Lowpass Filter", "rect", "D2"),
                ("B5", "Voltage Controlled Oscillator", "rect", "D5"), ("B6", "Programmable Counter", "rect", "D1"),
                ("B7", "Frequency Selection Logic", "rect", "D0")],
        subsystems=[("S1", "FREQUENCY SYNTHESIZER", (233, 79, 1098, 559), ["B2", "B3", "B4", "B5", "B6"])],
        ports=[("f_o", "output", (1182, 254))],
        edges=[("B1", "B2", "i"), ("B2", "B3", "e"), ("B3", "B4", "i"), ("B4", "B5", "i"), ("B5", "f_o", "e"),
               ("B5", "B6", "e"), ("B6", "B3", "e"), ("B7", "B6", "e")],
    ),
    "tc15": dict(
        notes="Names are captions above icon blocks.",
        blocks=[("B1", "Phase comparator", "rect", "D2"), ("B2", "Loop filter", "rect", "D1"),
                ("B3", "Voltage controlled oscillator", "rect", "D0")],
        ports=[("V_i", "input", (70, 405)), ("V_o", "output", (1205, 405))],
        edges=[("V_i", "B1", "e"), ("B1", "B2", "i"), ("B2", "B3", "i"), ("B3", "V_o", "i"), ("B3", "B1", "e")],
    ),
    "tc16": dict(
        notes="Antenna is a component block. 'IF Amplifier & Filter' spans the IF filter and IF amplifier; it is "
              "assigned to the filter. The audio amplifier's unlabeled output arrow is not annotated as a port.",
        blocks=[("B1", None, "component", (124, 37, 188, 90)), ("B2", "RF Filter", "rect", "D6"),
                ("B3", "Mixer", "circle", "D10"), ("B4", "IF Amplifier & Filter", "rect", "D5"),
                ("B5", None, "triangle", "D7"), ("B6", "Demodulator", "rect", "D3"), ("B7", "Audio Amplifier", "triangle", "D4"),
                ("B8", "Master Oscillator", "rect", "D0"), ("B9", "Frequency Synthesizer", "rect", "D1"),
                ("B10", "Channel Selection Logic", "rect", "D2")],
        ports=[],
        edges=[("B1", "B2", "i"), ("B2", "B3", "e"), ("B3", "B4", "i"), ("B4", "B5", "i"), ("B5", "B6", "i"),
               ("B6", "B7", "i"), ("B8", "B9", "e"), ("B9", "B3", "e"), ("B9", "B2", "e"), ("B10", "B9", "e")],
    ),
    "tc17": dict(
        notes="The SAR-to-DAC bus is five drawn bit lines (D_N-1, D_N-2, D_2, D_1, D_0; the gap implies more).",
        blocks=[("B1", "SAR", "rect", "D5"), ("B2", "DAC", "rect", "D2"), ("B3", "S/H", "rect", "D0"),
                ("B4", "Comparator", "triangle", "D1")],
        ports=[("Clock", "input", (150, 113)), ("EOC", "output", (852, 86)), ("V_REF", "input", (150, 437)),
               ("V_IN", "input", (352, 789))],
        edges=[("Clock", "B1", "e"), ("B1", "EOC", "e"), ("B1", "B2", "e"), ("B1", "B2", "e"), ("B1", "B2", "e"),
               ("B1", "B2", "e"), ("B1", "B2", "e"), ("V_REF", "B2", "i"), ("V_IN", "B3", "i"), ("B3", "B4", "i"),
               ("B2", "B4", "i"), ("B4", "B1", "e")],
    ),
    "tc18": dict(
        notes="Gradient-filled boxes without outlines; boxes given by hand.",
        blocks=[("B1", "Input rectifier and filter", "rect", (107, 22, 299, 171)),
                ("B2", "Inverter \"Chopper\"", "rect", (384, 22, 576, 171)),
                ("B3", "Output Transformer", "rect", (661, 22, 853, 171)),
                ("B4", "Output rectifier and filter", "rect", (938, 22, 1130, 171)),
                ("B5", "Chopper controller", "rect", (384, 246, 576, 395))],
        ports=[("Mains Input", "input", (20, 117)), ("DC Output", "output", (1247, 138))],
        edges=[("Mains Input", "B1", "e"), ("B1", "B2", "e"), ("B2", "B3", "e"), ("B3", "B4", "e"),
               ("B4", "DC Output", "e"), ("B4", "B5", "e"), ("B5", "B2", "e")],
    ),
    "tc19": dict(
        notes="Antenna and speaker are component blocks; 'IF Amplifier & Filter' is assigned to the filter.",
        blocks=[("B1", None, "component", (17, 47, 90, 108)), ("B2", "RF Amplifier", "triangle", "D5"),
                ("B3", "Mixer", "circle", "D9"), ("B4", "IF Amplifier & Filter", "rect", "D3"),
                ("B5", None, "triangle", "D6"), ("B6", "Demodulator", "rect", "D2"),
                ("B7", "Audio Amplifier", "triangle", "D4"), ("B8", None, "component", (1202, 128, 1262, 226)),
                ("B9", "Local Oscillator", "rect", "D0")],
        ports=[],
        edges=[("B1", "B2", "i"), ("B2", "B3", "e"), ("B3", "B4", "i"), ("B4", "B5", "i"), ("B5", "B6", "i"),
               ("B6", "B7", "i"), ("B7", "B8", "i"), ("B9", "B3", "e")],
    ),
    "tc20": dict(
        notes="The dashed line from the RF filter to the 1st local oscillator is ganged tuning (mechanical), not a "
              "signal edge. 'IF Amplifier & Filter' captions are assigned to the filters.",
        blocks=[("B1", None, "component", (10, 30, 55, 72)), ("B2", "RF Filter", "rect", "D9"),
                ("B3", "RF Amplifier", "triangle", "D8"), ("B4", "1st Mixer", "circle", "D12"),
                ("B5", "1st IF Amplifier & Filter", "rect", (430, 82, 498, 150)), ("B6", None, "triangle", "D10"),
                ("B7", "2nd Mixer", "circle", "D11"), ("B8", "2nd IF Amplifier & Filter", "rect", "D7"),
                ("B9", None, "triangle", "D6"), ("B10", "Demodulator", "rect", "D5"),
                ("B11", "Audio Amplifier", "triangle", "D4"), ("B12", None, "component", (1230, 86, 1265, 146)),
                ("B13", "1st Local Oscillator", "rect", "D2"), ("B14", "2nd Local Oscillator", "rect", "D1")],
        ports=[],
        edges=[("B1", "B2", "i"), ("B2", "B3", "i"), ("B3", "B4", "e"), ("B4", "B5", "i"), ("B5", "B6", "i"),
               ("B6", "B7", "e"), ("B7", "B8", "i"), ("B8", "B9", "i"), ("B9", "B10", "e"), ("B10", "B11", "i"),
               ("B11", "B12", "i"), ("B13", "B4", "e"), ("B14", "B7", "e")],
    ),
}
