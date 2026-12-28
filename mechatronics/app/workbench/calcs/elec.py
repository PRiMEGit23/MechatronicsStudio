"""Electrical / electronics calculations."""
from __future__ import annotations

import math

from . import calc, r

E24 = [1.0, 1.1, 1.2, 1.3, 1.5, 1.6, 1.8, 2.0, 2.2, 2.4, 2.7, 3.0, 3.3, 3.6, 3.9, 4.3, 4.7, 5.1, 5.6, 6.2, 6.8, 7.5, 8.2, 9.1]
E96 = [round(10 ** (i / 96), 2) for i in range(96)]


def _series(name):
    base = E24 if name.upper() == "E24" else E96
    return [b * 10 ** k for k in range(0, 7) for b in base]


_AWG = {24: 0.205, 22: 0.326, 20: 0.518, 18: 0.823, 16: 1.31, 14: 2.08, 12: 3.31, 10: 5.26, 8: 8.37, 6: 13.3}
_MM2 = (0.25, 0.5, 0.75, 1.0, 1.5, 2.5, 4.0, 6.0, 10.0, 16.0)


@calc("elec", "Copper wire size for a DC run: smallest AWG and mm2 size within the voltage drop and 6.5 A/mm2, with the drop.",
      current_A="load current", distance_m="from supply to load, one way: the return wire is added here", supply_V="supply voltage", max_drop_pct="allowed drop in percent")
def wire_size(current_A: float, distance_m: float, supply_V: float, max_drop_pct: float = 3.0):
    if min(current_A, distance_m, supply_V, max_drop_pct) <= 0:
        raise ValueError("every input must be above zero")
    rho = 0.0175
    by_drop = rho * 2 * distance_m * current_A / (supply_V * max_drop_pct / 100)
    need = max(by_drop, current_A / 6.5)

    def drop(area):
        v = rho * 2 * distance_m * current_A / area
        return {"drop_V": r(v, 3), "drop_pct": r(100 * v / supply_V, 3)}
    awg = next(((g, a) for g, a in _AWG.items() if a >= need), None)
    mm2 = next((a for a in _MM2 if a >= need), None)
    return {"needed_mm2": r(need, 3), "set_by": "voltage drop" if by_drop >= need else "current",
            "awg": {"size": awg[0], "area_mm2": awg[1], **drop(awg[1])} if awg else "thicker than AWG 6",
            "metric": {"area_mm2": mm2, **drop(mm2)} if mm2 else "thicker than 16 mm2",
            "formula": "A = rho * 2 L * I / dV", "assumptions": ["copper at 20 C, 0.0175 ohm mm2/m", "wire out and back",
                                                                  "bundled or hot wire carries less: check its insulation"]}


@calc("elec", "LED series resistor: exact value, nearest E12/E24 values that do not exceed the current, power and rating.",
      supply_V="supply voltage", led_V="forward voltage of the LED (red ~2.0, white/blue ~3.2)", current_mA="LED current",
      n_series="LEDs in series on this resistor")
def led_resistor(supply_V: float, led_V: float, current_mA: float, n_series: int = 1):
    drop = supply_V - led_V * n_series
    if drop <= 0 or current_mA <= 0:
        raise ValueError(f"the supply ({supply_V} V) must be higher than the LEDs need ({led_V * n_series} V)")
    exact = drop / (current_mA / 1000)
    e24 = next(v for v in _series("E24") if v >= exact * 0.999)
    e12 = next(b * 10 ** k for k in range(0, 7) for b in E24[::2] if b * 10 ** k >= exact * 0.999)
    power = drop ** 2 / e24
    rating = next((w for w in (0.125, 0.25, 0.5, 1, 2, 3, 5, 10) if w >= power * 1.6), None)
    return {"exact_ohm": r(exact), "e24_ohm": r(e24), "e12_ohm": r(e12), "current_with_e24_mA": r(drop / e24 * 1000),
            "power_with_e24_W": r(power), "resistor_rating_W": rating or "more than 10",
            "formula": "R=(Vs-n*Vf)/I; P=(Vs-n*Vf)^2/R"}


@calc("elec", "Voltage divider: output, current, and the best standard resistor pair for a target ratio.",
      vin_V="input voltage", vout_target_V="desired output", r_total_kohm="approximate R1+R2 to aim for",
      series="E24|E96", r1_ohm="top resistor (to analyse an existing divider)", r2_ohm="bottom resistor")
