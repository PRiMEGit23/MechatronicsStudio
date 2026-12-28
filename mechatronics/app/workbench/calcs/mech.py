"""Machine elements and structural calculations."""
from __future__ import annotations

import math
import re

from . import calc, evaluate, r

# ISO 898-1 proof strength (MPa) and yield for metric bolts; A2-70 per ISO 3506 (yield 450 used as proof)
BOLT_CLASSES = {"4.6": (225, 240), "5.6": (280, 300), "8.8": (600, 640), "10.9": (830, 940),
                "12.9": (970, 1100), "a2-70": (450, 450), "a4-80": (600, 600)}
COARSE_PITCH = {1.6: 0.35, 2: 0.4, 2.5: 0.45, 3: 0.5, 4: 0.7, 5: 0.8, 6: 1.0, 8: 1.25, 10: 1.5, 12: 1.75,
                14: 2.0, 16: 2.0, 20: 2.5, 24: 3.0}
TAP_DRILL = {2: 1.6, 2.5: 2.05, 3: 2.5, 4: 3.3, 5: 4.2, 6: 5.0, 8: 6.8, 10: 8.5, 12: 10.2, 16: 14.0}


@calc("mech", "Only what no other calculation covers (battery packs, beams, wires, LEDs, joints and more have their own): Ohm's law, power, a formula with the numbers filled in.",
      expression="numbers with + - * / ** ( ) sqrt pi sin cos tan (radians), no units, like 2*0.75 + 5*1/(0.9*12)")
def arithmetic(expression: str):
    return {"result": r(evaluate(expression), 6), "expression": expression}


_FACTORS = {
    "length": {"mm": 1e-3, "cm": 1e-2, "m": 1.0, "um": 1e-6, "in": 0.0254, "ft": 0.3048, "mil": 2.54e-5},
    "force": {"n": 1.0, "kn": 1e3, "kgf": 9.80665, "gf": 9.80665e-3, "lbf": 4.4482216},
    "torque": {"nm": 1.0, "nmm": 1e-3, "ncm": 1e-2, "mnm": 1e-3, "kgcm": 0.0980665, "kgfcm": 0.0980665, "kgm": 9.80665, "gcm": 9.80665e-5,
               "ozin": 7.0615518e-3, "lbin": 0.11298483, "lbft": 1.3558179},
    "pressure": {"pa": 1.0, "kpa": 1e3, "mpa": 1e6, "gpa": 1e9, "bar": 1e5, "psi": 6894.7573, "n/mm2": 1e6},
    "mass": {"g": 1e-3, "kg": 1.0, "lb": 0.45359237, "oz": 0.028349523},
    "power": {"w": 1.0, "kw": 1e3, "mw": 1e-3, "hp": 745.69987},
    "energy": {"j": 1.0, "kj": 1e3, "wh": 3600.0, "kwh": 3.6e6},
    "speed": {"rpm": math.pi / 30, "rad/s": 1.0, "deg/s": math.pi / 180, "rev/s": 2 * math.pi},
}


@calc("mech", "Convert a value to another unit: length, force, torque, pressure, mass, power, energy, turning speed.",
      value="the number", from_unit="like kg cm, oz in, N mm, psi, rpm", to_unit="like N m, MPa, rad/s")
def convert_units(value: float, from_unit: str, to_unit: str):
    def key(u):
        return re.sub(r"[\s·.*_-]|(?<=[a-z])/(?=(?:cm|in|ft)$)", "", u.strip().lower().replace("²", "2").replace("µ", "u"))
    a, b = key(from_unit), key(to_unit)
    for kind, units in _FACTORS.items():
        if a in units and b in units:
            return {"result": r(value * units[a] / units[b], 6), "unit": to_unit, "kind": kind}
    raise ValueError(f"cannot convert {from_unit} to {to_unit}; known: " + "; ".join(f"{k}: {', '.join(u)}" for k, u in _FACTORS.items()))


