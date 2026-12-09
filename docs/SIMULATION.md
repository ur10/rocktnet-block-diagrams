# Simulation

Three diagrams are simulated in ngspice with values stated in their papers: tc08 from the test set, and two
simulation case studies (sc01, sc02) chosen because their papers state every block value. In each case the
extracted graph supplies the connectivity, a parameter sheet supplies the values with page and quote, and the
pass/fail thresholds were written into the sheet before the ngspice runs.

| diagram | circuit (paper) | analysis | paper's claims passed | from the pipeline's own graph |
|---|---|---|---|---|
| tc08 | continuous-time CIFB ΣΔ, 3rd and 2nd order (arXiv:2311.06983) | transient; SQNR, noise-shaping slope | 2 of 3 (3rd order), 2 of 2 (2nd order) | not simulatable: 8/25 (GT boxes), 11/25 (YOLO) required edges |
| sc01 | discrete-time CRFF ΣΔ, 5th order, 3-bit (arXiv:2104.13618) | clocked transient; SQNR, ENOB | 3 of 3 | not simulatable: 25/36 (GT boxes), 2/36 (YOLO) |
| sc02 | charge-pump PLL of the PSEC6 chip (arXiv:2608.19473) | open-loop AC; closed-loop transient | 1 of 3 | not simulatable: 5/7 (GT boxes), 3/7 (YOLO) |

In all three, the extracted graphs fail for the same reason: they miss connections that the sheet needs. The
sheets fully specify the circuits, so these are extraction errors, not missing information.

## Which diagrams can be simulated

**Which diagrams can be simulated.** Seventeen of the 18 test diagrams state no numerical block parameters, either
in the figure or (for the papers checked) in the source text. These lack gains, transfer functions, component values,
sources and test conditions. For them we export only the SPICE subcircuit skeleton and check it with ngspice-41 using
placeholder models; that check shows the extracted netlist is well-formed, not that the circuit is correct.
One YOLO-graph skeleton (tc13) fails the check: its extracted graph lost the external ports, which leaves the
subsystem without an interface and the top level empty.

