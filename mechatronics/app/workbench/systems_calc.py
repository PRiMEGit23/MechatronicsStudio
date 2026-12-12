#!/usr/bin/env python3
"""
systems_calc.py — Mechatronics Engineering Toolbox (stdlib only)

Subcommands
  arm-torque   Multi-link serial arm torque cascade (static + dynamic, safety factor)
  gear         Gear-ratio window, backlash and resolution at the end effector
  beam         Cantilever bending stress / deflection for printed or metal links
  power        Rail current budget, regulator loss/thermal, PSU + battery sizing
  awg          Wire gauge selection by ampacity and voltage drop
  trace        IPC-2221 PCB trace width for a given current / temperature rise
  pcb-score    Custom PCB necessity score (breakouts vs. carrier/PDB)

Every subcommand accepts --json for machine-readable output (used by the agent
via the eng-toolbox MCP server). Units are SI unless the flag name says otherwise.

Examples
  python tools/systems_calc.py arm-torque --links 0.16,0.14,0.07 \
      --link-masses 0.18,0.14,0.06 --joint-masses 0.0,0.45,0.30,0.20 \
      --payload 0.3 --ee-mass 0.12 --alpha 4 --base-yaw
  python tools/systems_calc.py gear --joint-torque 6.2 --motor-torque 0.45 \
      --motor-rpm 600 --joint-speed 90 --backlash-arcmin 30 --reach 0.37
  python tools/systems_calc.py beam --length 0.16 --load-kg 1.0 --section rect-tube \
      --w 40 --h 40 --t 3 --material petg
  python tools/systems_calc.py power --source-v 24 --rail VMOT:24:5.0:direct:1:0.5 \
      --rail 5V:5:2.5:buck:0.9 --rail 3V3:3.3:0.5:ldo --ldo-vin 5 --runtime-h 2
  python tools/systems_calc.py awg --current 5 --length 1.2 --voltage 24
  python tools/systems_calc.py trace --current 5 --dt 10 --oz 2
  python tools/systems_calc.py pcb-score --boards 6 --wires 40 --motors 4 --encoders 4
"""
from __future__ import annotations

import argparse
import json
import math
import sys

G = 9.80665

# --------------------------------------------------------------------------- #
# Reference data
# --------------------------------------------------------------------------- #
# Printed values are conservative XY-plane estimates for 0.4 mm nozzle, 100 %
# perimeters near load paths. Z (inter-layer) strength is ~50-70 % of these.
MATERIALS = {
    #            E [Pa]   yield/UTS used [Pa]  density [kg/m3]  note
    "pla":     (2.4e9,   35e6,  1240, "printed PLA, XY; creeps under sustained load, Tg ~60C"),
    "petg":    (1.8e9,   30e6,  1270, "printed PETG, XY; tougher, more flex"),
    "pa-cf":   (5.0e9,   60e6,  1150, "printed PA-CF, XY, dried; best stiffness/weight"),
    "abs":     (1.9e9,   30e6,  1050, "printed ABS/ASA, XY"),
    "al6061":  (69e9,    276e6, 2700, "6061-T6 aluminium"),
    "steel":   (200e9,   250e6, 7850, "mild steel"),
    "cf-tube": (70e9,    500e6, 1550, "pultruded carbon tube, axial-ish values"),
}

# AWG: diameter_mm, ohm_per_km (copper, 20C), conservative bundled-harness ampacity [A]
# (~60 % of single-conductor chassis-wiring values). Verify with insulation rating.
AWG_TABLE = [
    (30, 0.255, 338.6, 0.5),
    (28, 0.321, 212.9, 0.8),
    (26, 0.405, 133.9, 1.3),
    (24, 0.511, 84.2, 2.1),
    (22, 0.644, 52.96, 4.2),
    (20, 0.812, 33.31, 6.6),
    (18, 1.024, 20.95, 9.6),
    (16, 1.291, 13.17, 13.2),
    (14, 1.628, 8.28, 19.2),
    (12, 2.053, 5.21, 24.6),
    (10, 2.588, 3.28, 33.0),
]