@calc("mech", "Bolted joint: stress area, preload, tightening torque, slip/separation and thread-strip checks (VDI 2230-lite).",
      d_mm="nominal diameter", property_class="4.6|5.6|8.8|10.9|12.9|A2-70|A4-80",
      pitch_mm="thread pitch (coarse if omitted)", preload_fraction="preload as fraction of proof load",
      nut_factor_K="torque coefficient K (0.2 dry steel, 0.15 lubricated)",
      shear_load_N="external shear load on the joint", axial_load_N="external axial load per bolt",
      n_bolts="bolts sharing the shear load", friction_mu="interface friction coefficient",
      engagement_mm="thread engagement length (tapped hole / insert)",
      internal_shear_MPa="shear strength of tapped material (Al6061 ~190, PETG/PLA ~20-25, brass insert body ~200)")
def bolt_joint(d_mm: float, property_class: str = "8.8", pitch_mm: float | None = None, preload_fraction: float = 0.75,
               nut_factor_K: float = 0.2, shear_load_N: float = 0.0, axial_load_N: float = 0.0, n_bolts: int = 1,
               friction_mu: float = 0.15, engagement_mm: float | None = None, internal_shear_MPa: float | None = None):
    P = pitch_mm or COARSE_PITCH.get(float(d_mm)) or COARSE_PITCH.get(int(d_mm))
    if not P:
        raise ValueError("give pitch_mm for non-standard diameter")
    proof, yld = BOLT_CLASSES[property_class.lower()]
    As = math.pi / 4 * (d_mm - 0.9382 * P) ** 2
    Fp = proof * As
    F = preload_fraction * Fp
    T = nut_factor_K * F * d_mm / 1000
    res = {"pitch_mm": P, "tap_drill_mm": TAP_DRILL.get(d_mm), "stress_area_mm2": r(As), "proof_load_N": r(Fp),
           "preload_N": r(F), "tightening_torque_N_m": r(T),
           "formula": "As=pi/4(d-0.9382P)^2; Fi=k*Sp*As; T=K*Fi*d; A_strip~0.6*pi*d*Le",
           "assumptions": [f"K={nut_factor_K}", "preload scatter of torque tightening is about +/-25 %"]}
    if shear_load_N:
        clamp_needed = shear_load_N / (friction_mu * n_bolts)
        res["slip_safety"] = r(F / clamp_needed) if clamp_needed else None
        res["slip_ok"] = F >= 1.25 * clamp_needed
    if axial_load_N:
        res["separation_safety"] = r(F / axial_load_N)
        res["separation_ok"] = F > 1.5 * axial_load_N
    if engagement_mm and internal_shear_MPa:
        A_strip = 0.6 * math.pi * d_mm * engagement_mm  # approx. internal-thread shear area
        F_strip = A_strip * internal_shear_MPa
        res["thread_strip_force_N"] = r(F_strip)
        res["max_preload_for_strip_SF2_N"] = r(F_strip / 2)
        res["strip_ok"] = F_strip >= 2 * F
        if not res["strip_ok"]:
            res["advice"] = (f"Preload would strip the threads; limit torque to "
                             f"{r(nut_factor_K * F_strip / 2 * d_mm / 1000)} N.m or increase engagement / use an insert.")
    return res


@calc("mech", "Beam under one load: deflection, bending stress and safety factor (rectangle, round or tube section).",
      length_mm="span or cantilever length", load_N="load", support="cantilever (load at the tip)|simple (load in the middle)",
      height_mm="section height in the direction of the load, or diameter when width_mm is omitted", width_mm="section width (omit for round)",
      wall_mm="wall thickness of a tube (omit for solid)", E_MPa="Young's modulus (aluminium 68900, steel 205000, PETG 1800)",
      yield_MPa="yield strength, for the safety factor")