| diagram type | missing (besides each block's behaviour) |
|---|---|
| PLLs and synthesizers | K_VCO, divider ratios, loop-filter values |
| SAR ADCs | DAC and comparator models |
| receivers | gains and frequencies |

The TDTL paper (tc04) gives no loop parameters for its Fig. 1.

## tc08: continuous-time CIFB modulator (test set, arXiv:2311.06983, Fig. 28)

**tc08, the CTSD modulator, can be simulated.** It is the generic n-th-order CIFB structure of arXiv:2311.06983,
Fig. 28. The same paper states two complete designs of that structure:
- a third-order single-bit design, after its ref. [25] (p. 7): "b1 = 0.05, b2 = 0.3 and b3 = 0.641 and all
  integrator gains are equal to fs (a1 = a2 = a3 = 1)", with the input entering only the first summer (Fig. 14);
- the standard second-order coefficients (p. 6): "a1 = a2 = b1 = 1, b2 = 3/2".

The input full scale follows from the figure and the coefficients: x enters with unit gain and the DAC returns
through b1, so 0 dBFS = b1 · V_DAC (0.05 for the third-order design).

**Method.** `simulate_behavioral.py` takes three inputs:
- the diagram's graph, which supplies the connectivity;
- the generic figure specialized to n = 3 or n = 2 (the elided stages and stage n dropped);
- a parameter sheet, `sim/tc08_ctsd.json`, in which every value carries its page and quote.

It builds an ngspice XSPICE netlist, mapping summers, gains, integrators (a·fs/s), the clocked 1-bit
quantizer and the ±1 NRZ DAC. It then runs an input-amplitude sweep and measures in-band SQNR at OSR 64 and the
noise-shaping slope of the 1-bit output. Pass/fail criteria were fixed before the runs.

| claim (paper) | third order | second order |
|---|---|---|
| noise shaping, 20·n dB/decade (±8) | 54.0 dB/dec — **pass** | 41.2 dB/dec — **pass** |
| stable single-bit loop up to −3 dBFS | max state 2.02 — **pass** | max state 5.57 — **pass** |
| peak SQNR "close to full scale" (criterion: peak at ≥ −3 dBFS) | 81.15 dB at -4 dBFS — **fail** | — |

Third-order SQNR (dB) by input amplitude (dBFS): -40: 48.6, -20: 68.9, -10: 74.0, -6: 79.5, -4: 81.2, -3: 80.3, -2: 66.8, -1: -8.9. Second-order: -40: 36.3, -20: 59.8, -10: 67.2, -6: 69.3, -4: 70.3, -3: 69.4, -2: 68.5, -1: 61.0.

For the third-order design the SQNR curve is within 1 dB between −4 and −3 dBFS, and the loop overloads from −2 dBFS.
The paper's qualitative statement therefore holds, but our pre-set numeric criterion is missed by 1 dB, and we
report that as a fail.

**Simulation fidelity.** The results depend on the transient time step. With a maximum step of Ts/40 the DAC
pulse-edge timing error adds a white noise floor: the third-order slope measured 20 dB/dec, rising to 37 at Ts/200
and 54 at Ts/1000. The final runs use Ts/1000. Absolute SQNR still rose 3–5 dB between Ts/40 and Ts/1000, so absolute
SQNR is not fully converged. The paper states no numeric SQNR, so none is compared.

**From the extracted graphs.** The same sheet applied to the pipeline's own graphs of tc08 cannot be simulated, and
the failure is an extraction error, not missing information. The graph from GT boxes contains
8 of the 25 required connections; the YOLO graph contains
11 of 25. The missing links are the small c_k/b_k gain triangles into
the summers, the DAC feedback bus and the sampler/DAC output. Both graphs also contain spurious port nodes made
from printed coefficient labels.

![CTSD (tc08) at n = 3 with the paper's coefficients: output spectrum and SQNR vs input amplitude (ngspice XSPICE).](figures/sim_tc08_order3.png)

## sc01: fifth-order CRFF modulator (arXiv:2104.13618, Fig. 2)

**What the paper states.** Table I gives fs = 640 MHz, OSR 8 (40 MHz band), loop order 5 and a 3-bit quantizer.
Table II gives every loop-filter coefficient: a1–a5 = 4.4392, 6.3822, 3.4840, 1.8533, 0.0382; g1, g2 = 0.0493,
0.2762; b1 = 0.2102, b6 = 1; c1–c5 = 0.2102, 1.1023, 0.9044, 0.7257, 0.4537. The result to reproduce is Fig. 4 and
p. 3: "a simulated ENOB of 12 bits using an input sine wave signal with a frequency of 35 MHz and an amplitude of
0.7 of the full input range", with SQNR = 73.5 dB and ENOB = 11.9 printed in the figure.

**What had to be inferred.** The paper calls the modulator continuous-time, but Table II is Schreier's
discrete-time CRFF realization. Of all assignments of delaying and non-delaying integrators, only one puts the NTF
zeros at the optimal positions for a 40 MHz band (DC, 21.5 MHz, 36.2 MHz) with a stable loop: integrators 1, 3 and 5
delaying, 2 and 4 non-delaying, which is the standard CRFF form. A Python check with the same coefficients on
continuous-time integrators gives an unstable loop. Two conventions are also inferred: the figure prints only "+" signs, so
the DAC (c1) and resonator (g1, g2) feedback enter with −1; and the 8-level quantizer uses Schreier's levels ±1 to
±7. The sheet marks all three as inferences, not quotes.

**Method.** Each integrator is a clocked track-and-hold register built from ideal switches, capacitors and
buffers. Each clock period has six phases: input sample, quantizer clock, update and transfer of the delaying
integrators, then of the non-delaying ones. The quantizer is seven comparators and D flip-flops. With the same input
samples, the ngspice netlist reproduces the difference equations sample for sample (400 of 400 outputs; quantizer
input within 4×10⁻⁵). A discrete-time loop depends only on f/fs, so it runs on a 1 µs clock and frequencies are
reported at the paper's 640 MHz. SQNR uses 8192 samples, a Hann window and OSR 8, with a 35.08 MHz tone (the
nearest coherent bin to 35 MHz).

| claim (paper) | criterion (set before the runs) | measured | |
|---|---|---|---|
| SQNR 73.5 dB (ENOB 11.9) at 0.7 FS, 35 MHz (Fig. 4) | within ±3 dB | 73.0 dB, ENOB 11.83 | **pass** |
| 10-bit ENOB target (abstract) | ENOB ≥ 10 at 0.7 FS | 11.83 | **pass** |
| stable loop at 0.7 FS | max integrator state < 10 and SQNR > 20 dB | max state 1.24 | **pass** |

SQNR (dB) by input amplitude (fraction of full scale): 0.1: 56.9, 0.3: 66.8, 0.5: 71.2, 0.6: 72.7, 0.65: 73.2,
0.7: 73.0, 0.75: 73.3, 0.8: −43.8. The loop overloads between 0.75 and 0.8 of full scale.

![sc01 CRFF modulator with the paper's coefficients: output spectrum at 0.7 FS and SQNR vs input amplitude (dashed: the paper's 73.5 dB).](figures/sim_sc01_crff.png)

