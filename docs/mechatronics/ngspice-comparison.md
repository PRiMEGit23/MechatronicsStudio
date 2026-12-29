# The circuit simulator compared with ngspice

2026-12-29, ngspice 41. 21 circuits are drawn as schematics, written with the app's own "SPICE netlist" export and run
in ngspice as they are. ngspice's voltages are then compared with the app's simulator on the same schematic: at rest,
and at every moment ngspice worked out.

**Target: under 2 % of the signal's largest value.** All circuits meet it except two nets of the bridge rectifier.

To repeat it after a change of a model or of the export, see the top of
`crates/ui-egui/src/mech_ecad_ngspice_tests.rs`. A normal test run compares with ngspice's kept numbers and needs no ngspice.

## Voltages

"Worst" is the largest difference at any moment, "at" when it was. For circuits with a square wave, 1 % of the period
after each edge is left out here and compared in the next table.

| Circuit | Net | App at rest (V) | ngspice at rest (V) | Difference at rest | Worst over time | at (ms) | Largest value (V) | Under 2 % |
|---|---|---|---|---|---|---|---|---|
| divider | OUT | 3.8367 | 3.8367 | 0.00 % | 0.00 % | 0.000 | 3.837 | yes |
| RC charging | OUT | 5.0000 | 5.0000 | 0.00 % | 0.00 % | 0.072 | 4.966 | yes |
| RL switched on | OUT | 0.0000 | 0.0000 | 0.00 % | 0.00 % | 0.499 | 5.000 | yes |
| RLC ringing | A | 5.0000 | 5.0000 | 0.00 % | 0.05 % | 0.291 | 5.763 | yes |
| RLC ringing | OUT | 5.0000 | 5.0000 | 0.00 % | 0.11 % | 0.247 | 8.024 | yes |
| diode rectifier | IN | 0.0000 | 0.0000 | 0.00 % | 0.00 % | 34.924 | 10.000 | yes |
| diode rectifier | OUT | 0.0000 | 0.0000 | 0.00 % | 0.02 % | 0.268 | 9.299 | yes |
| diode, no capacitor | IN | 0.0000 | 0.0000 | 0.00 % | 0.00 % | 35.131 | 5.000 | yes |
| diode, no capacitor | OUT | 0.0000 | -0.0000 | 0.00 % | 0.02 % | 0.291 | 4.324 | yes |
| Schottky diode | IN | 0.0000 | 0.0000 | 0.00 % | 0.00 % | 35.131 | 5.000 | yes |
| Schottky diode | OUT | 0.0000 | -0.0000 | 0.00 % | 0.04 % | 0.131 | 4.635 | yes |
| LED with resistor | LED | 1.8942 | 1.8942 | 0.00 % | 0.00 % | 0.000 | 1.894 | yes |
| Zener regulator | IN | 0.0000 | 0.0000 | 0.00 % | 0.00 % | 14.811 | 12.000 | yes |
| Zener regulator | OUT | -0.0000 | -0.0000 | 0.00 % | 0.13 % | 39.811 | 5.156 | yes |
| BJT switch | B | 0.0000 | 0.0000 | 0.00 % | 0.00 % | 0.014 | 0.743 | yes |
| BJT switch | IN | 0.0000 | 0.0000 | 0.00 % | 0.00 % | 0.012 | 3.300 | yes |
| BJT switch | OUT | 12.0000 | 12.0000 | 0.00 % | 0.00 % | 0.012 | 12.000 | yes |
| PNP high side switch | B | 4.2800 | 4.2800 | 0.00 % | 0.03 % | 1.011 | 5.001 | yes |
| PNP high side switch | IN | 0.0000 | 0.0000 | 0.00 % | 0.00 % | 0.000 | 5.000 | yes |
| PNP high side switch | OUT | 4.9309 | 4.9309 | 0.00 % | 0.13 % | 1.011 | 4.931 | yes |
| BJT amplifier | E | 1.3384 | 1.3384 | 0.00 % | 0.00 % | 0.249 | 1.830 | yes |
| BJT amplifier | IN | 2.0000 | 2.0000 | 0.00 % | 0.00 % | 0.753 | 2.500 | yes |
| BJT amplifier | OUT | 5.7396 | 5.7397 | 0.00 % | 0.00 % | 0.373 | 8.020 | yes |
| MOSFET switch | G | 0.0000 | 0.0000 | 0.00 % | 0.00 % | 0.000 | 5.000 | yes |
| MOSFET switch | OUT | 12.0000 | 12.0000 | 0.00 % | 0.00 % | 0.511 | 12.000 | yes |
| small MOSFET, ramped gate | G | 2.5000 | 2.5000 | 0.00 % | 0.00 % | 5.106 | 5.000 | yes |
| small MOSFET, ramped gate | OUT | 1.5718 | 1.5718 | 0.00 % | 0.23 % | 0.086 | 5.000 | yes |
| P-channel high side switch | G | 0.0000 | 0.0000 | 0.00 % | 0.00 % | 0.000 | 5.000 | yes |
| P-channel high side switch | OUT | 4.9956 | 4.9956 | 0.00 % | 0.00 % | 0.511 | 4.996 | yes |
| bridge rectifier | A | 0.0000 | 0.0000 | 0.00 % | 23.39 % | 30.454 | 11.118 | **over 2 %** |
| bridge rectifier | B | 0.0000 | 0.0000 | 0.00 % | 23.39 % | 20.434 | 11.118 | **over 2 %** |
| bridge rectifier | OUT | 0.0000 | -0.0000 | 0.00 % | 0.03 % | 0.514 | 10.269 | yes |
| N-channel JFET, ramped gate | G | -1.0000 | -1.0000 | 0.00 % | 0.00 % | 14.966 | 2.000 | yes |
| N-channel JFET, ramped gate | OUT | 10.7694 | 10.7694 | 0.00 % | 0.00 % | 18.346 | 12.000 | yes |
| P-channel JFET, ramped gate | G | 6.5000 | 6.5000 | 0.00 % | 0.00 % | 4.686 | 8.000 | yes |
| P-channel JFET, ramped gate | OUT | 0.5016 | 0.5016 | 0.00 % | 0.00 % | 13.486 | 2.958 | yes |
| op-amp, gain 11 | FB | 0.2000 | 0.2000 | 0.00 % | 0.03 % | 0.753 | 0.400 | yes |
| op-amp, gain 11 | IN | 0.2000 | 0.2000 | 0.00 % | 0.00 % | 3.749 | 0.400 | yes |
| op-amp, gain 11 | OUT | 2.1999 | 2.1999 | 0.00 % | 0.03 % | 0.753 | 4.399 | yes |
| op-amp follower near its bandwidth | IN | 2.5000 | 2.5000 | 0.00 % | 0.00 % | 0.018 | 3.000 | yes |
| op-amp follower near its bandwidth | OUT | 2.5000 | 2.5000 | 0.00 % | 0.01 % | 0.000 | 2.961 | yes |
| op-amp at its supplies | FB | 0.0000 | 0.0000 | 0.00 % | 1.16 % | 3.413 | 0.522 | yes |
| op-amp at its supplies | IN | 0.0000 | 0.0000 | 0.00 % | 0.01 % | 1.749 | 1.000 | yes |
| op-amp at its supplies | OUT | 0.0002 | 0.0002 | 0.00 % | 1.16 % | 3.413 | 12.002 | yes |