def beam_bending(length_mm: float, load_N: float, height_mm: float, E_MPa: float, width_mm: float | None = None,
                 wall_mm: float | None = None, support: str = "cantilever", yield_MPa: float | None = None):
    if min(length_mm, height_mm, E_MPa, width_mm or 1) <= 0:
        raise ValueError("sizes and E_MPa must be positive")
    if wall_mm and 2 * wall_mm >= min(height_mm, width_mm or height_mm):
        raise ValueError("wall_mm is too thick for a hollow section")

    def second(h, b):
        return b * h ** 3 / 12 if width_mm else math.pi * h ** 4 / 64
    inertia = second(height_mm, width_mm)
    if wall_mm:
        inertia -= second(height_mm - 2 * wall_mm, (width_mm or 0) - 2 * wall_mm)
    simple = support.lower().startswith("simpl")
    moment = load_N * length_mm / (4 if simple else 1)
    stress = moment * height_mm / 2 / inertia
    out = {"I_mm4": r(inertia), "deflection_mm": r(load_N * length_mm ** 3 / ((48 if simple else 3) * E_MPa * inertia)),
           "moment_N_mm": r(moment), "max_stress_MPa": r(stress),
           "formula": "d=F L^3/(48 E I), s=(F L/4) c/I" if simple else "d=F L^3/(3 E I), s=F L c/I",
           "assumptions": ["elastic, slender beam; the beam's own weight is ignored"]}
    if yield_MPa and stress:
        out["safety_factor"] = r(yield_MPa / stress)
    return out


@calc("mech", "Torque that holds weights on a horizontal arm at one joint (servo, motor): every weight times its distance from the joint.",
      masses_kg="list of all weights: payload, link, further motors", distances_mm="list: distance of each weight's centre from the joint, "
      "same order (a uniform link: half its length)", safety_factor="margin wanted on the torque",
      stall_torque_N_m="the actuator's stall torque, to compare (1 kg.cm = 0.0981 N.m)")
def joint_torque(masses_kg: list, distances_mm: list, safety_factor: float = 2.0, stall_torque_N_m: float | None = None):
    if not isinstance(masses_kg, list) or not isinstance(distances_mm, list) or len(masses_kg) != len(distances_mm) or not masses_kg:
        raise ValueError("masses_kg and distances_mm must be lists of the same length")
    hold = sum(9.81 * float(m) * float(d) / 1000 for m, d in zip(masses_kg, distances_mm))
    out = {"holding_torque_N_m": r(hold), "required_torque_N_m": r(hold * safety_factor), "formula": "T = sum(m g d); required = T * safety factor"}
    if stall_torque_N_m:
        out.update(actual_factor=r(stall_torque_N_m / hold), actuator_strong_enough=stall_torque_N_m >= hold * safety_factor)
    return out


@calc("mech", "Rolling bearing life L10 (ISO 281 basic) and static safety.",
      C_kN="dynamic load rating", C0_kN="static load rating", Fr_N="radial load", Fa_N="axial load",
      rpm="speed", bearing_type="ball|roller", reliability_pct="90|95|96|97|98|99")
def bearing_life(C_kN: float, Fr_N: float, rpm: float, Fa_N: float = 0.0, C0_kN: float | None = None,
                 bearing_type: str = "ball", reliability_pct: int = 90):
    X, Y = 1.0, 0.0
    if Fa_N and Fr_N and C0_kN:
        ratio = Fa_N / (C0_kN * 1000)
        e = 0.22 if ratio < 0.03 else 0.26 if ratio < 0.06 else 0.30 if ratio < 0.12 else 0.34 if ratio < 0.25 else 0.38
        if Fa_N / Fr_N > e:
            X, Y = 0.56, 0.44 / e  # deep-groove approximation consistent with Y ~ 0.44/e
    P = X * Fr_N + Y * Fa_N if Fr_N else Fa_N
    p = 3.0 if bearing_type == "ball" else 10 / 3
    a1 = {90: 1.0, 95: 0.64, 96: 0.55, 97: 0.47, 98: 0.37, 99: 0.25}.get(int(reliability_pct), 1.0)
    L10 = a1 * (C_kN * 1000 / P) ** p
    hours = L10 * 1e6 / (60 * rpm) if rpm else float("inf")
    res = {"equivalent_load_N": r(P), "X": X, "Y": r(Y), "life_Mrev": r(L10), "life_hours": r(hours),
           "formula": "L10=a1*(C/P)^p Mrev, p=3 ball / 10/3 roller; Lh=L10*1e6/(60n)",
           "assumptions": ["clean lubrication, no misalignment; a_ISO = 1"]}
    if C0_kN:
        res["static_safety_s0"] = r(C0_kN * 1000 / max(Fr_N, Fa_N, 1e-9))
    return res


