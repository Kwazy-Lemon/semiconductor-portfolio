"""ECSE 472 Deliverable 4: single-node harmonic balance."""

import argparse
import csv
from pathlib import Path

import numpy as np

DIODE_IS = 1e-14
DIODE_VT = 0.025


def parse_value(text):
    """Parse a number with common SPICE engineering suffixes."""
    text = text.strip()
    suffixes = {
        "t": 1e12, "g": 1e9, "meg": 1e6, "k": 1e3,
        "m": 1e-3, "u": 1e-6, "n": 1e-9, "p": 1e-12,
        "f": 1e-15,
    }
    lower = text.lower()

    # SPICE commonly treats 'M' as milli and 'MEG' as mega.
    for suffix in ("meg", "t", "g", "k", "m", "u", "n", "p", "f"):
        if lower.endswith(suffix):
            number = text[:-len(suffix)]
            try:
                return float(number) * suffixes[suffix]
            except ValueError:
                break
    return float(text)


def read_netlist(path):
    """Read the parallel current-source/diode/RC circuit and .hb directive."""
    lines = [line.strip() for line in path.read_text(encoding="utf-8-sig").splitlines()
             if line.strip()]
    if not lines:
        raise ValueError("Empty netlist")
    elements = {}
    has_hb = False
    for line in lines[1:]:
        line = line.partition(";")[0].strip()
        if not line or line.startswith(("*", "#")):
            continue
        fields = line.split()
        name = fields[0].lower()
        if name == ".end" and len(fields) == 1:
            break
        if name == ".hb" and len(fields) == 1 and not has_hb:
            has_hb = True
            continue
        kind = name[0]
        if kind not in "idrc" or kind in elements:
            raise ValueError(f"Unexpected or duplicate element/directive: {fields[0]}")
        expected = {"i": 7, "d": 3, "r": 4, "c": 4}
        if len(fields) != expected[kind]:
            raise ValueError(f"Invalid element line: {line}")
        elements[kind] = fields
    else:
        raise ValueError("Missing .end")

    if not has_hb or elements.keys() != {"i", "d", "r", "c"}:
        raise ValueError("Expected .hb and one current source, diode, resistor and capacitor")

    _, ground, node, mode, amp, order, freq = elements["i"]
    if ground != "0" or node == "0" or mode.upper() != "HB":
        raise ValueError("Expected Iname 0 NODE HB AMPLITUDE H FREQUENCY")
    if elements["d"][1:3] != [node, "0"]:
        raise ValueError("Connect the diode anode to the output node and cathode to ground")
    for kind in ("r", "c"):
        if set(elements[kind][1:3]) != {node, "0"}:
            raise ValueError("Connect R and C between the output node and ground")

    amplitude, frequency = parse_value(amp), parse_value(freq)
    resistance, capacitance = (parse_value(elements[kind][3]) for kind in ("r", "c"))
    harmonics = int(order)
    if (not np.all(np.isfinite([amplitude, frequency, resistance, capacitance]))
            or frequency <= 0 or resistance <= 0 or capacitance < 0 or harmonics < 1):
        raise ValueError("Expected finite values, positive f and R, C >= 0, and integer H >= 1")
    return node, amplitude, harmonics, frequency, resistance, capacitance


def fourier_basis(phase, harmonics):
    """Map [DC, cos(1), sin(1), ..., cos(H), sin(H)] to time samples."""
    angles = phase[:, None] * np.arange(1, harmonics + 1)
    gamma = np.ones((len(phase), 2 * harmonics + 1))
    gamma[:, 1::2] = np.cos(angles)
    gamma[:, 2::2] = np.sin(angles)
    return gamma


