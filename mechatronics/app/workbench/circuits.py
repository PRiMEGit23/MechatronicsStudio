"""Circuit simulator view: small circuits worked out exactly (or stepped with RK4), and any SPICE
netlist run through ngspice when it is installed.

Each template takes a dict of values (SI units with engineering suffixes allowed: 4k7, 10u, 2.2m)
and returns {"x": [...], "series": {name: [...]}, "xlabel", "ylabel", "log_x", "summary": [(k, v)]}.
"""
from __future__ import annotations

import math
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

SUFFIX = {"f": 1e-15, "p": 1e-12, "n": 1e-9, "u": 1e-6, "µ": 1e-6, "m": 1e-3, "k": 1e3, "K": 1e3, "M": 1e6, "meg": 1e6, "G": 1e9}

TEMPLATES = {
    "rc_step": {"label": "RC charging (step)", "values": "Vin=5, R=10k, C=10u"},
    "rc_bode": {"label": "RC low-pass frequency response", "values": "R=1k, C=100n"},
    "rlc_step": {"label": "Series RLC step response", "values": "Vin=12, R=10, L=1m, C=10u"},
    "rl_step": {"label": "RL (coil/solenoid) switch-on current", "values": "V=12, R=24, L=50m"},
    "buck": {"label": "Buck converter inductor current", "values": "Vin=12, Vout=5, L=22u, f=500k, Iload=1"},
    "astable555": {"label": "555 astable output", "values": "Ra=1k, Rb=10k, C=10u"},
    "divider_load": {"label": "Voltage divider under load", "values": "Vin=12, R1=10k, R2=4k7"},
    "led": {"label": "LED series resistor", "values": "Vs=5, Vf=2.0, If=20m"},
    "pwm_motor": {"label": "PWM on a motor winding", "values": "V=12, R=2, L=1m, f=20k, duty=0.5"},
}


def parse_value(s: str) -> float:
    s = s.strip().replace(" ", "")
    m = re.fullmatch(r"([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)(meg|[fpnuµmkKMG])?(\d*)[a-zA-ZΩ]*", s)
    if not m:
        raise ValueError(f"'{s}' is not a value")
    num, suf, tail = m.groups()
    v = float(num)
    if suf:
        if tail:          # 4k7 style
            v = float(f"{num}.{tail}")
        v *= SUFFIX[suf]
    return v


def parse_values(text: str) -> dict:
    out = {}
    for part in re.split(r"[,;\n]+", text or ""):
        if "=" in part:
            k, v = part.split("=", 1)
            out[k.strip()] = parse_value(v)
    return out


def eng(v: float, unit: str = "") -> str:
    if v == 0 or not math.isfinite(v):
        return f"{v:g} {unit}".strip()
    for p, s in ((1e9, "G"), (1e6, "M"), (1e3, "k"), (1, ""), (1e-3, "m"), (1e-6, "µ"), (1e-9, "n"), (1e-12, "p")):
        if abs(v) >= p:
            return f"{v / p:.3g} {s}{unit}"
    return f"{v:.3g} {unit}"


def _need(v, *keys):
    missing = [k for k in keys if k not in v]
    if missing:
        raise ValueError("missing " + ", ".join(missing))


def simulate(template: str, text: str) -> dict:
    v = parse_values(text)
    T = TEMPLATES.get(template)
    if not T:
        raise ValueError(f"no circuit {template}")
    defaults = parse_values(T["values"])
    for k, x in defaults.items():
        v.setdefault(k, x)
    return globals()["_" + template](v)


def _rc_step(v):
    tau = v["R"] * v["C"]
    xs = [5 * tau * i / 300 for i in range(301)]
    return {"x": [x * 1e3 for x in xs], "series": {"Vc": [v["Vin"] * (1 - math.exp(-x / tau)) for x in xs],
                                                   "I (mA)": [v["Vin"] / v["R"] * math.exp(-x / tau) * 1e3 for x in xs]},
            "xlabel": "time (ms)", "ylabel": "V / mA", "log_x": False,
            "summary": [("τ = RC", eng(tau, "s")), ("63 % at", eng(tau, "s")), ("99 % at", eng(4.6 * tau, "s"))]}


def _rc_bode(v):
    fc = 1 / (2 * math.pi * v["R"] * v["C"])
    fs = [fc * 10 ** (-2 + 4 * i / 300) for i in range(301)]
    mag = [-10 * math.log10(1 + (f / fc) ** 2) for f in fs]
    ph = [-math.degrees(math.atan(f / fc)) / 10 for f in fs]
    return {"x": fs, "series": {"gain (dB)": mag, "phase (°/10)": ph}, "xlabel": "frequency (Hz)", "ylabel": "dB", "log_x": True,
            "summary": [("Cut-off fc", eng(fc, "Hz")), ("Roll-off", "−20 dB/decade"), ("At 10 × fc", "−20 dB")]}


