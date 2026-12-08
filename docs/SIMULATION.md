# Simulation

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

## Files and how to rerun

| file | contents |
|---|---|
| `code/block-diagram-pipeline/sim/tc08_ctsd.json` | the parameter sheet: every value with its page and verbatim quote (figure readings are marked as readings), the n = 3 and n = 2 specializations, and the paper's claims to check |
| `code/block-diagram-pipeline/bdp/behavioral.py` | graph + sheet → ngspice XSPICE netlist; SQNR and noise-slope measurement |
| `code/block-diagram-pipeline/simulate_behavioral.py` | the amplitude sweep, the noise-shape run and the claim checks, with the numeric pass/fail thresholds fixed before the runs |
| [outputs/sim_tc08/](../outputs/sim_tc08/) | the netlists (`order3.cir`, `order2.cir`), measured results and claim verdicts (`*_results.json`) and plots |
| [outputs/spice/](../outputs/spice/) | the SPICE skeletons of all 18 diagrams (from GT and from YOLO graphs) and their ngspice check results |

```bash
cd code/block-diagram-pipeline
python simulate_behavioral.py --graph ../../data/block_diagrams/test_common/gt/tc08.json --sheet sim/tc08_ctsd.json \
    --config order3 --out runs/sim_tc08 --tstep-div 1000      # also --config order2
```