STANDARD_RATIOS = {
    "gt2-belt (single stage)": [2, 3, 4, 5],
    "gt2-belt (two stage)": [9, 12, 16, 20, 25],
    "planetary (NEMA17 PG)": [3.71, 5.18, 13.73, 19.19, 26.85, 50.9, 99.5],
    "cycloidal (printed)": [10, 15, 20, 25, 30, 40],
    "strain-wave (harmonic)": [30, 50, 80, 100],
    "worm": [10, 20, 30, 40, 60],
}

STD_PSU_W = [36, 60, 100, 150, 200, 250, 320, 350, 480, 600, 800, 1000]


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def floats(s: str) -> list[float]:
    return [float(x) for x in s.split(",") if x.strip() != ""]


def emit(args, result: dict, lines: list[str]):
    if getattr(args, "json", False):
        print(json.dumps(result, indent=2))
    else:
        print("\n".join(lines))


def table(rows: list[list], headers: list[str]) -> list[str]:
    srows = [[str(c) for c in r] for r in rows]
    widths = [max(len(h), *(len(r[i]) for r in srows)) if srows else len(h)
              for i, h in enumerate(headers)]
    fmt = "  ".join("{:<%d}" % w for w in widths)
    out = [fmt.format(*headers), fmt.format(*["-" * w for w in widths])]
    out += [fmt.format(*r) for r in srows]
    return out


# --------------------------------------------------------------------------- #
# arm-torque
# --------------------------------------------------------------------------- #
def cmd_arm_torque(a):
    L = floats(a.links)
    mL = floats(a.link_masses)
    n = len(L)
    if len(mL) != n:
        sys.exit("--link-masses must have one value per link")
    mJ = floats(a.joint_masses) if a.joint_masses else [0.0] * n
    if len(mJ) == n + 1:
        # first value = base yaw actuator (sits on the base, loads nothing)
        mJ = mJ[1:]
    if len(mJ) != n:
        sys.exit("--joint-masses must have n or n+1 values (n = number of links)")

    # Positions measured along the fully-extended horizontal arm from pitch joint 0.
    joint_pos = [sum(L[:k]) for k in range(n)]          # joint k at start of link k
    tip = sum(L)
    # (mass, x, own_length or 0, index k of the first joint that does NOT carry it)
    masses = []
    for k in range(n):
        masses.append((mL[k], joint_pos[k] + L[k] / 2.0, L[k], k + 1))  # link k loads joints 0..k
        if k > 0:
            masses.append((mJ[k], joint_pos[k], 0.0, k))  # actuator at joint k loads joints 0..k-1
    masses.append((a.ee_mass, tip, 0.0, n))
    masses.append((a.payload, tip, 0.0, n))

    rows, res = [], []
    for j in range(n):
        xj = joint_pos[j]
        t_static, inertia = 0.0, 0.0
        for m, x, ln, upto in masses:
            if j >= upto:
                continue
            r = x - xj
            t_static += m * G * r
            inertia += m * r * r + (m * ln * ln / 12.0 if ln else 0.0)
        t_dyn = inertia * a.alpha
        t_total = (t_static + t_dyn) * a.sf
        res.append(dict(joint=f"J{j+2 if a.base_yaw else j+1}", axis="pitch",
                        static_Nm=round(t_static, 4), inertia_kgm2=round(inertia, 6),
                        dynamic_Nm=round(t_dyn, 4), design_Nm=round(t_total, 3)))
        rows.append([res[-1]["joint"], "pitch", f"{t_static:.3f}", f"{inertia:.5f}",
                     f"{t_dyn:.3f}", f"{t_total:.3f}"])

    if a.base_yaw:
        inertia = 0.0
        for m, x, ln, _ in masses:
            inertia += m * x * x + (m * ln * ln / 12.0 if ln else 0.0)
        t_dyn = inertia * a.alpha
        t_total = (t_dyn + a.yaw_friction) * a.sf
        res.insert(0, dict(joint="J1", axis="yaw", static_Nm=0.0, inertia_kgm2=round(inertia, 6),
                           dynamic_Nm=round(t_dyn, 4), design_Nm=round(t_total, 3),
                           note=f"includes {a.yaw_friction} Nm bearing/cable friction allowance"))
        rows.insert(0, ["J1", "yaw", "0.000", f"{inertia:.5f}", f"{t_dyn:.3f}", f"{t_total:.3f}"])

    result = dict(reach_m=tip, payload_kg=a.payload, alpha_rad_s2=a.alpha,
                  safety_factor=a.sf, joints=res,
                  assumptions=["arm fully extended horizontally (worst-case gravity)",
                               "links = uniform rods, actuators/EE/payload = point masses",
                               "dynamic = I*alpha about joint, Coriolis/centripetal ignored"])
    lines = [f"Arm torque cascade  reach={tip:.3f} m  payload={a.payload} kg  "
             f"alpha={a.alpha} rad/s^2  SF={a.sf}"]
    lines += table(rows, ["joint", "axis", "static Nm", "I kg.m2", "dyn Nm", "DESIGN Nm"])
    lines += ["", "Assumptions: " + "; ".join(result["assumptions"])]
    emit(a, result, lines)