def _rlc_step(v):
    R, L, C, Vin = v["R"], v["L"], v["C"], v["Vin"]
    w0 = 1 / math.sqrt(L * C)
    zeta = R / 2 * math.sqrt(C / L)
    tend = 12 / (zeta * w0) if zeta < 1 else 8 * max(R * C, L / R)
    tend = min(tend, 60 / w0 * 2 * math.pi)
    n, dt = 2000, tend / 2000
    q, i = 0.0, 0.0
    xs, vc, cur = [], [], []

    def f(q, i):
        return i, (Vin - R * i - q / C) / L
    for k in range(n + 1):
        if k % 5 == 0:
            xs.append(k * dt * 1e3)
            vc.append(q / C)
            cur.append(i)
        a1 = f(q, i)
        a2 = f(q + dt / 2 * a1[0], i + dt / 2 * a1[1])
        a3 = f(q + dt / 2 * a2[0], i + dt / 2 * a2[1])
        a4 = f(q + dt * a3[0], i + dt * a3[1])
        q += dt / 6 * (a1[0] + 2 * a2[0] + 2 * a3[0] + a4[0])
        i += dt / 6 * (a1[1] + 2 * a2[1] + 2 * a3[1] + a4[1])
    over = (max(vc) - Vin) / Vin * 100 if Vin else 0
    kind = "underdamped (rings)" if zeta < 1 else "critically damped" if abs(zeta - 1) < 1e-3 else "overdamped"
    return {"x": xs, "series": {"Vc": vc, "I": cur}, "xlabel": "time (ms)", "ylabel": "V / A", "log_x": False,
            "summary": [("Resonance", eng(w0 / 2 / math.pi, "Hz")), ("Damping ζ", f"{zeta:.3f}"), ("Response", kind),
                        ("Overshoot", f"{max(over, 0):.1f} %")]}


def _rl_step(v):
    tau = v["L"] / v["R"]
    xs = [5 * tau * i / 300 for i in range(301)]
    imax = v["V"] / v["R"]
    return {"x": [x * 1e3 for x in xs], "series": {"I (A)": [imax * (1 - math.exp(-x / tau)) for x in xs]},
            "xlabel": "time (ms)", "ylabel": "A", "log_x": False,
            "summary": [("τ = L/R", eng(tau, "s")), ("Final current", eng(imax, "A")), ("Flyback", "add a diode across the coil")]}


def _buck(v):
    Vin, Vout, L, f, Io = v["Vin"], v["Vout"], v["L"], v["f"], v["Iload"]
    if not 0 < Vout < Vin:
        raise ValueError("Vout must be between 0 and Vin")
    D = Vout / Vin
    T = 1 / f
    di = (Vin - Vout) * D * T / L
    xs, ys = [], []
    for k in range(4 * 100 + 1):
        t = k * T / 100
        ph = (t % T) / T
        i = Io - di / 2 + (di * ph / D if ph < D else di * (1 - (ph - D) / (1 - D)))
        xs.append(t * 1e6)
        ys.append(i)
    mode = "continuous" if Io > di / 2 else "discontinuous (light load): the real current touches zero"
    return {"x": xs, "series": {"I_L (A)": ys}, "xlabel": "time (µs)", "ylabel": "A", "log_x": False,
            "summary": [("Duty cycle", f"{D * 100:.1f} %"), ("Ripple ΔI", eng(di, "A")), ("Peak current", eng(Io + di / 2, "A")), ("Mode", mode)]}


def _astable555(v):
    Ra, Rb, C = v["Ra"], v["Rb"], v["C"]
    th, tl = 0.693 * (Ra + Rb) * C, 0.693 * Rb * C
    T = th + tl
    xs, ys = [], []
    for k in range(401):
        t = 3 * T * k / 400
        xs.append(t * 1e3)
        ys.append(5.0 if (t % T) < th else 0.0)
    return {"x": xs, "series": {"OUT (V)": ys}, "xlabel": "time (ms)", "ylabel": "V", "log_x": False,
            "summary": [("Frequency", eng(1 / T, "Hz")), ("Duty", f"{th / T * 100:.1f} %"), ("High / low", f"{eng(th, 's')} / {eng(tl, 's')}")]}