## Switching edges

When a signal is halfway through its change, counted from the start of the input's 1 µs edge.

| Circuit | Net | Edge at (ms) | App (ns) | ngspice (ns) | Difference (ns) |
|---|---|---|---|---|---|
| BJT switch | B | 0.000 | 114 | 124 | -10 |
| BJT switch | B | 0.500 | 755 | 931 | -176 |
| BJT switch | IN | 0.000 | 500 | 500 | -0 |
| BJT switch | IN | 0.500 | 500 | 500 | 0 |
| BJT switch | OUT | 0.000 | 198 | 320 | -122 |
| BJT switch | OUT | 0.500 | 755 | 865 | -110 |
| PNP high side switch | B | 0.000 | 764 | 1070 | -306 |
| PNP high side switch | B | 0.500 | 77 | 119 | -42 |
| PNP high side switch | IN | 0.000 | 500 | 500 | 0 |
| PNP high side switch | IN | 0.500 | 500 | 500 | -0 |
| PNP high side switch | OUT | 0.000 | 761 | 966 | -205 |
| PNP high side switch | OUT | 0.500 | 191 | 288 | -97 |
| MOSFET switch | G | 0.000 | 500 | 500 | 0 |
| MOSFET switch | G | 0.500 | 500 | 500 | -0 |
| MOSFET switch | OUT | 0.000 | 197 | 238 | -41 |
| MOSFET switch | OUT | 0.500 | 755 | 762 | -7 |
| P-channel high side switch | G | 0.000 | 500 | 500 | 0 |
| P-channel high side switch | G | 0.500 | 500 | 500 | -0 |
| P-channel high side switch | OUT | 0.000 | 762 | 794 | -32 |
| P-channel high side switch | OUT | 0.500 | 192 | 206 | -15 |

The app's transistors switch up to about 0.3 µs too early. The export gives ngspice the charge stored in a transistor's
junctions; the app's solver has no such charge. Do not use the app where 0.3 µs matters, such as switching
losses or dead times: run the exported netlist in ngspice for those.

## What is over 2 %, and why

- **Bridge rectifier, nets A and B (23 %).** These are the two ends of the transformer side, which is not connected to
  ground. While all four diodes are off, only leakage of about a picoampere decides how far both ends sit above
  ground. The app holds such a net with 1 pF of stray capacitance, ngspice with its own leakage settings: changing
  only ngspice's `gmin` from 1e-12 to 1e-16 moves the same nets by more than 1 V. Neither number means
  anything for a real board. The rectifier's output agrees within 0.03 %. The app labels bridges "experimental".

## Found and corrected on the way

- The app's time steps were too long: the largest step is now a thousandth of the run, not a two-hundredth
  (a Zener regulator was 2.2 % off, a diode 0.9 %).
- The MOSFET model started to conduct too gradually near its threshold (5.0 % off, now 0.2 %).
- The export left op-amps out. It now has them, with the gain, bandwidth and supply limits the app uses.
- The export had no `.op` or `.tran` line, so ngspice had nothing to run.
- The exported bridge rectifier stopped a third of the way in ngspice ("timestep too small"). Circuits with a
  source that floats now carry `.options rshunt=1e12`, the leak the app's solver uses.

## Limits of this comparison

Both programs get the same approximate models, made from headline ratings. Agreement shows that the solver
and the export are right, not that the models match a real part.