# --------------------------------------------------------------------------- #
# gear
# --------------------------------------------------------------------------- #
def cmd_gear(a):
    min_ratio = a.joint_torque / (a.motor_torque * a.efficiency)
    max_speed_deg = a.motor_rpm * 6.0  # rpm -> deg/s
    max_ratio = max_speed_deg / a.joint_speed if a.joint_speed > 0 else float("inf")
    ok = min_ratio <= max_ratio
    cands = []
    for fam, ratios in STANDARD_RATIOS.items():
        for r in ratios:
            if min_ratio <= r <= max_ratio:
                cands.append((fam, r))
    backlash_rad = math.radians(a.backlash_arcmin / 60.0)
    tip_err_mm = a.reach * backlash_rad * 1000.0
    steps = a.steps_per_rev * a.microsteps
    pick = a.ratio or (cands[0][1] if cands else round(min_ratio * 1.2, 2))
    res_deg = 360.0 / (steps * pick)
    tip_res_mm = a.reach * math.radians(res_deg) * 1000.0
    out_torque = a.motor_torque * pick * a.efficiency
    out_speed = max_speed_deg / pick

    result = dict(min_ratio_for_torque=round(min_ratio, 2),
                  max_ratio_for_speed=round(max_ratio, 2), feasible=ok,
                  candidates=[dict(family=f, ratio=r) for f, r in cands],
                  evaluated_ratio=pick, joint_torque_available_Nm=round(out_torque, 3),
                  joint_speed_max_deg_s=round(out_speed, 1),
                  torque_margin=round(out_torque / a.joint_torque, 2),
                  backlash_tip_error_mm=round(tip_err_mm, 3),
                  step_resolution_deg=round(res_deg, 5),
                  tip_step_resolution_mm=round(tip_res_mm, 4))
    lines = [f"Ratio window: {min_ratio:.2f} (torque) .. {max_ratio:.2f} (speed)  "
             f"-> {'FEASIBLE' if ok else 'INFEASIBLE: bigger motor or lower speed target'}"]
    if cands:
        lines += ["Standard ratios inside window:"]
        lines += [f"  - {f}: {r}:1" for f, r in cands]
    lines += [f"Evaluated {pick}:1 -> {out_torque:.2f} Nm available "
              f"(margin x{out_torque / a.joint_torque:.2f}), max {out_speed:.1f} deg/s",
              f"Backlash {a.backlash_arcmin} arcmin -> +/-{tip_err_mm:.2f} mm at {a.reach} m reach",
              f"Step resolution {res_deg:.4f} deg -> {tip_res_mm:.3f} mm at tip "
              f"({a.steps_per_rev}x{a.microsteps} microsteps)"]
    if a.motor_type == "stepper":
        lines += ["Note: stepper torque falls with speed; check pull-out curve at "
                  f"{out_speed * pick / 6.0:.0f} rpm, use <=50-60 % of holding torque."]
    emit(a, result, lines)


