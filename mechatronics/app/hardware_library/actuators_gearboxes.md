# Actuators & Gearboxes

> Values from typical manufacturer datasheets (StepperOnline, Robotis, Feetech, CubeMars, mjbots).
> Exact torque depends on variant and supply voltage — mark `VERIFY` until the exact SKU's
> datasheet is checked. Prices approximate (USD; India retail often 1.3–1.8×).

## 1. Choosing an actuator family

| Family | Strengths | Weaknesses | Use when |
|---|---|---|---|
| **Stepper + reduction** | Cheap, holds position, simple open-loop, huge ecosystem | Loses steps if overloaded (add encoder), torque falls with speed, heat at standstill | Desktop arms, gantries, dispensers |
| **Smart serial servo** (Dynamixel, Feetech STS) | Built-in encoder, position/current control, daisy-chain bus | Limited torque/size, proprietary protocol, gear wear | Small arms, grippers, wrists, humanoid hands |
| **Hobby PWM servo** | Very cheap, trivial to drive | No feedback, jittery, weak gears | Grippers, light pan/tilt only |
| **BLDC + FOC (QDD)** | High torque density, backdrivable, fast, current-sensing | Cost, tuning, needs encoder + FOC driver | Dynamic arms, legged robots, cobot-like compliance |
| **DC gearmotor + encoder** | Cheap, continuous rotation | Backlash, needs closed loop | Wheels, rovers, conveyor |

## 2. Steppers (NEMA)

| Part (example SKU) | Frame | Holding torque | Rated current | Mass | Notes |
|---|---|---|---|---|---|
| 17HS08-1004S | NEMA17 20 mm "pancake" | 0.16 Nm | 1.0 A | 0.15 kg | Extruders, light wrists |
| **17HS4401** | NEMA17 40 mm | ~0.40 Nm | 1.7 A | 0.28 kg | Generic; use ≤ 0.22 Nm usable |
| **17HS19-2004S1** | NEMA17 48 mm | 0.59 Nm | 2.0 A | 0.39 kg | Default arm joint motor; ~0.30 Nm usable |
| 17HS24-2104S | NEMA17 60 mm | 0.65 Nm | 2.1 A | 0.50 kg | |
| 23HS22-2804S | NEMA23 56 mm | 1.26 Nm | 2.8 A | 0.70 kg | Base/shoulder of bigger arms |
| 23HS45-4204S | NEMA23 112 mm | ~3.0 Nm | 4.2 A | 1.4 kg | Needs TMC5160-class driver |
| 14HS13-0804S | NEMA14 34 mm | 0.18 Nm | 0.8 A | 0.18 kg | Compact wrists |

Rules: usable dynamic torque ≈ 50–60 % of holding; drive at 24 V (or higher) for torque at speed; current set to ~70–85 % of rated to limit heat in printed housings (PLA softens ~60 °C).

**Closed-loop steppers** (e.g. MKS SERVO42D/57D, StepperOnline CL series) integrate a magnetic encoder and driver — good for preventing lost steps.

## 3. Gear reductions

| Type | Typical ratios | Backlash | Efficiency | Printable? | Notes |
|---|---|---|---|---|---|
| GT2 belt, single stage | 2–5:1 | ~0 (tension dependent) | 0.90–0.95 | Pulleys yes | 6 mm (≤ 1 Nm) / 9–10 mm belts (more); 20T→80/100T |
| GT2 belt, two stage | 9–25:1 | low | 0.85–0.90 | Yes | Classic printed arm (e.g. BCN3D Moveo style) |
| **Planetary NEMA17 PG** | 3.71, 5.18, 13.73, 19.19, 26.85, 50.9, 99.5 | 15–60 arcmin (budget) / < 10 arcmin (precision) | 0.73–0.90 | COTS | Check *gearbox* rated torque (often 3–5 Nm for NEMA17 PG), not just motor × ratio |
| **Cycloidal (printed)** | 10–40:1 | 5–20 arcmin printed | 0.75–0.85 | Yes | High shock tolerance; pins as steel dowels; check printed disc contact stress |
| Strain-wave (harmonic) | 30, 50, 80, 100 | < 1–2 arcmin (metal) | 0.65–0.80 | Printed flexspline possible but short life | Precision wrists; COTS units expensive |
| Worm | 10–60:1 | moderate | 0.40–0.70 | Partly | Self-locking (holds pose unpowered), inefficient |
| Capstan (cable) | 5–20:1 | ~0 | ~0.95 | Yes | Zero backlash, backdrivable, needs tensioning |

## 4. Smart servos

| Part | Stall torque | Voltage | Feedback | Bus | Price |
|---|---|---|---|---|---|
| Dynamixel XL330-M288-T | 0.52 Nm | 5 V | 12-bit position, current | TTL half-duplex | ~$24 |
| Dynamixel XL430-W250-T | 1.5 Nm @ 12 V | 6.5–12 V | position, velocity, load | TTL | ~$50 |
| Dynamixel XM430-W350-T | 4.1 Nm @ 12 V | 10–14.8 V | + current | TTL / RS-485 (-R) | ~$290 |
| **Feetech STS3215** | ~1.9 Nm (7.4 V) / ~2.9 Nm (12 V variant) | 6–12.6 V | 12-bit magnetic encoder | TTL serial bus | ~$15–20 (used by SO-100/SO-101 arms) |
| MG996R (hobby, metal gears) | ~1.0 Nm | 4.8–6 V | none | PWM | ~$5 |
| SG90 (hobby, micro) | ~0.18 Nm | 4.8–6 V | none | PWM | ~$2 |
| DS3218 (hobby) | ~2.0 Nm | 5–6.8 V | none | PWM | ~$12 |

## 5. BLDC actuators (quasi-direct-drive)

| Part | Rated / peak torque | Ratio | Driver | Notes |
|---|---|---|---|---|
| CubeMars AK60-6 | ~3 / 9 Nm | 6:1 | integrated, CAN | VERIFY version |
| CubeMars AK80-9 | ~9 / 18 Nm | 9:1 | integrated, CAN | |
| mjbots qdd100 beta | ~16 Nm peak | 6:1 | moteus integrated | |
| GIM6010-8 / GIM8108-8 class | ~5–20 Nm peak | 8:1 | integrated FOC, CAN | Budget QDD; quality varies |
| DIY: 5010/6374 drone/e-bike motor + printed 6–10:1 planetary/cycloidal + moteus r4.11 / ODrive S1 | — | — | — | Popular open-source route |

## 6. Joint sizing workflow (agent)
1. `systems_calc arm-torque` → design torque per joint (already × SF).
2. Pick motor; usable torque = 0.5–0.6 × holding (stepper) or rated continuous (BLDC/servo).
3. `systems_calc gear` with joint speed target → ratio window; pick a standard ratio in window with margin ≥ 1.2 if possible.
4. Check the **reduction's own torque rating** and printed-part stress.
5. Feed actual actuator masses back into `arm-torque` and iterate once.
