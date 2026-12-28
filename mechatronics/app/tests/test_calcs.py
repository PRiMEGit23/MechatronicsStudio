"""Engineering calculation library checked against textbook / standard-table values.
Run: python tests/test_calcs.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from workbench.calcs import catalog, run  # noqa: E402

fails = 0


def check(label, value, expected, tol_pct=2.0):
    global fails
    ok = abs(value - expected) <= abs(expected) * tol_pct / 100 + 1e-9
    fails += not ok
    print(f"[{'OK ' if ok else 'BAD'}] {label}: {value} (expected {expected})")


st = run("stepper_steps", {"microsteps": 16, "reduction": 5, "travel_mm_per_rev": 40})
check("200 steps, 1/16, 5:1: output deg per microstep", st["output_deg_per_microstep"], 0.0225, 0.01)
check("the same with 40 mm per rev: steps per mm", st["steps_per_mm"], 400, 0.01)
bb = run("beam_bending", {"length_mm": 120, "load_N": 10, "height_mm": 5, "width_mm": 20, "E_MPa": 68900})
check("cantilever 120x20x5 Al, 10 N: deflection mm (FL^3/3EI)", bb["deflection_mm"], 0.4013, 0.2)
check("cantilever 120x20x5 Al, 10 N: stress MPa (6FL/bh^2)", bb["max_stress_MPa"], 14.4, 0.1)
b = run("bolt_joint", {"d_mm": 8, "property_class": "8.8"})
check("M8 8.8 stress area mm2 (ISO 898: 36.6)", b["stress_area_mm2"], 36.6)
check("M8 8.8 proof load N (ISO 898: 22000)", b["proof_load_N"], 22000)
check("M8 8.8 torque N.m @K0.2, 75% proof (tables ~25-27)", b["tightening_torque_N_m"], 26.4, 3)
check("M10 stress area (58.0)", run("bolt_joint", {"d_mm": 10})["stress_area_mm2"], 58.0)

be = run("bearing_life", {"C_kN": 3.45, "Fr_N": 100, "rpm": 3000})
check("608 bearing L10 Mrev (C/P)^3", be["life_Mrev"], 41063, 0.5)
check("608 bearing L10 hours", be["life_hours"], 228128, 0.5)

check("shaft d for 10 N.m, Sy370, SF2 (7.81 mm)", run("shaft_size", {"torque_N_m": 10})["d_required_mm"], 7.81, 1)

f = run("iso_fit", {"size_mm": 20, "hole": "H7", "shaft": "g6"})
check("20 H7/g6 min clearance um (7)", f["min_clearance_um"], 7, 0)
check("20 H7/g6 max clearance um (41)", f["max_clearance_um"], 41, 0)
f = run("iso_fit", {"size_mm": 25, "hole": "H7", "shaft": "p6"})
check("25 H7/p6 max interference um (-35)", f["min_clearance_um"], -35, 0)
check("25 H7/p6 min interference um (-1)", f["max_clearance_um"], -1, 0)
assert f["fit"] == "interference"
check("50 H7/s6 shaft lower dev um (+43)", run("iso_fit", {"size_mm": 50, "shaft": "s6"})["shaft_dev_um"][0], 43, 0)
check("ISO 2768-m at 50 mm (+/-0.3)", run("iso2768", {"size_mm": 50})["tolerance_pm_mm"], 0.3, 0)

check("spring rate d1 D8 n10 (1.936 N/mm)", run("compression_spring", {"wire_d_mm": 1, "mean_D_mm": 8, "active_coils": 10})["rate_N_per_mm"], 1.936, 0.5)
check("Goodman Se for Su600 machined d10 R90 (~216 MPa)", run("fatigue_goodman", {"sigma_a_MPa": 50, "sigma_m_MPa": 0, "Su_MPa": 600})["endurance_limit_MPa"], 215.9, 1)

t = run("tolerance_stack", {"dims": [[50, 0.1, 0.1, 1], [20, 0.05, 0.05, -1], [29.8, 0.1, 0.1, -1]], "spec_min_mm": 0})
check("stack WC min (-0.05)", t["worst_case_min_mm"], -0.05, 0.5)
check("stack RSS min (0.05)", t["rss_min_mm"], 0.05, 0.5)
assert t["worst_case_ok_min"] is False and t["rss_ok_min"] is True

i2c = run("i2c_pullup", {"vcc_V": 3.3, "bus_capacitance_pF": 100, "mode": "fast"})
check("I2C fast Rmin (967 ohm)", i2c["r_min_ohm"], 966.7, 0.5)
check("I2C fast Rmax 100 pF (3541 ohm)", i2c["r_max_ohm"], 3541, 0.5)
check("buck 12->5V 2A 500k L (9.72 uH)", run("buck_design", {"vin_max_V": 12, "vout_V": 5, "iout_A": 2})["inductor_uH"], 9.72, 0.5)
check("RC 10k 100nF fc (159.2 Hz)", run("rc_filter", {"r_ohm": 10000, "c_uF": 0.1})["fc_Hz"], 159.2, 0.3)
check("NTC 10k B3950 at 10k = 25 C", run("ntc_temperature", {"r_ohm": 10000})["temperature_C"], 25.0, 0.1)
check("Euler pinned 1000 mm, E200GPa, I=1000 mm4 (1974 N)", run("column_buckling", {"E_MPa": 200000, "I_mm4": 1000, "length_mm": 1000})["euler_critical_N"], 1974, 0.5)
check("Heatsink 10 W 110/40 C (5.5 C/W)", run("heatsink", {"power_W": 10})["rth_sa_required_C_W"], 5.5, 0.1)
d = run("voltage_divider", {"vin_V": 12, "vout_target_V": 3.0})
check("divider 12->3 V |error| % within 2", min(abs(d["error_pct"]), 2.0), abs(d["error_pct"]), 0)
assert abs(d["error_pct"]) < 2

j = run("joint_torque", {"masses_kg": [0.3, 0.2], "distances_mm": [350, 175], "stall_torque_N_m": 1.08})
check("joint 0.3 kg at 350 + 0.2 kg at 175 mm, factor 2 (2.747 N.m)", j["required_torque_N_m"], 2.747, 0.1)
assert j["actuator_strong_enough"] is False and run("joint_torque", {"masses_kg": [1], "distances_mm": []})["ok"] is False
assert run("joint_torque", {"masses_kg": "0.3, 0.2", "distances_mm": "[350, 175]"})["required_torque_N_m"] == j["required_torque_N_m"]

w = run("wire_size", {"current_A": 5, "distance_m": 3, "supply_V": 24})
assert w["awg"]["size"] == 18 and abs(w["awg"]["drop_V"] - 0.638) < 0.002 and w["set_by"] == "current", w
assert run("wire_size", {"current_A": 5, "distance_m": 0.1, "supply_V": 24})["awg"]["size"] == 18

for v, a, b, want in ((20, "kg·cm", "N·m", 1.96133), (1, "oz-in", "N mm", 7.06155), (145.0377, "psi", "MPa", 1.0), (60, "rpm", "rad/s", 6.28319), (1, "lb/ft", "Nm", 1.35582)):
    assert abs(run("convert_units", {"value": v, "from_unit": a, "to_unit": b})["result"] - want) < 1e-4 * want, (a, b)
assert not run("convert_units", {"value": 1, "from_unit": "kg", "to_unit": "N"})["ok"]
assert "beam_bending" in run("natural_frequency", {"E_MPa": 1500, "I_mm4": 853, "length_mm": 100, "beam_mass_kg": 0})["error"]

cat = catalog()
print(f"\n{sum(len(v) for v in cat['calculations'].values())} calculations in {cat['domains']}")
print("FAILURES:", fails)
sys.exit(1 if fails else 0)