# --------------------------------------------------------------------------- #
# beam
# --------------------------------------------------------------------------- #
def section_props(a):
    mm = 1e-3
    s = a.section
    if s == "rect":
        b, h = a.w * mm, a.h * mm
        I, c, A = b * h ** 3 / 12, h / 2, b * h
    elif s == "rect-tube":
        b, h, t = a.w * mm, a.h * mm, a.t * mm
        bi, hi = b - 2 * t, h - 2 * t
        I, c, A = (b * h ** 3 - bi * hi ** 3) / 12, h / 2, b * h - bi * hi
    elif s == "circ":
        d = a.d * mm
        I, c, A = math.pi * d ** 4 / 64, d / 2, math.pi * d ** 2 / 4
    elif s == "tube":
        do, di = a.od * mm, a.id * mm
        I, c, A = math.pi * (do ** 4 - di ** 4) / 64, do / 2, math.pi * (do ** 2 - di ** 2) / 4
    else:
        sys.exit("unknown section")
    return I, c, A


def cmd_beam(a):
    E, sy, rho, note = MATERIALS[a.material]
    if a.e_override:
        E = a.e_override * 1e9
    I, c, A = section_props(a)
    F = a.load_n if a.load_n is not None else a.load_kg * G
    Lm = a.length
    w_self = rho * A * G  # N/m
    M = F * Lm + w_self * Lm ** 2 / 2
    sigma = M * c / I
    delta = F * Lm ** 3 / (3 * E * I) + w_self * Lm ** 4 / (8 * E * I)
    slope = F * Lm ** 2 / (2 * E * I)
    sf = sy / sigma if sigma > 0 else float("inf")
    verdict = "OK" if sf >= a.sf_target and delta * 1000 <= a.max_defl_mm else "REVISE"
    result = dict(material=a.material, material_note=note, E_GPa=E / 1e9, I_mm4=I * 1e12,
                  area_mm2=A * 1e6, mass_g=rho * A * Lm * 1000, root_moment_Nm=M,
                  stress_MPa=sigma / 1e6, safety_factor=sf, tip_deflection_mm=delta * 1000,
                  tip_slope_deg=math.degrees(slope), verdict=verdict)
    result = {k: (round(v, 4) if isinstance(v, float) else v) for k, v in result.items()}
    lines = [f"Cantilever {a.section} L={Lm} m, F={F:.2f} N, material={a.material} ({note})",
             f"  I = {I * 1e12:.0f} mm^4   A = {A * 1e6:.1f} mm^2   link mass ~ {rho * A * Lm * 1000:.0f} g (solid-equivalent)",
             f"  root moment {M:.3f} Nm  stress {sigma / 1e6:.2f} MPa  SF {sf:.2f} (target {a.sf_target})",
             f"  tip deflection {delta * 1000:.3f} mm (limit {a.max_defl_mm})  slope {math.degrees(slope):.3f} deg",
             f"  -> {verdict}",
             "  Printed parts: orient so bending stress runs along layers (XY), not across them."]
    emit(a, result, lines)