def voltage_divider(vin_V: float, vout_target_V: float | None = None, r_total_kohm: float = 100.0, series: str = "E24",
                    r1_ohm: float | None = None, r2_ohm: float | None = None):
    if r1_ohm and r2_ohm:
        vo = vin_V * r2_ohm / (r1_ohm + r2_ohm)
        return {"vout_V": r(vo), "current_uA": r(vin_V / (r1_ohm + r2_ohm) * 1e6),
                "thevenin_ohm": r(r1_ohm * r2_ohm / (r1_ohm + r2_ohm)), "formula": "Vo=Vin*R2/(R1+R2)"}
    if vout_target_V is None:
        raise ValueError("give vout_target_V or r1_ohm and r2_ohm")
    best = None
    vals = [v for v in _series(series) if 100 <= v <= 10e6]
    target = r_total_kohm * 1000
    for r2 in vals:
        r1_ideal = r2 * (vin_V / vout_target_V - 1)
        r1 = min(vals, key=lambda v: abs(v - r1_ideal))
        vo = vin_V * r2 / (r1 + r2)
        score = abs(vo - vout_target_V) / vout_target_V + 0.02 * abs(math.log((r1 + r2) / target))
        if best is None or score < best[0]:
            best = (score, r1, r2, vo)
    _, r1, r2, vo = best
    return {"r1_ohm": r1, "r2_ohm": r2, "vout_V": r(vo), "error_pct": r(100 * (vo - vout_target_V) / vout_target_V),
            "current_uA": r(vin_V / (r1 + r2) * 1e6), "formula": "Vo=Vin*R2/(R1+R2)",
            "assumptions": ["load impedance >> Thevenin resistance (add a buffer or a cap for ADCs)"]}


@calc("elec", "First-order RC low-pass: cutoff, or the R for a target cutoff; time constant.",
      r_ohm="resistance", c_uF="capacitance", fc_Hz="target cutoff (gives R when r_ohm omitted)")
def rc_filter(c_uF: float, r_ohm: float | None = None, fc_Hz: float | None = None):
    C = c_uF * 1e-6
    if r_ohm is None:
        if not fc_Hz:
            raise ValueError("give r_ohm or fc_Hz")
        r_ohm = 1 / (2 * math.pi * fc_Hz * C)
    fc = 1 / (2 * math.pi * r_ohm * C)
    return {"r_ohm": r(r_ohm), "fc_Hz": r(fc), "tau_ms": r(r_ohm * C * 1000), "settle_5tau_ms": r(5 * r_ohm * C * 1000),
            "formula": "fc=1/(2 pi R C)"}


@calc("elec", "Synchronous buck converter: duty, inductor, output capacitor, input ripple current.",
      vin_max_V="max input", vin_min_V="min input", vout_V="output", iout_A="load current",
      fsw_kHz="switching frequency", ripple_ratio="inductor ripple / Iout (0.2-0.4)", vripple_mV="allowed output ripple",
      esr_mohm="output capacitor ESR")
def buck_design(vin_max_V: float, vout_V: float, iout_A: float, fsw_kHz: float = 500, ripple_ratio: float = 0.3,
                vripple_mV: float = 20, vin_min_V: float | None = None, esr_mohm: float = 10):
    f = fsw_kHz * 1e3
    D = vout_V / vin_max_V
    dI = ripple_ratio * iout_A
    L = (vin_max_V - vout_V) * D / (f * dI)
    C = dI / (8 * f * (vripple_mV / 1000 - dI * esr_mohm / 1000)) if vripple_mV / 1000 > dI * esr_mohm / 1000 else float("inf")
    Dmin = vout_V / (vin_min_V or vin_max_V)
    return {"duty_at_vin_max": r(D), "duty_at_vin_min": r(Dmin), "inductor_uH": r(L * 1e6),
            "inductor_peak_A": r(iout_A + dI / 2), "inductor_sat_min_A": r(1.3 * (iout_A + dI / 2)),
            "cout_min_uF": r(C * 1e6) if C != float("inf") else "ESR too high for ripple target",
            "cin_rms_A": r(iout_A * math.sqrt(Dmin * (1 - Dmin))),
            "formula": "L=(Vin-Vo)D/(f dI); C=dI/(8 f (dV-dI*ESR)); Icin_rms=Io*sqrt(D(1-D))",
            "assumptions": ["CCM; use the regulator datasheet's compensation and layout guidance"]}


