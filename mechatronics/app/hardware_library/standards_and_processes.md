# Standards, processes and quick references

> Reference for the agents. Tables marked *(computed)* come from `eng_calc` and are reproducible;
> others are standard values. Check the current edition of any standard before claiming compliance.

## 1. Metric fasteners *(computed: eng_calc bolt_joint, 75 % proof load, K = 0.2 dry)*

| Size | Pitch | Tap drill | As mm² | Preload 8.8 N | Torque 8.8 N·m | Torque A2-70 N·m |
|---|---|---|---|---|---|---|
| M2 | 0.4 | 1.6 | 2.073 | 933 | 0.37 | 0.28 |
| M2.5 | 0.45 | 2.05 | 3.391 | 1526 | 0.76 | 0.57 |
| M3 | 0.5 | 2.5 | 5.031 | 2264 | 1.36 | 1.02 |
| M4 | 0.7 | 3.3 | 8.779 | 3950 | 3.16 | 2.37 |
| M5 | 0.8 | 4.2 | 14.18 | 6382 | 6.38 | 4.79 |
| M6 | 1.0 | 5.0 | 20.12 | 9055 | 10.87 | 8.15 |
| M8 | 1.25 | 6.8 | 36.61 | 16470 | 26.36 | 19.77 |
| M10 | 1.5 | 8.5 | 57.99 | 26100 | 52.19 | 39.14 |

Into **plastic or heat-set inserts** the joint is limited by the insert/plastic, not the screw:
M3 into a brass insert in PETG, typically ≤ 0.5–0.8 N·m. Check with eng_calc bolt_joint
(engagement_mm, internal_shear_MPa ~20–25 for PETG/PLA). Clearance holes (ISO 273 medium):
M2 2.4 · M2.5 2.9 · M3 3.4 · M4 4.5 · M5 5.5 · M6 6.6 · M8 9.0 mm.

## 2. Tolerancing
- **ISO 2768-1 general tolerances (±mm)** — m class: 0.5–3: 0.1 · 3–6: 0.1 · 6–30: 0.2 · 30–120: 0.3 · 120–400: 0.5 · 400–1000: 0.8. f class is about half, c about 2.5×. (eng_calc iso2768)
- **ISO 286 fits** (eng_calc iso_fit, ≤ 120 mm): H7/g6 sliding; H7/h6 locating clearance; H7/k6 bearing inner ring on rotating shaft; H7/p6 light press; H7/s6 medium press.
- **Bearings:** rotating shaft + stationary housing → shaft k5/k6 (light load j6), housing H7 (J7 if no axial float wanted). Printed housings: use clr_press and a fit coupon instead.
- **GD&T (ISO 1101 / ASME Y14.5):** datum features on functional surfaces; position for hole patterns; flatness for mounting faces; perpendicularity for shaft bores.

## 3. Process capabilities (typical, hobby/prototype services)
| Process | Typical tolerance | Min feature | Notes |
|---|---|---|---|
| FDM 0.4 mm (Bambu/Prusa class) | ±0.1–0.2 mm XY, ±0.1 Z | walls 0.8–1.2 mm | holes undersize ~0.1–0.3 mm; anisotropic |
| SLA resin | ±0.05–0.1 mm | 0.3–0.5 mm | brittle standard resins; tough resins for clips |
| SLS PA12 (JLC/PCBWay) | ±0.2 mm or 0.2 % | 0.7 mm walls | no supports, good for complex parts |
| CNC aluminium | ±0.05 mm (±0.01 on request) | internal radii ≥ tool radius | ISO 2768-m by default |
| Laser cut sheet (MS/SS/Al) | ±0.1–0.2 mm | hole Ø ≥ thickness | kerf ~0.1–0.3 mm |
| Sheet-metal bending | ±0.2–0.5 mm, ±1° | flange ≥ 4× t | inside radius ≈ t; K-factor 0.33–0.45 |
| PCB (JLC standard) | ±0.2 mm outline | 0.127/0.127 mm track/space | see pcb_dfm_standards.md |

## 4. Safety and compliance map
| Topic | Standard | Use |
|---|---|---|
| Risk assessment | ISO 12100 | hazard list, risk reduction hierarchy |
| Safety-related controls | ISO 13849-1/-2 (PL a–e), IEC 62061 (SIL) | E-stop, safe torque off, interlocks |
| Machine electrical equipment | IEC 60204-1 | stop categories 0/1/2, wiring colours, protective bonding |
| Industrial robots / cobots | ISO 10218-1/-2, ISO/TS 15066 | speed & separation, power & force limits |
| Electronics product safety | IEC 62368-1 | ES/PS classes, enclosures, batteries |
| EMC | IEC 61000-4-x (immunity), CISPR 32 (emissions) | ESD, radiated/conducted |
| Batteries | IEC 62133-2, UN 38.3 | Li-ion packs, shipping |
| India market | BIS CRS (IS 13252 etc. for listed IT/electronics), WPC for radios | registration before sale |
| EU / US | CE (LVD, EMC, MD, RED), FCC Part 15 | if sold abroad |
| Safety signs | ISO 3864, ISO 7010 | DANGER/WARNING/CAUTION labels |

## 5. Wiring colours (IEC 60204-1 guidance)
Protective earth green-yellow · neutral light blue · AC power black · DC power red(+)/black or blue(−) ·
control circuits red (AC) / blue (DC) · interlock circuits from external supply orange.