# --------------------------------------------------------------------------- #
# power
# --------------------------------------------------------------------------- #
def cmd_power(a):
    rails = []
    for spec in a.rail:
        p = spec.split(":")
        if len(p) < 4:
            sys.exit(f"bad --rail '{spec}': NAME:VOLTS:AMPS_PEAK:TYPE[:EFF][:DUTY]")
        name, v, i, typ = p[0], float(p[1]), float(p[2]), p[3].lower()
        eff = float(p[4]) if len(p) > 4 and p[4] else (0.9 if typ == "buck" else 1.0)
        duty = float(p[5]) if len(p) > 5 and p[5] else 1.0
        rails.append((name, v, i, typ, eff, duty))

    rows, res = [], []
    p_in_peak = p_in_avg = 0.0
    for name, v, i, typ, eff, duty in rails:
        pout = v * i
        if typ == "ldo":
            vin = a.ldo_vin or a.source_v
            loss = (vin - v) * i
            pin = vin * i
            trise = loss * a.theta_ja
            warn = "HOT: use buck" if a.ambient_c + trise > 100 else ""
        elif typ == "buck":
            pin = pout / eff
            loss = pin - pout
            trise, warn = None, ""
        else:  # direct
            pin, loss, trise, warn = pout, 0.0, None, ""
        p_in_peak += pin
        p_in_avg += pin * duty
        res.append(dict(rail=name, volts=v, amps_peak=i, type=typ, eff=eff, duty=duty,
                        p_out_W=round(pout, 2), p_in_W=round(pin, 2), loss_W=round(loss, 2),
                        reg_temp_rise_C=round(trise, 1) if trise is not None else None, warning=warn))
        rows.append([name, f"{v:g}", f"{i:g}", typ, f"{eff:g}", f"{duty:g}", f"{pout:.1f}",
                     f"{pin:.1f}", f"{loss:.2f}", f"{trise:.0f}C" if trise is not None else "-", warn])

    psu_need = p_in_peak * a.margin
    psu_pick = next((w for w in STD_PSU_W if w >= psu_need), None)
    i_src = psu_need / a.source_v
    result = dict(source_v=a.source_v, input_peak_W=round(p_in_peak, 1),
                  input_avg_W=round(p_in_avg, 1), margin=a.margin,
                  psu_required_W=round(psu_need, 1), psu_standard_W=psu_pick,
                  source_current_A=round(i_src, 2), rails=res)
    lines = [f"Power budget from {a.source_v} V source"]
    lines += table(rows, ["rail", "V", "Ipk", "type", "eff", "duty", "Pout", "Pin", "loss", "dT", "warn"])
    lines += ["", f"Input power: peak {p_in_peak:.1f} W, average {p_in_avg:.1f} W",
              f"PSU: need >= {psu_need:.1f} W (x{a.margin} margin) -> pick {psu_pick} W "
              f"({i_src:.2f} A at {a.source_v} V)"]
    if a.runtime_h or a.battery_wh:
        usable = a.dod * a.batt_eff
        if a.runtime_h:
            wh_needed = p_in_avg * a.runtime_h / usable
            result["battery_Wh_required"] = round(wh_needed, 1)
            cells = max(1, round(a.source_v / 3.7))
            ah = wh_needed / (cells * 3.7)
            result["battery_suggestion"] = f"{cells}S Li-ion/LiPo, >= {ah:.2f} Ah"
            lines.append(f"Battery for {a.runtime_h} h: >= {wh_needed:.1f} Wh "
                         f"(DoD {a.dod}, eff {a.batt_eff}) -> ~{cells}S {ah:.2f} Ah")
            c_rate = (p_in_peak / (cells * 3.7)) / ah if ah else 0
            result["peak_C_rate"] = round(c_rate, 2)
            lines.append(f"  peak discharge {c_rate:.2f} C -> choose a pack rated above this")
        if a.battery_wh:
            rt = a.battery_wh * usable / p_in_avg if p_in_avg else float("inf")
            result["runtime_h_with_battery"] = round(rt, 2)
            lines.append(f"Runtime on {a.battery_wh} Wh pack: {rt:.2f} h at average load")
    lines.append("Add: inrush/back-EMF (bulk cap + TVS on VMOT), fuse ~1.25-1.5x steady current.")
    emit(a, result, lines)


# --------------------------------------------------------------------------- #
# awg
# --------------------------------------------------------------------------- #
def cmd_awg(a):
    chosen, rows = None, []
    for awg, dia, ohm_km, amp in AWG_TABLE:  # thinnest first
        r_loop = ohm_km / 1000.0 * a.length * 2
        vdrop = a.current * r_loop
        pct = vdrop / a.voltage * 100 if a.voltage else 0
        ok = amp >= a.current and pct <= a.max_drop_pct
        rows.append([awg, f"{dia:.3f}", f"{amp:g}", f"{vdrop:.3f}", f"{pct:.2f}%", "OK" if ok else ""])
        if ok and chosen is None:
            chosen = dict(awg=awg, diameter_mm=dia, ampacity_A=amp, vdrop_V=round(vdrop, 3),
                          vdrop_pct=round(pct, 2), power_loss_W=round(a.current ** 2 * r_loop, 3))
    result = dict(current_A=a.current, one_way_length_m=a.length, voltage=a.voltage,
                  max_drop_pct=a.max_drop_pct, recommended=chosen)
    lines = [f"Wire sizing: {a.current} A over {a.length} m one-way at {a.voltage} V "
             f"(max drop {a.max_drop_pct} %)"]
    lines += table(rows, ["AWG", "dia mm", "amp A", "Vdrop", "drop", ""])
    lines.append(f"-> Recommended: {chosen['awg']} AWG" if chosen else "-> Nothing in table fits; split the run")
    lines.append("Use silicone-insulated stranded wire through moving joints; twist pairs for motor phases.")
    emit(a, result, lines)