@calc("elec", "MOSFET losses and junction temperature (conduction + switching + gate drive).",
      rds_on_mohm="Rds(on) at hot temperature", i_rms_A="RMS drain current", vds_V="switched voltage",
      i_sw_A="current at switching", fsw_kHz="switching frequency (0 for static switch)",
      t_rise_ns="rise time", t_fall_ns="fall time", qg_nC="total gate charge", vgs_V="gate drive voltage",
      rth_ja_C_W="junction-ambient thermal resistance", ambient_C="ambient")
def mosfet_loss(rds_on_mohm: float, i_rms_A: float, vds_V: float = 0.0, i_sw_A: float = 0.0, fsw_kHz: float = 0.0,
                t_rise_ns: float = 20, t_fall_ns: float = 20, qg_nC: float = 20, vgs_V: float = 10,
                rth_ja_C_W: float = 40, ambient_C: float = 35):
    f = fsw_kHz * 1e3
    Pc = i_rms_A ** 2 * rds_on_mohm / 1000
    Ps = 0.5 * vds_V * i_sw_A * (t_rise_ns + t_fall_ns) * 1e-9 * f
    Pg = qg_nC * 1e-9 * vgs_V * f
    Tj = ambient_C + (Pc + Ps) * rth_ja_C_W
    return {"conduction_W": r(Pc), "switching_W": r(Ps), "gate_drive_W": r(Pg), "total_W": r(Pc + Ps),
            "Tj_C": r(Tj), "ok": Tj < 125, "formula": "Pc=I^2 Rds; Ps=0.5 V I (tr+tf) f; Tj=Ta+P*Rth"}


@calc("elec", "I2C pull-up resistor range for bus capacitance and speed.",
      vcc_V="bus voltage", bus_capacitance_pF="total bus capacitance", mode="standard|fast|fast-plus")
def i2c_pullup(vcc_V: float = 3.3, bus_capacitance_pF: float = 100, mode: str = "fast"):
    tr = {"standard": 1000e-9, "fast": 300e-9, "fast-plus": 120e-9}[mode]
    iol = 0.020 if mode == "fast-plus" else 0.003
    rmin = (vcc_V - 0.4) / iol
    rmax = tr / (0.8473 * bus_capacitance_pF * 1e-12)
    pick = min((v for v in _series("E24") if rmin <= v <= rmax), default=None, key=lambda v: abs(v - (rmin * rmax) ** 0.5))
    return {"r_min_ohm": r(rmin), "r_max_ohm": r(rmax), "suggested_ohm": pick, "feasible": rmin <= rmax,
            "formula": "Rmin=(Vcc-VOL)/IOL; Rmax=tr/(0.8473 Cb) (NXP UM10204)"}


@calc("elec", "CAN bus: max length for bit rate, termination and stub guidance.",
      bitrate_kbps="bit rate", length_m="planned trunk length")
def can_bus(bitrate_kbps: float = 500, length_m: float | None = None):
    table = [(1000, 40), (500, 100), (250, 250), (125, 500), (50, 1000)]
    maxlen = next((l for br, l in table if bitrate_kbps >= br), 1000)
    res = {"max_trunk_m_typical": maxlen, "termination": "120 ohm at both physical ends (60 ohm measured between H and L)",
           "max_stub_m": 0.3 if bitrate_kbps >= 500 else 1.0,
           "formula": "propagation-delay rule of thumb (~5 ns/m, sample point 75-87.5 %)"}
    if length_m is not None:
        res["ok"] = length_m <= maxlen
    return res


@calc("elec", "NTC thermistor temperature from resistance (Beta model) and divider ADC reading.",
      r_ohm="measured resistance", r25_ohm="resistance at 25 C", beta="Beta (K)")
def ntc_temperature(r_ohm: float, r25_ohm: float = 10000, beta: float = 3950):
    T = 1 / (1 / 298.15 + math.log(r_ohm / r25_ohm) / beta) - 273.15
    return {"temperature_C": r(T), "formula": "1/T=1/T25+ln(R/R25)/B"}


@calc("elec", "Battery pack from cells: voltage, energy, current capability, runtime.",
      cells_series="S", cells_parallel="P", cell_nominal_V="3.6-3.7 Li-ion, 3.2 LiFePO4",
      cell_capacity_Ah="cell capacity", cell_max_A="continuous discharge per cell",
      cell_ir_mohm="cell internal resistance", load_W="average load", load_peak_A="peak current",
      dod="usable depth of discharge")
