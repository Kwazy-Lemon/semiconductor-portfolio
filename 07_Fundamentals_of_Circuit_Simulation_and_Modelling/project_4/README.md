# ECSE 472 · Deliverable 4

Harmonic Balance for a single-node circuit with a sinusoidal current source and a parallel Shockley diode, resistor, and capacitor. The assigned example uses a 10 mA source at 1 kHz, a 1 kΩ resistor, and a 1 µF capacitor. The diode uses `Is = 1e-14 A` and `Vt = 0.025 V`.

## Run

In Colab, paste the three lines in [start_code.py](start_code.py) into a cell. For a local Python run with NumPy and Matplotlib:

```bash
python mna_hb.py circuits/parallel_diode_rc.cir --plot
```

The program prints extrema and Newton updates, writes one period of voltage data to CSV, and shows the waveform with `--plot`. Use `--csv` to select an output path. Matplotlib is needed only for plotting.

## Netlist

```text
Ihb 0 n1 HB AMPLITUDE H FREQUENCY
```

Amplitude is in amperes, `H` is the highest retained harmonic, and frequency is in hertz. The source injects a zero-phase cosine into the node. The demonstration starts at `1e-2 30 1e3`. Adjust the source line or the R and C values to test other cases.

## HB equations

The real Fourier coefficients are ordered as DC, cosine and sine for harmonic 1, cosine and sine for harmonic 2, and so on. A square Fourier matrix Gamma uses `2H+1` samples on `[0,T)`. Newton starts from the DC operating point, zero for this source's zero mean. The circuit equation and Jacobian in coefficient form are:

```text
A = Gbar + Cbar
F(x) = A*x + inv(Gamma)*iD(Gamma*x) - Bbar
J(x) = A + inv(Gamma)*diag(gd(Gamma*x))*Gamma
```

The resistor contributes `1/R` on the diagonal. Each capacitor harmonic block maps cosine to negative sine and sine to positive cosine, scaled by `C*k*2*pi*f`. The solver tests the KCL coefficient residual against an absolute tolerance of 1e-11 A and reduces the Newton step if the residual fails to decrease. The final plot evaluates the Fourier series on a denser grid.

## Validation with Deliverable 3

From `project_4`, run:

```bash
python ../project_3/mna_tran.py circuits/parallel_diode_rc_be.cir --csv be.csv
```

The comparison netlist runs for 20 ms at 0.25 µs. Compare the final BE cycle to HB at the same source phase. The baseline H=30 HB solution converges in 10 updates and reaches approximately −2.15913 V and +0.68493 V. Comparing the final BE cycle point by point gives about 0.95 mV RMS difference and 4.18 mV maximum difference. Raising H to 60 gives about 1.44 mV maximum difference for this BE step size.