## sc02: PSEC6 charge-pump PLL (arXiv:2608.19473, Fig. 1)

**What the paper states.** Fig. 1 shows the PLL inside the chip: PFD, CP, LPF, a 10.24 GHz VCO, a CML divide-by-2
and a divide-by-32, locked to a 160 MHz reference. The text and Table 2 give KVCO ≈ 220 MHz/V, Icp = 200 µA, a
divide-by-64 feedback path, a phase margin of 50.13° and a damping time τ = 1–2 µs. The loop-filter figure (Fig. 12)
gives R = 750–1600 Ω (tunable), C1 = 64.2 pF in series with R, and C2 = 8 pF in parallel. Fig. 13 fits the
transistor-level Vtune transient with τ = 1.87 µs and ω0 = 2.92×10⁶ rad/s.

**Method.** The pipeline's graph is reduced to the PLL subsystem (`keep_nodes`) and simulated as the standard linear
phase-domain model: PFD and charge pump as Icp/(2π) A/rad, the loop filter as real R, C1 and C2 elements, the VCO as
2π·KVCO/s, and the dividers as 1/N. This model holds because the loop bandwidth (about 0.5 MHz) is far below the
160 MHz reference. An AC analysis of the loop cut at the PFD's feedback input gives the open-loop gain, its
crossover and phase margin. A transient with a 1 MHz reference frequency step gives Vtune, which is fitted like
Fig. 13 with V0 + A·e^(−t/τ)·cos(ω0·t + φ). Both run at R = 750, 1000, 1300 and 1600 Ω.

| R (Ω) | crossover (MHz) | phase margin (°) | τ (µs) | ω0 (rad/s) |
|---|---|---|---|---|
| 750 | 0.495 | 7.57 | 4.79 | 3.082×10⁶ |
| 1000 | 0.495 | 10.03 | 3.61 | 3.079×10⁶ |
| 1300 | 0.501 | 13.06 | 2.78 | 3.074×10⁶ |
| 1600 | 0.501 | 15.87 | 2.26 | 3.068×10⁶ |

| claim (paper) | criterion (set before the runs), for some R in 750–1600 Ω | measured | |
|---|---|---|---|
| phase margin 50.13° (Table 2) | within ±5° | 7.6–15.9° | **fail** |
| ω0 = 2.92×10⁶ rad/s (Fig. 13) | within ±10% | 3.07–3.08×10⁶ (+5%) | **pass** |
| damping time τ = 1–2 µs (Table 2) | inside 1–2 µs | 2.26–4.79 µs | **fail** |