@calc("mech", "Solid shaft diameter for combined bending + torsion (von Mises), and torsional twist.",
      torque_N_m="transmitted torque", moment_N_m="max bending moment", yield_MPa="material yield",
      safety_factor="design safety factor", length_mm="length for twist", G_MPa="shear modulus (steel 79300, Al 26000)",
      d_mm="check this diameter instead of sizing")
def shaft_size(torque_N_m: float, moment_N_m: float = 0.0, yield_MPa: float = 370, safety_factor: float = 2.0,
               length_mm: float = 0.0, G_MPa: float = 79300, d_mm: float | None = None):
    M, T = moment_N_m * 1000, torque_N_m * 1000  # N.mm
    d_req = ((16 * safety_factor / (math.pi * yield_MPa)) * math.sqrt(4 * M ** 2 + 3 * T ** 2)) ** (1 / 3)
    d = d_mm or d_req
    s_vm = 16 / (math.pi * d ** 3) * math.sqrt(4 * M ** 2 + 3 * T ** 2)
    res = {"d_required_mm": r(d_req), "d_used_mm": r(d), "von_mises_MPa": r(s_vm), "safety_factor": r(yield_MPa / s_vm),
           "formula": "sigma_vM=16/(pi d^3)*sqrt(4M^2+3T^2)", "assumptions": ["static load; add fatigue check for rotating bending"]}
    if length_mm:
        J = math.pi * d ** 4 / 32
        res["twist_deg"] = r(math.degrees(T * length_mm / (G_MPa * J)))
    return res


@calc("mech", "Spur gear tooth bending (Lewis + Barth velocity factor) and pitch geometry.",
      module_mm="module", teeth="tooth count of the gear checked", face_width_mm="face width",
      torque_N_m="torque on this gear", rpm="speed of this gear", allowable_MPa="allowable bending stress "
      "(steel ~200, POM ~30, printed PETG/PA ~10-15 conservative)", pressure_angle_deg="20")
def spur_gear(module_mm: float, teeth: int, face_width_mm: float, torque_N_m: float, rpm: float = 0.0,
              allowable_MPa: float = 15.0, pressure_angle_deg: float = 20.0):
    d = module_mm * teeth
    Ft = 2 * torque_N_m * 1000 / d
    Y = 0.154 - 0.912 / teeth  # Lewis form factor approx., 20 deg full depth
    v = math.pi * d / 1000 * rpm / 60
    Kv = (6.1 + v) / 6.1
    sigma = Kv * Ft / (face_width_mm * module_mm * Y)
    return {"pitch_diameter_mm": r(d), "outside_diameter_mm": r(d + 2 * module_mm), "tangential_force_N": r(Ft),
            "lewis_Y": r(Y), "pitch_line_velocity_m_s": r(v), "Kv": r(Kv), "bending_stress_MPa": r(sigma),
            "safety_factor": r(allowable_MPa / sigma),
            "formula": "Ft=2T/d; sigma=Kv*Ft/(b*m*Y), Y=0.154-0.912/z, Kv=(6.1+v)/6.1",
            "assumptions": ["Lewis (no stress concentration/contact check)", "face width ideally 8-12 x module"]}