def _divider_load(v):
    Vin, R1, R2 = v["Vin"], v["R1"], v["R2"]
    xs = [R2 * 10 ** (-2 + 4 * i / 200) for i in range(201)]
    ys = [Vin * (R2 * rl / (R2 + rl)) / (R1 + R2 * rl / (R2 + rl)) for rl in xs]
    vo = Vin * R2 / (R1 + R2)
    return {"x": xs, "series": {"Vout": ys}, "xlabel": "load resistance (Ω)", "ylabel": "V", "log_x": True,
            "summary": [("Unloaded Vout", eng(vo, "V")), ("Source resistance", eng(R1 * R2 / (R1 + R2), "Ω")),
                        ("Load for 1 % error", f"> {eng(99 * R1 * R2 / (R1 + R2), 'Ω')}")]}


def _led(v):
    Vs, Vf, If = v["Vs"], v["Vf"], v["If"]
    R = (Vs - Vf) / If
    e24 = [1.0, 1.1, 1.2, 1.3, 1.5, 1.6, 1.8, 2.0, 2.2, 2.4, 2.7, 3.0, 3.3, 3.6, 3.9, 4.3, 4.7, 5.1, 5.6, 6.2, 6.8, 7.5, 8.2, 9.1]
    dec = 10 ** math.floor(math.log10(R)) if R > 0 else 1
    std = min((x * dec for x in e24 + [10]), key=lambda x: (x < R, abs(x - R)))
    xs = [Vf - 0.3 + 0.6 * i / 100 for i in range(101)]
    ys = [max(0.0, (Vs - x) / std) * 1e3 for x in xs]
    return {"x": xs, "series": {"I (mA) vs Vf": ys}, "xlabel": "LED forward voltage (V)", "ylabel": "mA", "log_x": False,
            "summary": [("Exact R", eng(R, "Ω")), ("Next E24 up", eng(std, "Ω")), ("Current with it", eng((Vs - Vf) / std, "A")),
                        ("Resistor power", eng((Vs - Vf) ** 2 / std, "W"))]}


def _pwm_motor(v):
    V, R, L, f, d = v["V"], v["R"], v["L"], v["f"], v["duty"]
    T, tau = 1 / f, v["L"] / v["R"]
    i, xs, ys, dt = 0.0, [], [], T / 200
    for k in range(int(12 * tau / dt) + 6 * 200):
        t = k * dt
        u = V if (t % T) / T < d else 0.0
        i += dt * (u - R * i) / L
        if t > 12 * tau - 3 * T or k > 6 * 200 + int(12 * tau / dt) - 600:
            xs.append(t * 1e6)
            ys.append(i)
    xs = [x - xs[0] for x in xs]
    return {"x": xs, "series": {"I (A)": ys}, "xlabel": "time (µs)", "ylabel": "A", "log_x": False,
            "summary": [("Mean current", eng(V * d / R, "A")), ("Ripple", eng(max(ys) - min(ys), "A")), ("τ = L/R", eng(tau, "s"))]}


def run_spice(netlist: Path, probe: str = "", tstop: str = "") -> dict:
    """Run a SPICE netlist with ngspice in batch mode and read back a transient (or the netlist's own analysis)."""
    ng = shutil.which("ngspice") or shutil.which("ngspice_con")
    if not ng:
        raise RuntimeError("ngspice is not installed: get it from ngspice.sourceforge.io (Windows: put ngspice_con.exe on PATH)")
    text = netlist.read_text(encoding="utf-8", errors="replace")
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / "out.txt"
        lines = [l for l in text.splitlines() if l.strip().lower() != ".end"]
        has_tran = any(l.strip().lower().startswith(".tran") for l in lines)
        if not has_tran:
            lines.append(f".tran {tstop or '10m'} uic" if False else f".tran 1u {tstop or '10m'}")
        nodes = probe or "all"
        lines += [".control", "run", f"wrdata {out.as_posix()} {nodes if nodes != 'all' else 'v(*)'}", "quit", ".endc", ".end"]
        net = Path(td) / "run.cir"
        net.write_text("\n".join(lines), encoding="utf-8")
        r = subprocess.run([ng, "-b", str(net)], capture_output=True, text=True, timeout=120)
        if not out.exists():
            raise RuntimeError((r.stdout + r.stderr)[-600:] or "ngspice wrote nothing")
        rows = [list(map(float, l.split())) for l in out.read_text().splitlines() if l.strip() and not l.lstrip().startswith(("#", "t"))]
    if not rows:
        raise RuntimeError("no samples")
    xs = [r[0] * 1e3 for r in rows]
    series = {}
    for j in range(1, len(rows[0]), 2):
        series[f"v{(j + 1) // 2}"] = [r[j] for r in rows]
    step = max(1, len(xs) // 600)
    return {"x": xs[::step], "series": {k: v[::step] for k, v in list(series.items())[:6]}, "xlabel": "time (ms)", "ylabel": "V",
            "log_x": False, "summary": [("Netlist", netlist.name), ("Samples", str(len(xs)))]}