The paper's own Fig. 13 agrees with this simulation rather than with its stated phase margin: its Vtune rings for
about five periods, as a loop with 10–16° of margin does, and its fitted ω0 is within 5% of ours. The best margin
this filter can give at any crossover is 53.2° (set by C1/C2 alone), but with the stated Icp, KVCO and N the
crossover sits at 0.5 MHz, a decade below the phase peak. A hand calculation without the divide-by-64 gives 48°,
close to the stated 50.13°, so the stated margin may have been computed without the divider.

![sc02 PSEC6 PLL with the paper's values: open-loop gain and phase (dashed: the stated 50.13° margin) and the Vtune response to a reference frequency step, for R across the tunable range.](figures/sim_sc02_pll.png)

## Extraction on the case studies

The two figures were also run through the pipeline and scored against their own ground truth
([outputs/sim_cases/scores.csv](../outputs/sim_cases/scores.csv)). They are not part of the 18-diagram test set.

| diagram | boxes | blocks F1 | ports F1 | directed-edge F1 | edges found |
|---|---|---|---|---|---|
| sc01 (CRFF) | GT | 1.000 | 0.500 | 0.758 | 25 of 36 |
| sc01 | YOLO | 0.488 | 0.500 | 0.093 | 2 of 36 |
| sc01 | contour | 0.258 | 0.080 | 0.038 | 1 of 36 |
| sc02 (PSEC6) | GT | 1.000 | 0.364 | 0.326 | 7 of 33 |
| sc02 | YOLO | 0.667 | 0.667 | 0.311 | 7 of 33 |
| sc02 | contour | 0.683 | 0.435 | 0.123 | 4 of 33 |

- **sc01 from GT boxes:** the graph misses the feedforward taps into a1–a4, both resonator feedbacks (g1, g2), the
  DAC path through c1, the input to b6 and the output port. It also gains nodes made from the legend text
  ("Integrators"). YOLO finds only 10 of the 27 blocks; most of the small coloured triangles and circles are missed.
- **sc02 from GT boxes:** the PLL loop has 5 of its 7 edges. The two short arrows between neighbouring blocks
  (LPF → VCO and divide-by-32 → PFD) are lost in tracing, and the "5 GHz Clock" label becomes a spurious port. Of
  the other 24 missed edges, 21 are the fan-outs to and from the five sample banks (input, 5 GHz clock, triggers
  and bank outputs).

## Files and how to rerun

| file | contents |
|---|---|
| `code/block-diagram-pipeline/sim/tc08_ctsd.json`, `sc01_crff.json`, `sc02_psec6_pll.json` | the parameter sheets: every value with its page and verbatim quote (figure readings are marked as readings, inferences as inferences), the specialization, and the paper's claims with their pass/fail thresholds |
| `code/block-diagram-pipeline/bdp/behavioral.py` | graph + sheet → ngspice netlist: continuous-time and discrete-time sigma-delta, and the phase-domain PLL |
| `code/block-diagram-pipeline/simulate_behavioral.py` | the sweeps, measurements and claim checks; with `--map-to-gt`, the diagnosis of an extracted graph |
| [outputs/sim_tc08/](../outputs/sim_tc08/) | tc08 netlists, results with claim verdicts, plots |
| [outputs/sim_cases/](../outputs/sim_cases/) | sc01 and sc02: netlists, results, plots, extraction outputs and the attempts from extracted graphs |
| [outputs/spice/](../outputs/spice/) | the SPICE skeletons of all 18 test diagrams (from GT and from YOLO graphs) and their ngspice check results |

```bash
cd code/block-diagram-pipeline
python simulate_behavioral.py --graph ../../data/block_diagrams/test_common/gt/tc08.json --sheet sim/tc08_ctsd.json \
    --config order3 --out runs/sim_tc08 --tstep-div 1000      # also --config order2
python simulate_behavioral.py --graph ../../data/block_diagrams/sim_cases/gt/sc01.json --sheet sim/sc01_crff.json \
    --config crff5 --out runs/sim_sc01 --osr 8
python simulate_behavioral.py --graph ../../data/block_diagrams/sim_cases/gt/sc02.json --sheet sim/sc02_psec6_pll.json \
    --config pll --out runs/sim_sc02
```
