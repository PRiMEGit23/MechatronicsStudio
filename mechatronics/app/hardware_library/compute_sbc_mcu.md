# Compute: MCUs and SBCs

> Reference data for agent part selection. Specs are from manufacturer datasheets as of 2025–26;
> prices are rough street prices (USD / INR, India retail) and change often. Mark anything you
> quote from here as `VERIFY` in a BOM until checked against a live listing.

## 1. Architecture decision

| Situation | Choose | Why |
|---|---|---|
| ≤ 6 steppers/servos, pre-programmed or serial/Wi-Fi teleop | **MCU only** (ESP32-S3 / RP2350 / STM32G4) | Deterministic step timing, instant boot, low power |
| Vision, SLAM, ROS 2 navigation, LLM/VLM | **Split: SBC + MCU** | SBC plans at 10–50 Hz; MCU does step pulses, encoders, safety at 1–20 kHz |
| Only high-level logic, smart actuators with own controllers (Dynamixel, CAN BLDC) | **SBC only** possible | Actuators close their own loops; keep a hardware E-stop anyway |
| Brushless FOC on several joints | MCU with FOC hardware (STM32G4) or per-joint drivers (moteus, ODrive) on CAN | Current loops at 20–40 kHz |

Rule: **never generate step pulses or run safety interlocks on Linux user space.**

## 2. Microcontrollers

| Part | Core / clock | RAM / Flash | Notable I/O | Good for | Price (approx) |
|---|---|---|---|---|---|
| **ESP32-S3** (ESP32-S3-DevKitC-1 N16R8) | 2× Xtensa LX7 @ 240 MHz | 512 KB + 8 MB PSRAM / 16 MB | Wi-Fi, BLE 5, TWAI (CAN 2.0, needs transceiver), RMT, MCPWM, 45 GPIO | Default arm/robot controller, micro-ROS over Wi-Fi | $10–15 / ₹900–1,400 |
| **RP2350** (Raspberry Pi Pico 2 / Pico 2 W) | 2× Cortex-M33 @ 150 MHz | 520 KB / 4 MB ext | 3× PIO blocks (12 SMs), 24 PWM ch | Precise step generation via PIO, many encoders | $5–7 / ₹450–700 |
| **RP2040** (Pico / Pico W) | 2× Cortex-M0+ @ 133 MHz | 264 KB / 2 MB ext | 2× PIO | Budget step/servo control | $4–6 / ₹350–600 |
| **STM32G431** (NUCLEO-G431RB / B-G431B-ESC1) | Cortex-M4F @ 170 MHz | 32 KB / 128 KB | FDCAN, HRTIM-class advanced timers, op-amps, comparators | FOC motor control, CAN nodes | $15–25 |
| **STM32F446** (NUCLEO-F446RE) | Cortex-M4F @ 180 MHz | 128 KB / 512 KB | 2× CAN, many timers | General robot controller | $15–20 |
| **Teensy 4.1** | Cortex-M7 @ 600 MHz | 1 MB / 8 MB | 3× CAN (1× CAN FD), Ethernet PHY | Heavy kinematics on-MCU, many axes | $32–40 / ₹4,000+ |
| **ATmega2560** (Arduino Mega) | AVR @ 16 MHz | 8 KB / 256 KB | 54 GPIO | Legacy / RAMPS only — avoid for new designs | $10–40 |

Notes
- ESP32-S3: avoid strapping pins (GPIO0, 3, 45, 46) and PSRAM-used pins (GPIO 35–37 on octal-PSRAM modules) for critical I/O.
- RP2350/RP2040 are 3.3 V only; not 5 V tolerant.
- For step rates > 50 kHz per axis across ≥ 4 axes, use RMT (ESP32), PIO (RP2xxx) or hardware timers, not bit-banging.

## 3. Single-board computers

| Board | SoC | RAM | AI accel | Notes | Price (approx) |
|---|---|---|---|---|---|
| **Raspberry Pi 5** | BCM2712, 4× Cortex-A76 @ 2.4 GHz | 4/8/16 GB | none (add AI HAT+ / AI Kit, Hailo) | Best software support, PCIe x1, 2× MIPI CSI/DSI; needs 5 V 5 A PSU + active cooler | $60–120 |
| Raspberry Pi 4 B | 4× Cortex-A72 @ 1.8 GHz | 2–8 GB | none | Mature, cooler running | $45–75 |
| **NVIDIA Jetson Orin Nano Super Dev Kit** | 6× A78AE + Ampere GPU | 8 GB | up to 67 TOPS (INT8) | CUDA/TensorRT, ROS 2 + Isaac ROS; 7–25 W | ~$249 |
| Radxa ROCK 5B / Orange Pi 5 | RK3588 / RK3588S, 4× A76 + 4× A55 | 4–32 GB | 6 TOPS NPU (RKNN) | Fast, cheaper; vendor kernels lag | $80–180 |
| Raspberry Pi Zero 2 W | 4× A53 @ 1 GHz | 512 MB | none | Tiny teleop bridge / camera streamer | $15 |

ROS 2: use Ubuntu 24.04 + ROS 2 Jazzy on Pi 5/RK3588; JetPack 6 + Humble/Jazzy containers on Jetson.
SBC↔MCU link: USB-CDC or UART at ≥ 921600 baud, or micro-ROS (serial/UDP), or CAN via MCP2515/USB-CAN.

## 4. Selection checklist
- [ ] Count I/O: step+dir (2/axis), enable (shared ok), encoder bus (SPI CS per encoder or I²C mux), limit switches, E-stop sense, PWM servo, UART to drivers
- [ ] Loop rates: step gen ≥ 20 kHz/axis, encoder read ≥ 1 kHz, trajectory update 200–1000 Hz
- [ ] Logic level matches drivers (TMC2209 VIO = 3.3 V ok)
- [ ] Watchdog enabled; safe state = drivers disabled (EN high on TMC)