# --------------------------------------------------------------------------- #
# trace (IPC-2221)
# --------------------------------------------------------------------------- #
def cmd_trace(a):
    k = 0.024 if a.internal else 0.048
    area_mil2 = (a.current / (k * a.dt ** 0.44)) ** (1 / 0.725)
    thick_mil = a.oz * 1.378
    w_mil = area_mil2 / thick_mil
    w_mm = w_mil * 0.0254
    result = dict(current_A=a.current, temp_rise_C=a.dt, copper_oz=a.oz,
                  layer="internal" if a.internal else "external",
                  width_mm=round(w_mm, 3), width_mil=round(w_mil, 1),
                  recommended_mm=round(max(w_mm * 1.25, 0.2), 2))
    lines = [f"IPC-2221 {result['layer']} trace, {a.current} A, dT {a.dt} C, {a.oz} oz",
             f"  minimum width {w_mm:.3f} mm ({w_mil:.1f} mil); "
             f"use >= {result['recommended_mm']} mm (25 % margin) or a copper pour"]
    emit(a, result, lines)


# --------------------------------------------------------------------------- #
# pcb-score
# --------------------------------------------------------------------------- #
def cmd_pcb_score(a):
    score, why = 0, []

    def add(pts, cond, reason):
        nonlocal score
        if cond:
            score += pts
            why.append(f"+{pts} {reason}")

    add(min(20, a.boards * 3), a.boards >= 4, f"{a.boards} separate breakout modules")
    add(min(20, a.wires // 3), a.wires >= 25, f"{a.wires} inter-board wires (failure points)")
    add(10, a.current_max >= 5, f"{a.current_max} A peak current — needs proper copper/connectors")
    add(min(12, a.motors * 3), a.motors >= 3, f"{a.motors} motor channels")
    add(min(10, a.encoders * 2), a.encoders >= 3, f"{a.encoders} encoders")
    add(8, a.can, "CAN/RS-485 bus termination and transceivers")
    add(10, a.space_constrained, "enclosure space constrained")
    add(8, a.vibration, "vibration / moving platform (dupont wires loosen)")
    add(min(15, a.units // 2), a.units >= 5, f"{a.units} units planned")
    if a.prototype_only:
        score -= 15
        why.append("-15 one-off prototype, design still changing")
    score = max(0, min(100, score))
    if score >= 60:
        rec = "CUSTOM: carrier board for MCU + drivers + connectors, with integrated PDB"
    elif score >= 35:
        rec = "HYBRID: COTS MCU/driver modules on a simple custom carrier or PDB (2-layer)"
    else:
        rec = "BREAKOUTS: COTS modules + perfboard/terminal blocks; revisit after rev A"
    result = dict(score=score, recommendation=rec, reasons=why)
    lines = [f"PCB necessity score: {score}/100", f"-> {rec}"] + [f"   {w}" for w in why]
    emit(a, result, lines)


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def build_parser():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    def sp(name, fn, help_):
        s = sub.add_parser(name, help=help_)
        s.add_argument("--json", action="store_true", help="JSON output")
        s.set_defaults(fn=fn)
        return s

    s = sp("arm-torque", cmd_arm_torque, "multi-link arm torque cascade")
    s.add_argument("--links", required=True, help="pitch link lengths in m, base->tip, e.g. 0.16,0.14,0.07")
    s.add_argument("--link-masses", required=True, help="kg per link (structure only)")
    s.add_argument("--joint-masses", default="", help="actuator kg per joint (n or n+1 incl. base yaw)")
    s.add_argument("--payload", type=float, default=0.0, help="kg at tip")
    s.add_argument("--ee-mass", type=float, default=0.0, help="end-effector/gripper kg")
    s.add_argument("--alpha", type=float, default=3.0, help="design angular acceleration rad/s^2")
    s.add_argument("--sf", type=float, default=2.0, help="safety factor (>=2.0)")
    s.add_argument("--base-yaw", action="store_true", help="add a base yaw joint J1")
    s.add_argument("--yaw-friction", type=float, default=0.2, help="yaw friction allowance Nm")

    s = sp("gear", cmd_gear, "gear ratio / backlash / resolution")
    s.add_argument("--joint-torque", type=float, required=True, help="design torque at joint Nm")
    s.add_argument("--motor-torque", type=float, required=True, help="usable motor torque Nm")
    s.add_argument("--motor-rpm", type=float, required=True, help="max usable motor rpm")
    s.add_argument("--joint-speed", type=float, required=True, help="target joint speed deg/s")
    s.add_argument("--efficiency", type=float, default=0.8)
    s.add_argument("--backlash-arcmin", type=float, default=30.0)
    s.add_argument("--reach", type=float, default=0.4, help="lever arm to tip m")
    s.add_argument("--ratio", type=float, default=None, help="evaluate a specific ratio")
    s.add_argument("--steps-per-rev", type=int, default=200)
    s.add_argument("--microsteps", type=int, default=16)
    s.add_argument("--motor-type", choices=["stepper", "bldc", "servo"], default="stepper")

    s = sp("beam", cmd_beam, "cantilever link stress/deflection")
    s.add_argument("--length", type=float, required=True, help="m")
    g = s.add_mutually_exclusive_group(required=True)
    g.add_argument("--load-n", type=float)
    g.add_argument("--load-kg", type=float)
    s.add_argument("--section", choices=["rect", "rect-tube", "circ", "tube"], required=True)
    for f in ("w", "h", "t", "d", "od", "id"):
        s.add_argument(f"--{f}", type=float, default=0.0, help="mm")
    s.add_argument("--material", choices=list(MATERIALS), default="petg")
    s.add_argument("--e-override", type=float, default=None, help="E in GPa")
    s.add_argument("--sf-target", type=float, default=2.0)
    s.add_argument("--max-defl-mm", type=float, default=0.5)

    s = sp("power", cmd_power, "rail budget, PSU and battery sizing")
    s.add_argument("--source-v", type=float, required=True)
    s.add_argument("--rail", action="append", required=True,
                   help="NAME:VOLTS:AMPS_PEAK:TYPE[:EFF][:DUTY], TYPE=direct|buck|ldo")
    s.add_argument("--ldo-vin", type=float, default=None, help="LDO input voltage (default source)")
    s.add_argument("--theta-ja", type=float, default=50.0, help="LDO package C/W")
    s.add_argument("--ambient-c", type=float, default=35.0)
    s.add_argument("--margin", type=float, default=1.3)
    s.add_argument("--runtime-h", type=float, default=None)
    s.add_argument("--battery-wh", type=float, default=None)
    s.add_argument("--dod", type=float, default=0.8)
    s.add_argument("--batt-eff", type=float, default=0.9)

    s = sp("awg", cmd_awg, "wire gauge")
    s.add_argument("--current", type=float, required=True)
    s.add_argument("--length", type=float, required=True, help="one-way m")
    s.add_argument("--voltage", type=float, default=24.0)
    s.add_argument("--max-drop-pct", type=float, default=3.0)

    s = sp("trace", cmd_trace, "IPC-2221 trace width")
    s.add_argument("--current", type=float, required=True)
    s.add_argument("--dt", type=float, default=10.0, help="allowed temp rise C")
    s.add_argument("--oz", type=float, default=1.0)
    s.add_argument("--internal", action="store_true")

    s = sp("pcb-score", cmd_pcb_score, "custom PCB necessity scoring")
    s.add_argument("--boards", type=int, default=0)
    s.add_argument("--wires", type=int, default=0)
    s.add_argument("--current-max", type=float, default=0.0)
    s.add_argument("--motors", type=int, default=0)
    s.add_argument("--encoders", type=int, default=0)
    s.add_argument("--can", action="store_true")
    s.add_argument("--space-constrained", action="store_true")
    s.add_argument("--vibration", action="store_true")
    s.add_argument("--units", type=int, default=1)
    s.add_argument("--prototype-only", action="store_true")
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