@calc("mech", "Timing belt drive (GT2/GT3/HTD): pitch diameters, belt length/teeth, effective tension, teeth in mesh.",
      pitch_mm="belt pitch (GT2=2, GT3=3, HTD5M=5)", z1="driver pulley teeth", z2="driven pulley teeth",
      center_mm="centre distance", torque_N_m="torque on driver pulley",
      allowable_tension_N="belt working tension rating from vendor table (ASSUMED if not given)")
def timing_belt(pitch_mm: float, z1: int, z2: int, center_mm: float, torque_N_m: float = 0.0,
                allowable_tension_N: float | None = None):
    D1, D2 = z1 * pitch_mm / math.pi, z2 * pitch_mm / math.pi
    L = 2 * center_mm + math.pi * (D1 + D2) / 2 + (D2 - D1) ** 2 / (4 * center_mm)
    teeth = L / pitch_mm
    wrap = math.pi - 2 * math.asin((D2 - D1) / (2 * center_mm))
    mesh = z1 * wrap / (2 * math.pi)
    res = {"ratio": r(z2 / z1), "D1_mm": r(D1), "D2_mm": r(D2), "belt_length_mm": r(L), "belt_teeth_exact": r(teeth),
           "nearest_closed_belt_teeth": int(round(teeth / 2) * 2), "wrap_small_deg": r(math.degrees(wrap)),
           "teeth_in_mesh_small": r(mesh), "mesh_ok": mesh >= 6,
           "formula": "L=2C+pi(D1+D2)/2+(D2-D1)^2/(4C)", "assumptions": ["open belt, no idlers"]}
    if torque_N_m:
        Fe = 2 * torque_N_m * 1000 / D1
        res["effective_tension_N"] = r(Fe)
        if allowable_tension_N:
            res["tension_safety"] = r(allowable_tension_N / Fe)
    return res


@calc("mech", "Helical compression spring rate, stress (Wahl) and solid height.",
      wire_d_mm="wire diameter", mean_D_mm="mean coil diameter", active_coils="active coils",
      G_MPa="shear modulus (music wire 79300, SS302 69000)", load_N="working load",
      total_coils="total coils (squared & ground ends: active + 2)")
def compression_spring(wire_d_mm: float, mean_D_mm: float, active_coils: float, G_MPa: float = 79300,
                       load_N: float = 0.0, total_coils: float | None = None):
    d, D, n = wire_d_mm, mean_D_mm, active_coils
    C = D / d
    k = G_MPa * d ** 4 / (8 * D ** 3 * n)
    Kw = (4 * C - 1) / (4 * C - 4) + 0.615 / C
    res = {"spring_index_C": r(C), "rate_N_per_mm": r(k), "wahl_factor": r(Kw),
           "solid_height_mm": r((total_coils or n + 2) * d),
           "formula": "k=G d^4/(8 D^3 n); tau=Kw*8FD/(pi d^3)", "assumptions": ["C between 4 and 12 is practical"]}
    if load_N:
        res["deflection_mm"] = r(load_N / k)
        res["shear_stress_MPa"] = r(Kw * 8 * load_N * D / (math.pi * d ** 3))
    return res


@calc("mech", "Fatigue safety factor (modified Goodman) with Marin-estimated endurance limit for steels/aluminium.",
      sigma_a_MPa="alternating stress amplitude", sigma_m_MPa="mean stress", Su_MPa="ultimate strength",
      Se_MPa="endurance limit if known", surface="ground|machined|hot-rolled|as-forged",
      d_mm="diameter for size factor", reliability_pct="50|90|95|99")
