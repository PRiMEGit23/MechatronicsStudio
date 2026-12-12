# Sensors, Drivers, Power Protection & Connectors

> Datasheet values as of 2025–26; verify exact SKUs. Prices approximate.

## 1. Stepper drivers

| Part | Supply | Current (RMS / peak) | Interface | Features | Notes |
|---|---|---|---|---|---|
| **TMC2209** (BTT/FYSETC module) | 4.75–29 V | ~2.0 A / 2.8 A | STEP/DIR + UART | StealthChop2, SpreadCycle, StallGuard4, CoolStep, 256 µsteps | Default for NEMA17 ≤ 1.7 A RMS with heatsink + airflow |
| TMC2226 | 4.75–29 V | ~2.0 A / 2.8 A | STEP/DIR + UART | Like 2209, better thermal pad | |
| **TMC5160** (SilentStepStick-class or BTT module) | 8–60 V | external MOSFETs, 3–4+ A typical modules | SPI (+ STEP/DIR) | Motion controller built in, StallGuard2 | NEMA23 / 48 V systems |
| DRV8825 | 8.2–45 V | ~1.5 A / 2.2 A | STEP/DIR | 32 µsteps | Legacy, noisy |
| A4988 | 8–35 V | ~1 A / 2 A | STEP/DIR | 16 µsteps | Legacy, avoid for new designs |

TMC2209 UART: up to 4 drivers on one UART via MS1/MS2 address pins (0–3). VIO = 3.3 V from MCU.
Always add 100 µF+ low-ESR electrolytic per driver close to VM, plus a bulk cap on VMOT.

## 2. BLDC / FOC drivers
| Part | Voltage | Current | Interface | Notes |
|---|---|---|---|---|
| moteus r4.11 / n1 (mjbots) | 10–44 V / 10–54 V | ~100 A peak (r4.11 short bursts) | CAN-FD | Excellent docs, integrated encoder |
| ODrive S1 | 12–48 V | 40 A cont | CAN, USB, UART | |
| SimpleFOC Mini / B-G431B-ESC1 | 8–30 V / ≤ 24 V | 3–5 A / ~40 A peak | PWM/SPI / CAN | Open firmware |

## 3. Encoders (magnetic, absolute)
| Part | Resolution | Interface | Notes |
|---|---|---|---|
| AS5600 | 12-bit | I²C (fixed addr **0x36**) / analog / PWM | Needs I²C mux (TCA9548A) for > 1 per bus; slow-ish |
| **AS5048A** | 14-bit | SPI (AS5048B = I²C) | Default joint encoder; daisy-chainable |
| **MT6701** | 14-bit | SSI / I²C / ABZ / UVW | Cheap, fast, popular for FOC |
| AS5047P | 14-bit (ABI 12-bit) | SPI / ABI | FOC-grade, high speed |
Magnet: diametric 6×2.5 mm N35, 0.5–2 mm air gap, centered ±0.25 mm. Mount on **output** shaft to measure after backlash.

## 4. Limit / home / safety sensors
| Part | Type | Notes |
|---|---|---|
| Omron SS-5GL / D2F-01L | Micro switch, roller lever | Wire **NC** to MCU (broken wire = triggered) |
| LJ12A3-4-Z/BX | Inductive M12, NPN NO, 6–36 V, 4 mm | Needs level shifting / opto to 3.3 V |
| DRV5032 / AH3144-class | Hall switch | Home flags with small magnet |
| Optical slot (TCST2103 / EE-SX670) | Interrupter | Clean homing flags |
| E-stop: 22 mm mushroom, twist-release, 1NC | Latching | Breaks VMOT contactor/relay coil or driver EN supply — not just an MCU input |

## 5. Other sensors
| Part | Use | Interface |
|---|---|---|
| INA226 | Rail voltage/current/power, 36 V | I²C, shunt resistor |
| INA219 | Same, 26 V, cheaper | I²C |
| ACS723 / ACS711 | Hall current sensor (isolated) | analog |
| BNO085 | 9-DoF IMU with fusion | I²C/SPI/UART |
| ICM-42688-P | 6-DoF IMU, low noise | SPI |
| VL53L1X | ToF 4 m | I²C |

## 6. Power conversion & protection
| Function | Part | Notes |
|---|---|---|
| 24 V → 5 V 5 A | Pololu D24V50F5 / XL4015 module / TPS54560-based | Buck, not LDO |
| 24 V → 5 V 3 A | MP1584EN module (≤ 28 V in), LM2596 module | MP1584 hot at 3 A; derate to 2 A |
| 5 V → 3.3 V | AMS1117-3.3 (LDO, ~1 A), AP2112K-3.3 (600 mA) | LDO loss = (Vin−Vout)·I |
| Reverse polarity | P-MOSFET or ideal-diode controller (LM74700-Q1, LTC4359) | Avoid series Schottky at > 3 A |
| TVS on 24 V rail | SMBJ28A / SMCJ28A (standoff > supply) | Clamps back-EMF / hot-plug spikes |
| Fuse | ATO/ATC blade or 5×20 mm | ~1.25–1.5× steady current, slow-blow for motors |
| eFuse | TPS25982 (2.7–24 V, 15 A) | Resettable, adjustable limit |
| Bulk cap | 470–1000 µF 35 V low-ESR on VMOT | Plus per-driver 100 µF |
| PSU | Mean Well LRS-150-24 (6.5 A), LRS-350-24 (14.6 A); laptop-style 24 V bricks for ≤ 120 W | Enclosed; mains wiring by a qualified person |

## 7. Bus transceivers
| Part | Function | Notes |
|---|---|---|
| SN65HVD230 | CAN 3.3 V transceiver | ESP32 TWAI, STM32 bxCAN |
| TJA1051T/3 | CAN 3.3 V I/O, 5 V supply | Robust |
| MCP2515 + TJA1050 | SPI CAN controller | For SBCs without CAN |
| MAX3485 / SP3485 | RS-485 3.3 V | Dynamixel -R variants |
| 74LVC2G241 / 74HC126 | Half-duplex TTL buffer | Dynamixel/Feetech TTL bus |

## 8. Connectors
| Family | Pitch | Rating (per contact) | Locking | Use |
|---|---|---|---|---|
| **JST-GH** | 1.25 mm | 1 A | Yes (latch) | Encoders, I²C/SPI sensors, CAN in-robot |
| JST-PH | 2.0 mm | 2 A | Friction | Small sensors, LiPo balance |
| **JST-XH** | 2.5 mm | 3 A | Friction | Stepper motor leads ≤ 2 A, low-current power |
| **Molex Micro-Fit 3.0** | 3.0 mm | up to ~5–8.5 A (wire/pin count dependent) | Positive latch | Motors 2–5 A, board-to-board power |
| **XT30** | — | 15 A cont / 30 A burst | Friction | Main 24 V ≤ 10 A |
| **XT60** | — | 30 A cont / 60 A burst | Friction | Batteries, main power > 10 A |
| Phoenix 5.08 mm screw/pluggable | 5.08 mm | 10–15 A | Screw | PSU input, field wiring |
| GX12/GX16 aviation | — | 5–7 A | Threaded | Detachable tool/arm cables |
| M8/M12 circular | — | 2–4 A | Threaded, IP67 | Outdoor sensors |
Never use Dupont jumpers in a moving or vibrating machine; crimp with the correct tool (Engineer PA-09 / IWISS SN-28B family for JST/Dupont, SN-2549 for Micro-Fit).
