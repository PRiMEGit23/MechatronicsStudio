"""Thermal calculations."""
from __future__ import annotations

from . import calc, r


@calc("thermal", "Required heatsink thermal resistance for a device.",
      power_W="dissipated power", tj_max_C="max junction temperature (derated)", ambient_C="ambient inside enclosure",
      rth_jc_C_W="junction-case", rth_cs_C_W="case-sink interface (pad ~0.5-1, paste ~0.2)")
def heatsink(power_W: float, tj_max_C: float = 110, ambient_C: float = 40, rth_jc_C_W: float = 1.0, rth_cs_C_W: float = 0.5):
    rsa = (tj_max_C - ambient_C) / power_W - rth_jc_C_W - rth_cs_C_W
    return {"rth_sa_required_C_W": r(rsa), "feasible": rsa > 0,
            "formula": "Rsa=(Tj-Ta)/P-Rjc-Rcs", "assumptions": ["steady state, natural convection rating of the sink"]}


@calc("thermal", "Sealed enclosure internal temperature rise (natural convection), and fan airflow if needed.",
      power_W="heat dissipated inside", surface_area_cm2="exposed outer surface area", h_W_m2K="5 still air, 10-25 forced",
      max_rise_C="allowed internal rise")
def enclosure_temperature(power_W: float, surface_area_cm2: float, h_W_m2K: float = 5.0, max_rise_C: float = 15.0):
    dT = power_W / (h_W_m2K * surface_area_cm2 / 1e4)
    flow_m3_h = power_W / (1.2 * 1005 * max_rise_C) * 3600
    return {"temperature_rise_C": r(dT), "ok": dT <= max_rise_C,
            "fan_airflow_needed_m3_h": r(flow_m3_h), "fan_airflow_CFM": r(flow_m3_h * 0.5886),
            "formula": "dT=P/(hA); Q=P/(rho cp dT)",
            "assumptions": ["uniform wall temperature; printed PLA enclosures soften around 55 C"]}


@calc("thermal", "Motor winding copper loss and steady temperature (stepper holding or DC/BLDC load).",
      phase_current_A="RMS phase current", phase_resistance_ohm="phase resistance", phases="2 stepper / 3 BLDC",
      rth_C_W="motor case-to-ambient thermal resistance (NEMA17 ~ 4-6 C/W free air; worse in printed housings)",
      ambient_C="ambient")
def motor_heating(phase_current_A: float, phase_resistance_ohm: float, phases: int = 2, rth_C_W: float = 5.0,
                  ambient_C: float = 30.0):
    P = phases * phase_current_A ** 2 * phase_resistance_ohm
    T = ambient_C + P * rth_C_W
    return {"copper_loss_W": r(P), "case_temperature_C": r(T),
            "printed_mount_ok": T < 55, "formula": "P=n I^2 R; T=Ta+P*Rth",
            "assumptions": ["stepper drivers at standstill still drive full current unless current reduction is set"]}
