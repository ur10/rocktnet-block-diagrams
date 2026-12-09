"""Ground truth for the simulation case studies (data/block_diagrams/sim_cases), written from the images.

Same conventions as annotation/test_common_spec.py. Boxes are explicit pixel boxes (x0, y0, x1, y1).
A subsystem's members may include other subsystems (nesting).
"""

SPEC = {
    # ------------------------------------------------------------------ arXiv 2104.13618 Fig. 2 (CRFF modulator)
    "sc01": dict(
        notes="Fifth-order CRFF delta-sigma modulator, signal-flow style. The coloured dashed regions group the "
              "coefficient triangles by name (g1,g2 / c1..c5 / a1..a5) and are legends, not subsystems; only b1 "
              "and b6 are printed next to their triangles. Integrators are the green boxes (legend 'Integrators'). "
              "Feedforward taps: integrator k output -> a_k (bottom yellow triangle = a1). Resonator feedback: "
              "integrator 3 -> g1 -> summer 2, integrator 5 -> g2 -> summer 4. Summers 3 and 5 have one drawn input.",
        blocks=[("SUM1", None, "circle", (74, 98, 96, 118)), ("INT1", None, "rect", (101, 100, 131, 116)),
                ("C2", None, "triangle", (138, 96, 156, 118)), ("SUM2", None, "circle", (164, 98, 184, 118)),
                ("INT2", None, "rect", (190, 100, 219, 116)), ("C3", None, "triangle", (226, 96, 244, 118)),
                ("SUM3", None, "circle", (251, 97, 272, 118)), ("INT3", None, "rect", (276, 100, 305, 116)),
                ("C4", None, "triangle", (310, 96, 328, 118)), ("SUM4", None, "circle", (335, 96, 358, 119)),
                ("INT4", None, "rect", (362, 100, 391, 116)), ("C5", None, "triangle", (398, 96, 416, 118)),
                ("SUM5", None, "circle", (424, 98, 444, 118)), ("INT5", None, "rect", (448, 100, 477, 116)),
                ("A1", None, "triangle", (482, 214, 502, 238)), ("A2", None, "triangle", (482, 184, 502, 208)),
                ("A3", None, "triangle", (482, 156, 502, 178)), ("A4", None, "triangle", (482, 126, 502, 148)),
                ("A5", None, "triangle", (482, 96, 502, 120)), ("SUMQ", None, "circle", (508, 95, 537, 122)),
                ("ADC", "ADC", "rect", (570, 82, 608, 112)), ("DAC", "DAC", "rect", (322, 230, 360, 262)),
                ("B1", "b1", "triangle", (74, 62, 96, 80)), ("B6", "b6", "triangle", (510, 62, 532, 80)),
                ("C1", None, "triangle", (74, 170, 98, 196)),
                ("G1", None, "triangle", (256, 58, 274, 80)), ("G2", None, "triangle", (410, 58, 428, 80))],
        orient={"C2": "r", "C3": "r", "C4": "r", "C5": "r", "A1": "r", "A2": "r", "A3": "r", "A4": "r", "A5": "r",
                "B1": "d", "B6": "d", "C1": "u", "G1": "l", "G2": "l"},
        ports=[("INPUT", "input", (50, 48)), ("OUTPUT", "output", (636, 95))],
        edges=[("INPUT", "B1", "e"), ("INPUT", "B6", "e"),
               ("B1", "SUM1", "e"), ("C1", "SUM1", "e"), ("DAC", "C1", "i"),
               ("SUM1", "INT1", "i"), ("INT1", "C2", "i"), ("C2", "SUM2", "e"), ("G1", "SUM2", "i"),
               ("SUM2", "INT2", "i"), ("INT2", "C3", "i"), ("C3", "SUM3", "e"),
               ("SUM3", "INT3", "i"), ("INT3", "C4", "i"), ("INT3", "G1", "i"), ("C4", "SUM4", "e"),
               ("G2", "SUM4", "i"),
               ("SUM4", "INT4", "i"), ("INT4", "C5", "i"), ("C5", "SUM5", "e"),
               ("SUM5", "INT5", "i"), ("INT5", "A5", "i"), ("INT5", "G2", "i"),
               ("INT1", "A1", "i"), ("INT2", "A2", "i"), ("INT3", "A3", "i"), ("INT4", "A4", "i"),
               ("A1", "SUMQ", "e"), ("A2", "SUMQ", "e"), ("A3", "SUMQ", "e"), ("A4", "SUMQ", "e"),
               ("A5", "SUMQ", "e"), ("B6", "SUMQ", "e"),
               ("SUMQ", "ADC", "e"), ("ADC", "OUTPUT", "e"), ("ADC", "DAC", "e")],
    ),
    # ------------------------------------------------------------------ arXiv 2608.19473 Fig. 1 (PSEC6)
    "sc02": dict(
        notes="Chip-level diagram with nested subsystems: PSEC6 contains the 10.24 GHz PLL and 'Channel x8', which "
              "contains Trigger Generation. The colour legend at the top is not part of the circuit. The impedance-"
              "matched termination is a shunt to ground, not on the signal path, so it is omitted. The double-headed "
              "SPI arrow is annotated as one edge into Digital Control. The 5 GHz clock from the divide-by-2 and the "
              "input signal each fan out to all five banks; the bank outputs share one wire up to Readout Logic.",
        blocks=[("B1", "Digital Control", "rect", (178, 266, 366, 388)),
                ("B2", "Discriminator", "rect", (624, 410, 824, 482)),
                ("B3", "Logic", "rect", (858, 486, 1013, 553)),
                ("B4", "Readout Logic", "rect", (1070, 418, 1358, 524)),
                ("B5", "Fast Bank 1: 64 samples @ 40GHz", "rect", (630, 624, 1188, 688)),
                ("B6", "Fast Bank 2: 64 samples @ 40GHz", "rect", (630, 686, 1188, 748)),
                ("B7", "Fast Bank 3: 64 samples @ 40GHz", "rect", (630, 748, 1188, 810)),
                ("B8", "Fast Bank 4: 64 samples @ 40GHz", "rect", (630, 810, 1188, 870)),
                ("B9", "Slow Bank: 1024 samples @ 5GHz", "rect", (630, 870, 1188, 958)),
                ("B10", "LPF", "rect", (192, 570, 296, 644)),
                ("B11", "10.24 GHz VCO", "rect", (332, 544, 458, 670)),
                ("B12", "CML Divide by 2", "rect", (330, 700, 458, 836)),
                ("B13", "CP", "rect", (192, 730, 296, 804)),
                ("B14", "PFD", "rect", (192, 890, 296, 964)),
                ("B15", "Divide by 32", "rect", (330, 880, 458, 970))],
        subsystems=[("S1", "PSEC6", (178, 143, 1417, 1027), ["B1", "S2", "S3"]),
                    ("S2", "Channel x8", (460, 217, 1417, 1027), ["B4", "B5", "B6", "B7", "B8", "B9", "S4"]),
                    ("S3", "10.24 GHz PLL", (178, 490, 460, 1027), ["B10", "B11", "B12", "B13", "B14", "B15"]),
                    ("S4", "Trigger Generation", (625, 333, 1030, 560), ["B2", "B3"])],
        ports=[("SPI Interface", "inout", (58, 326)), ("Input x8", "input", (58, 452)),
               ("160 MHz Reference Clock", "input", (60, 927)),
               ("Sampled Voltage x8", "output", (1500, 437)), ("Timestamp Read x8", "output", (1498, 502))],
        edges=[("SPI Interface", "B1", "e"), ("B1", "B3", "e"),
               ("Input x8", "B2", "i"), ("Input x8", "B5", "e"), ("Input x8", "B6", "e"), ("Input x8", "B7", "e"),
               ("Input x8", "B8", "e"), ("Input x8", "B9", "e"),
               ("B2", "B3", "e"),
               ("B3", "B5", "e"), ("B3", "B6", "e"), ("B3", "B7", "e"), ("B3", "B8", "e"), ("B3", "B9", "e"),
               ("B12", "B5", "e"), ("B12", "B6", "e"), ("B12", "B7", "e"), ("B12", "B8", "e"), ("B12", "B9", "e"),
               ("160 MHz Reference Clock", "B14", "e"), ("B14", "B13", "e"), ("B13", "B10", "e"),
               ("B10", "B11", "e"), ("B11", "B12", "e"), ("B12", "B15", "e"), ("B15", "B14", "e"),
               ("B5", "B4", "e"), ("B6", "B4", "e"), ("B7", "B4", "e"), ("B8", "B4", "e"), ("B9", "B4", "e"),
               ("B4", "Sampled Voltage x8", "e"), ("B4", "Timestamp Read x8", "e")],
    ),
}