def solve_hb(amplitude, harmonics, frequency, resistance, capacitance):
    """Return voltage coefficients and the number of Newton updates."""
    size = 2 * harmonics + 1
    gamma = fourier_basis(2 * np.pi * np.arange(size) / size, harmonics)
    gamma_inv = np.linalg.solve(gamma, np.eye(size))
    linear = np.eye(size) / resistance
    for k in range(1, harmonics + 1):
        cos_index, sin_index = 2 * k - 1, 2 * k
        scale = capacitance * k * 2 * np.pi * frequency
        linear[cos_index, sin_index] = scale
        linear[sin_index, cos_index] = -scale

    source = np.zeros(size)
    source[1] = amplitude
    coefficients = np.zeros(size)  # DC operating point for zero mean excitation.

    def evaluate(values):
        voltage = gamma @ values
        exponent = voltage / DIODE_VT
        with np.errstate(over="raise", invalid="raise"):
            diode_current = DIODE_IS * np.expm1(exponent)
            diode_slope = (DIODE_IS / DIODE_VT) * np.exp(exponent)
            residual = linear @ values + gamma_inv @ diode_current - source
        return residual, diode_slope

    for iteration in range(101):
        residual, diode_slope = evaluate(coefficients)
        error = np.linalg.norm(residual, np.inf)
        if error <= 1e-11:
            return coefficients, iteration
        if iteration == 100:
            break
        jacobian = linear + gamma_inv @ (diode_slope[:, None] * gamma)
        correction = np.linalg.solve(jacobian, -residual)

        # Reduce the Newton step if it increases the KCL mismatch.
        for attempt in range(40):
            trial = coefficients + (0.5 ** attempt) * correction
            try:
                trial_residual, _ = evaluate(trial)
            except FloatingPointError:
                continue
            if np.linalg.norm(trial_residual, np.inf) < error:
                coefficients = trial
                break
        else:
            raise ValueError("Newton could not reduce the HB residual")
    raise ValueError("HB did not converge after 100 Newton updates")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("netlist", type=Path)
    parser.add_argument("--csv", type=Path, help="Output CSV path")
    parser.add_argument("--plot", action="store_true", help="Show the node voltage waveform")
    args = parser.parse_args()
    try:
        node, amplitude, harmonics, frequency, resistance, capacitance = read_netlist(args.netlist)
        coefficients, iterations = solve_hb(amplitude, harmonics, frequency, resistance, capacitance)
        # Use a denser grid for output than for the HB equations, including both endpoints.
        time = np.linspace(0, 1 / frequency, max(1001, 4 * harmonics + 1))
        voltage = fourier_basis(2 * np.pi * frequency * time, harmonics) @ coefficients
        output = args.csv or args.netlist.with_suffix(".csv")
        if output.resolve() == args.netlist.resolve():
            raise ValueError("CSV output must differ from the input netlist")
        with output.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.writer(stream)
            writer.writerow(["time_s", f"V({node})"])
            writer.writerows(zip(time, voltage))
        print(f"H = {harmonics}, samples = {2 * harmonics + 1}, f = {frequency:g} Hz")
        print(f"Newton updates: {iterations}")
        print(f"V({node}) min = {voltage.min():.6f} V, max = {voltage.max():.6f} V")
        print(f"Waveform data: {output}")
        if args.plot:
            import matplotlib.pyplot as plt

            _, ax = plt.subplots()
            period = 1 / frequency
            ax.plot(time, voltage, color="red", label=f"Voltage at Node {node.removeprefix('n')}")
            ax.set(xlabel="Time [s]", ylabel="Voltage [V]", title="Nodal Voltage",
                   xlim=(0, period), ylim=(min(-2.5, voltage.min()), max(1.0, voltage.max())))
            ax.set_xticks(np.linspace(0, period, 11))
            ax.ticklabel_format(axis="x", style="sci", scilimits=(0, 0), useMathText=True)
            ax.spines[["top", "right"]].set_visible(False)
            ax.set_axisbelow(True)
            ax.grid(visible=True, which="major", color="0.85", linewidth=0.6)
            ax.legend(loc="upper right")
            plt.tight_layout()
            plt.show()
    except (OSError, ValueError, FloatingPointError, np.linalg.LinAlgError) as error:
        parser.exit(1, f"Error: {error}\n")


if __name__ == "__main__":
    main()