def battery_pack(cells_series: int, cells_parallel: int, cell_capacity_Ah: float, cell_nominal_V: float = 3.6,
                 cell_max_A: float = 10, cell_ir_mohm: float = 30, load_W: float = 0.0, load_peak_A: float = 0.0,
                 dod: float = 0.8):
    V = cells_series * cell_nominal_V
    Ah = cells_parallel * cell_capacity_Ah
    Wh = V * Ah
    Rpack = cell_ir_mohm / 1000 * cells_series / cells_parallel
    res = {"nominal_V": r(V), "full_V": r(cells_series * (4.2 if cell_nominal_V > 3.4 else 3.65)),
           "empty_V": r(cells_series * (3.0 if cell_nominal_V > 3.4 else 2.5)), "capacity_Ah": r(Ah), "energy_Wh": r(Wh),
           "usable_Wh": r(Wh * dod), "dod_used": dod,
           "max_continuous_A": r(cell_max_A * cells_parallel), "pack_resistance_mohm": r(Rpack * 1000),
           "assumptions": ["use a BMS with cell balancing and over-current cut-off", "Wh > 100 has air-travel limits"]}
    if load_W:
        res["runtime_h"] = r(Wh * dod / load_W)
    else:
        res["note"] = "no load_W given, so no runtime: runtime = usable_Wh / load"
    if load_peak_A:
        res["sag_at_peak_V"] = r(load_peak_A * Rpack)
        res["peak_ok"] = load_peak_A <= cell_max_A * cells_parallel
    return res


@calc("elec", "Stepper positioning: angle per microstep at the output, steps per revolution, and steps per mm for a screw or belt.",
      steps_per_rev="full steps per motor revolution", microsteps="16 for 1/16 microstepping",
      reduction="gear reduction N of N:1 (5 for a 5:1 gearbox)", travel_mm_per_rev="screw lead, or pulley teeth x belt pitch, per output revolution")
def stepper_steps(steps_per_rev: float = 200, microsteps: float = 16, reduction: float = 1.0, travel_mm_per_rev: float | None = None):
    if min(steps_per_rev, microsteps, reduction) <= 0:
        raise ValueError("steps_per_rev, microsteps and reduction must be positive")
    per_rev = steps_per_rev * microsteps * reduction
    out = {"microsteps_per_output_rev": r(per_rev), "output_deg_per_microstep": r(360 / per_rev),
           "output_deg_per_full_step": r(360 / (steps_per_rev * reduction)),
           "formula": "deg = 360/(steps x microsteps x N); steps/mm = steps x microsteps x N / travel per rev",
           "assumptions": ["microsteps improve smoothness; true accuracy stays near +/-5 % of a full step, before backlash"]}
    if travel_mm_per_rev:
        out.update(steps_per_mm=r(per_rev / travel_mm_per_rev), mm_per_microstep=r(travel_mm_per_rev / per_rev))
    return out


@calc("elec", "Stepper motor high-speed limit from supply voltage and winding inductance (rough).",
      supply_V="driver supply", inductance_mH="phase inductance", current_A="phase current",
      steps_per_rev="full steps per revolution")
def stepper_speed_limit(supply_V: float, inductance_mH: float, current_A: float, steps_per_rev: int = 200):
    t = inductance_mH * 1e-3 * current_A / supply_V
    f = 1 / (2 * t)
    return {"current_rise_time_ms": r(t * 1000), "max_full_steps_per_s": r(f), "approx_corner_rpm": r(f / steps_per_rev * 60),
            "formula": "t=L I/V; f_max~1/(2t)",
            "assumptions": ["first-order estimate ignoring back-EMF; torque falls quickly above this speed; "
                            "rule of thumb supply <= 32*sqrt(L_mH) V"],
            "max_recommended_supply_V": r(32 * math.sqrt(inductance_mH))}


@calc("elec", "ADC / encoder resolution and the resulting positional resolution at a lever arm.",
      bits="resolution bits", vref_V="ADC reference (for ADCs)", lever_mm="radius to convert angle to distance")
def resolution(bits: int, vref_V: float = 0.0, lever_mm: float = 0.0):
    counts = 2 ** bits
    res = {"counts": counts, "angle_res_deg": r(360 / counts)}
    if vref_V:
        res["lsb_mV"] = r(vref_V / counts * 1000)
    if lever_mm:
        res["linear_res_mm"] = r(2 * math.pi * lever_mm / counts)
    return res