def fatigue_goodman(sigma_a_MPa: float, sigma_m_MPa: float, Su_MPa: float, Se_MPa: float | None = None,
                    surface: str = "machined", d_mm: float = 10.0, reliability_pct: int = 90):
    if Se_MPa is None:
        Se_p = 0.5 * Su_MPa if Su_MPa <= 1400 else 700
        a, b = {"ground": (1.58, -0.085), "machined": (4.51, -0.265), "hot-rolled": (57.7, -0.718),
                "as-forged": (272, -0.995)}[surface]
        ka = a * Su_MPa ** b
        kb = 1.24 * d_mm ** -0.107 if 2.79 <= d_mm <= 51 else (1.0 if d_mm < 2.79 else 1.51 * d_mm ** -0.157)
        ke = {50: 1.0, 90: 0.897, 95: 0.868, 99: 0.814}.get(int(reliability_pct), 0.897)
        Se = ka * kb * ke * Se_p
        marin = {"Se_prime": r(Se_p), "ka": r(ka), "kb": r(kb), "ke": ke}
    else:
        Se, marin = Se_MPa, {}
    n = 1 / (sigma_a_MPa / Se + sigma_m_MPa / Su_MPa)
    return {"endurance_limit_MPa": r(Se), "marin": marin, "safety_factor": r(n), "infinite_life": n >= 1.0,
            "formula": "1/n = sa/Se + sm/Su", "assumptions": ["metals only; printed polymers have no endurance limit - test them"]}


@calc("mech", "Euler/Johnson column buckling load for a slender member.",
      E_MPa="Young's modulus", I_mm4="second moment of area", area_mm2="cross-section area",
      length_mm="length", end_condition="pinned-pinned|fixed-free|fixed-pinned|fixed-fixed",
      yield_MPa="yield (for Johnson short-column check)", load_N="applied axial load")
def column_buckling(E_MPa: float, I_mm4: float, length_mm: float, end_condition: str = "pinned-pinned",
                    area_mm2: float | None = None, yield_MPa: float | None = None, load_N: float = 0.0):
    K = {"pinned-pinned": 1.0, "fixed-free": 2.0, "fixed-pinned": 0.699, "fixed-fixed": 0.5}[end_condition]
    Le = K * length_mm
    Pcr = math.pi ** 2 * E_MPa * I_mm4 / Le ** 2
    res = {"effective_length_mm": r(Le), "euler_critical_N": r(Pcr), "formula": "Pcr=pi^2 E I/(K L)^2"}
    if area_mm2 and yield_MPa:
        rg = math.sqrt(I_mm4 / area_mm2)
        sl = Le / rg
        sl_t = math.sqrt(2 * math.pi ** 2 * E_MPa / yield_MPa)
        res["slenderness"] = r(sl)
        if sl < sl_t:
            Pcr = area_mm2 * (yield_MPa - (yield_MPa * sl / (2 * math.pi)) ** 2 / E_MPa)
            res["johnson_critical_N"] = r(Pcr)
    if load_N:
        res["safety_factor"] = r(Pcr / load_N)
    return res


@calc("mech", "First natural frequency of a cantilever with tip mass (Rayleigh), to keep structure above control/step frequencies.",
      E_MPa="Young's modulus", I_mm4="second moment of area", length_mm="length",
      beam_mass_kg="distributed beam mass", tip_mass_kg="mass at the tip")
def natural_frequency(E_MPa: float, I_mm4: float, length_mm: float, beam_mass_kg: float, tip_mass_kg: float = 0.0):
    if beam_mass_kg + tip_mass_kg <= 0:
        raise ValueError("this gives a frequency and needs a mass; for the deflection or stress under a load use beam_bending")
    k = 3 * E_MPa * I_mm4 / length_mm ** 3 * 1000  # N/m
    m = tip_mass_kg + 0.2357 * beam_mass_kg
    f = math.sqrt(k / m) / (2 * math.pi)
    return {"stiffness_N_per_mm": r(k / 1000), "effective_mass_kg": r(m), "f1_Hz": r(f),
            "formula": "f=1/(2pi)*sqrt(3EI/L^3 / (M+0.2357 m))",
            "assumptions": ["keep f1 > ~3x the highest motion bandwidth; printed parts damp well but creep"]}


@calc("mech", "Tolerance stack-up: worst case and RSS (statistical) for a 1-D chain.",
      dims="list of [nominal_mm, plus_tol_mm, minus_tol_mm, direction(+1 adds / -1 subtracts), name]",
      spec_min_mm="minimum allowed result (e.g. gap > 0)", spec_max_mm="maximum allowed result")
def tolerance_stack(dims: list, spec_min_mm: float | None = None, spec_max_mm: float | None = None):
    nom = wc_hi = wc_lo = mean = 0.0
    var = 0.0
    rows = []
    for item in dims:
        n, tp, tm, s = float(item[0]), float(item[1]), abs(float(item[2])), int(item[3])
        name = item[4] if len(item) > 4 else f"d{len(rows) + 1}"
        nom += s * n
        hi, lo = (tp, tm) if s > 0 else (tm, tp)
        wc_hi += hi
        wc_lo += lo
        mean += s * n + s * (tp - tm) / 2
        var += ((tp + tm) / 2) ** 2
        rows.append({"name": name, "nominal": n, "tol": f"+{tp}/-{tm}", "dir": s, "contrib_pct": None, "_t": (tp + tm) / 2})
    rss = math.sqrt(var)
    tot = sum(x["_t"] for x in rows) or 1
    for x in rows:
        x["contrib_pct"] = r(100 * x.pop("_t") / tot, 3)
    res = {"nominal_mm": r(nom), "worst_case_min_mm": r(nom - wc_lo), "worst_case_max_mm": r(nom + wc_hi),
           "mean_mm": r(mean), "rss_min_mm": r(mean - rss), "rss_max_mm": r(mean + rss), "contributors": rows,
           "formula": "WC = nominal -/+ sum of tolerances; RSS = mean +/- sqrt(sum(half-band^2))",
           "assumptions": ["RSS assumes independent, centred, normally distributed dimensions (~3 sigma)"]}
    if spec_min_mm is not None:
        res["worst_case_ok_min"] = nom - wc_lo >= spec_min_mm
        res["rss_ok_min"] = mean - rss >= spec_min_mm
    if spec_max_mm is not None:
        res["worst_case_ok_max"] = nom + wc_hi <= spec_max_mm
        res["rss_ok_max"] = mean + rss <= spec_max_mm
    return res


@calc("mech", "Moment of inertia / mass properties of simple solids for dynamics hand checks.",
      shape="cylinder|tube|box|rod_end|point", mass_kg="mass", radius_mm="radius (outer)",
      inner_radius_mm="inner radius (tube)", length_mm="length along axis / rod length",
      width_mm="box width", height_mm="box height", axis="axial|transverse_center|transverse_end")
def inertia(shape: str, mass_kg: float, radius_mm: float = 0.0, inner_radius_mm: float = 0.0, length_mm: float = 0.0,
            width_mm: float = 0.0, height_mm: float = 0.0, axis: str = "axial"):
    m, R, Ri, L = mass_kg, radius_mm / 1000, inner_radius_mm / 1000, length_mm / 1000
    if shape == "cylinder":
        I = m * R ** 2 / 2 if axis == "axial" else m * (3 * R ** 2 + L ** 2) / 12 + (m * L ** 2 / 4 if axis == "transverse_end" else 0)
    elif shape == "tube":
        I = m * (R ** 2 + Ri ** 2) / 2
    elif shape == "box":
        a, b = width_mm / 1000, height_mm / 1000
        I = m * (a ** 2 + b ** 2) / 12
    elif shape == "rod_end":
        I = m * L ** 2 / 3
    elif shape == "point":
        I = m * L ** 2
    else:
        raise ValueError("unknown shape")
    return {"inertia_kg_m2": r(I), "formula": f"{shape} about {axis}"}
