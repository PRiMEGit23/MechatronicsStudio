"""More electronics: sensors and cameras, LiDAR, keypads, connectors (USB, barrel, RJ45, D-sub,
power), switches and buttons, relays, fuses, shields and 3D-printer/CNC boards, more single-board
computers and power modules.

Module boards follow the same convention as families_boards: lower-left corner at the origin,
component side up. Panel parts (switches, buttons, glands) have the panel's front face at z = 0,
the body below it.
"""
from .build import Part
from .families_boards import _board


def _mod(name, cat, L, W, color="pcb_blue", holes=True, desc="", tags="", h=2.0, chip=None):
    hp = [(2.5, 2.5), (L - 2.5, 2.5), (2.5, W - 2.5), (L - 2.5, W - 2.5)] if holes and L > 15 and W > 15 else []
    p = _board(name, cat, L, W, color, holes=hp, hole_d=2.5 if L < 40 else 3.0, desc=desc or f"{name} module, about {L:g} × {W:g} mm.",
               tags=tags)
    if chip:
        cl, cw, chh, ccol = chip
        p.box(cl, cw, chh, (L / 2 - cl / 2, W / 2 - cw / 2, 1.6), ccol)
    else:
        p.box(min(L * 0.3, 7), min(W * 0.3, 7), h * 0.5, (L / 2 - min(L * 0.15, 3.5), W / 2 - min(W * 0.15, 3.5), 1.6), "black")
    return p


def sensors():
    out = []
    S = "Sensors"
    for name, L, W, chip, tags in (
            ("MLX90614 IR thermometer", 17, 11.5, (9.5, 9.5, 8, "metal"), "temperature infrared contactless"),
            ("BH1750 light sensor", 19, 14, (3, 3, 1, "black"), "light lux ambient"),
            ("VL6180X ToF sensor", 13, 18, (4.8, 2.8, 1, "black"), "distance tof"),
            ("GY-87 10-DOF IMU", 22, 17, (4, 4, 1, "black"), "imu accelerometer gyro barometer"),
            ("LSM6DSOX + LIS3MDL 9-DOF", 25.4, 17.8, (3, 2.5, 1, "black"), "imu adafruit"),
            ("MAX4466 microphone amp", 20, 14, (9.7, 9.7, 6.7, "metal"), "microphone audio electret"),
            ("TCS3200 colour sensor", 33, 33, (8, 8, 2, "white"), "colour color rgb"),
            ("US-100 ultrasonic sensor", 45, 20, None, "ultrasonic distance sonar"),
            ("HC-SR04P ultrasonic sensor (3.3 V)", 45, 20, None, "ultrasonic distance sonar"),
            ("A3144 hall switch module", 25, 12, None, "hall magnet switch"),
            ("Reed switch module", 32, 14, (14, 2.3, 2.3, "glass"), "reed magnet switch door"),
            ("TTP223 capacitive touch", 24, 15, (10, 10, 0.2, "gold"), "touch capacitive button"),
            ("XGZP6847 pressure sensor", 20, 14, (12, 12, 8, "black"), "pressure air gauge"),
            ("BMP388 barometer", 18, 13, (2, 2, 1, "metal"), "barometer altitude pressure"),
            ("SHT40 humidity sensor", 15, 12, (1.5, 1.5, 0.5, "white"), "humidity temperature"),
            ("CCS811 air quality", 21, 18, (2.7, 4, 1, "black"), "air quality co2 voc"),
            ("SCD40 CO2 sensor", 25, 23, (10, 10, 6.5, "black"), "co2 carbon dioxide"),
            ("MQ-3 alcohol sensor module", 32, 22, (19, 19, 16, "metal"), "gas alcohol mq"),
            ("MQ-4 methane sensor module", 32, 22, (19, 19, 16, "metal"), "gas methane mq"),
            ("MQ-7 CO sensor module", 32, 22, (19, 19, 16, "metal"), "gas carbon monoxide mq"),
            ("MQ-9 gas sensor module", 32, 22, (19, 19, 16, "metal"), "gas lpg co mq"),
            ("ACS758 200 A current sensor", 35, 34, (14, 10, 4, "black"), "current hall"),
            ("ZMPT101B voltage sensor", 49, 19, (20, 15, 15, "blue"), "ac voltage mains"),
            ("TF-Luna LiDAR", 35, 21.25, (35, 21.25, 12, "black"), "lidar distance tof benewake"),
            ("TFmini-S LiDAR", 42, 15, (42, 15, 16, "black"), "lidar distance tof benewake"),
            ("Garmin LIDAR-Lite v3", 40, 48, (40, 48, 20, "black"), "lidar distance"),
    ):
        out.append(_mod(name, S, L, W, chip=chip, tags=tags))
    p = Part("RPLIDAR A1 360° scanner", S, "lidar", "SLAMTEC RPLIDAR A1 2D laser scanner, Ø70 mm turret.", "typical", "4 × M2.5", "lidar slam ros 360 rplidar")
    p.box(98.5, 70, 25, (-28, -35, 0), "black", "Base")
    p.cyl(70, 16, (0, 0, 25), "Z", "black", "Turret")
    out.append(p)
    p = Part("LD19 / LD06 360° LiDAR", S, "lidar", "LDROBOT LD19 2D LiDAR, Ø38 mm turret.", "typical", "2 × M2.5", "lidar slam ros 360 ldrobot")
    p.box(54, 46, 20, (-27, -23, 0), "black", "Base")
    p.cyl(38, 15, (0, 0, 20), "Z", "black", "Turret")
    out.append(p)
    for name, L, W, lens in (("OV2640 camera module", 24, 24, 8), ("OV7670 camera module", 35, 34, 14), ("Raspberry Pi Camera v2", 25, 24, 8),
                             ("Raspberry Pi HQ Camera", 38, 38, 30), ("Raspberry Pi Global Shutter Camera", 38, 38, 30),
                             ("ESP32-S3 EYE camera board", 54, 25, 8), ("HuskyLens AI camera", 52, 44.5, 12), ("Pixy2 camera", 38, 42, 12),
                             ("Intel RealSense D435 (envelope)", 90, 25, 25), ("USB webcam module 1080p", 38, 38, 15)):
        if "RealSense" in name:
            p = Part(name, S, "cameras", f"{name}: 90 × 25 × 25 mm body.", "typical", "1/4-20 and 2 × M3", "camera depth stereo realsense")
            p.box(90, 25, 25, (0, 0, 0), "metal")
            out.append(p)
            continue
        p = _mod(name, S, L, W, "pcb_black" if "Pi" in name or "Husky" in name else "pcb_blue", chip=(lens, lens, lens * 0.7, "black"),
                 tags="camera vision image")
        p.family = "cameras"
        out.append(p)
    for name, rows, cols, L, W in (("Membrane keypad 4×4", 4, 4, 69, 77), ("Membrane keypad 3×4", 4, 3, 51, 64), ("Membrane keypad 1×4", 1, 4, 69, 20)):
        p = Part(name, S, "keypads", f"{name}, adhesive, ribbon cable.", "typical", "adhesive", "keypad membrane matrix")
        p.box(L, W, 0.8, (0, 0, 0), "black", "Pad")
        out.append(p)
    for name, L, W in (("Keypad 4×4 PCB tactile", 60, 60), ("Rotary encoder module EC11 with button", 32, 19)):
        out.append(_mod(name, S, L, W, chip=(12, 12, 6, "metal"), tags="keypad encoder input"))
    return out


def connectors():
    out = []
    C = "Connectors"
    for name, L, W, H, col, tags in (
            ("USB-C receptacle 16-pin (SMD)", 8.94, 7.35, 3.26, "metal", "usb c type-c receptacle"),
            ("USB-C receptacle 24-pin mid-mount", 8.94, 7.6, 3.2, "metal", "usb c type-c"),
            ("Micro-USB B receptacle (SMD)", 7.5, 5.0, 2.5, "metal", "micro usb"),
            ("USB-A receptacle (THT)", 14, 13.1, 7, "metal", "usb a host"),
            ("USB-B receptacle (THT)", 12, 16, 11, "metal", "usb b printer"),
            ("RJ45 jack (plain)", 16, 16.5, 13, "metal", "rj45 ethernet"),
            ("RJ11 jack 6P4C", 13.5, 15, 11.5, "white", "rj11 phone"),
            ("DC barrel jack 5.5 × 2.1 (PCB)", 14, 9, 11, "black", "dc barrel jack power 5.5 2.1"),
            ("DC barrel jack 5.5 × 2.5 (PCB)", 14, 9, 11, "black", "dc barrel jack power"),
            ("HDMI receptacle (SMD)", 15, 11.2, 6, "metal", "hdmi video"),
            ("Micro-HDMI receptacle", 7.5, 6.6, 3.4, "metal", "micro hdmi"),
            ("SD card socket (push-push)", 28, 29, 3, "metal", "sd card socket"),
            ("microSD card socket", 14, 15, 1.9, "metal", "microsd tf card socket"),
            ("3.5 mm audio jack (PJ-320)", 12, 6, 5, "black", "audio jack headphone trrs"),
            ("U.FL connector", 3, 3, 1.25, "gold", "ufl ipex rf antenna"),
            ("Battery holder CR2032 (PCB)", 20, 23, 5, "black", "coin cell holder cr2032"),
    ):
        p = Part(name, C, "board connectors", f"{name}, {L} × {W} × {H} mm body.", "datasheet" if "USB-C" in name else "typical", "PCB",
                 tags)
        p.box(L, W, H, (-L / 2, -W / 2, 0), col)
        out.append(p)
    for name, shell, h in (("D-sub DE-9 male (panel)", (30.8, 12.5), 8), ("D-sub DE-9 female (panel)", (30.8, 12.5), 8),
                           ("D-sub DB-15 male (panel)", (39.1, 12.5), 8), ("D-sub DB-25 female (panel)", (53, 12.5), 8),
                           ("D-sub DE-15 VGA female", (30.8, 12.5), 8)):
        p = Part(name, C, "panel connectors", f"{name}; flange {shell[0]} × {shell[1]} mm, screws 25 mm apart (DE-9).", "standard", "2 × #4-40",
                 "dsub db9 de9 serial rs232 vga")
        p.box(shell[0], shell[1], 1, (-shell[0] / 2, -shell[1] / 2, 0), "metal", "Flange")
        p.box(shell[0] * 0.55, shell[1] * 0.65, h, (-shell[0] * 0.275, -shell[1] * 0.325, 1), "metal", "Shell")
        p.box(shell[0] * 0.6, shell[1] * 0.8, 6, (-shell[0] * 0.3, -shell[1] * 0.4, -6), "black", "Body")
        out.append(p)
    for name, D, L, tags in (("GX12 aviation connector 4-pin", 12, 26, "aviation gx12 circular"), ("GX16 aviation connector 5-pin", 16, 30, "aviation gx16 circular"),
                             ("GX20 aviation connector 7-pin", 20, 35, "aviation gx20 circular"), ("M8 sensor connector 4-pin (panel)", 8, 18, "m8 sensor circular"),
                             ("M12 sensor connector 4-pin (panel)", 12, 24, "m12 sensor circular industrial"),
                             ("Panel-mount DC jack 5.5 × 2.1", 11, 20, "dc barrel panel"), ("Panel-mount BNC", 9.6, 24, "bnc coax"),
                             ("Panel-mount USB-C extension", 22, 25, "usb c panel"), ("IEC C14 power inlet", 27, 30, "iec c14 mains inlet")):
        p = Part(name, C, "panel connectors", f"{name}, panel front at z = 0.", "typical", f"panel hole Ø{D:g} mm", tags)
        if "IEC" in name:
            p.box(31, 24, 2, (-15.5, -12, 0), "black", "Flange")
            p.box(27, 19, L, (-13.5, -9.5, -L), "black", "Body")
        else:
            p.hexagon(D + 4, 2.5, (0, 0, 0), "metal", "Nut")
            p.cyl(D + 2, 8, (0, 0, 2.5), "Z", "metal", "Front")
            p.cyl(D, L - 8, (0, 0, -(L - 8)), "Z", "metal", "Body")
        out.append(p)
    for name, L, W, H, col in (("XT30 connector pair", 10.2, 5.4, 20, "yellow"), ("XT60 connector pair", 15.7, 8.2, 31, "yellow"),
                               ("XT90 connector pair", 21.5, 10.5, 40, "yellow"), ("EC5 connector pair", 22, 11, 38, "blue"),
                               ("Deans T-plug pair", 15, 8, 28, "red"), ("Anderson Powerpole 45 A pair", 15.9, 15.9, 50, "red"),
                               ("JST RCY pair", 8, 4, 22, "red"), ("MR30 connector", 12, 6, 15, "yellow")):
        p = Part(name, C, "power connectors", f"{name}, mated.", "typical", "", "power connector battery xt60 deans anderson")
        p.box(L, W, H, (-L / 2, -W / 2, 0), col)
        out.append(p)
    for poles in (2, 3, 4, 5, 8, 12):
        p = Part(f"Wago 2273 push wire connector {poles}-pole", C, "wire connectors", f"Wago 2273 compact splicing connector, {poles} wires.",
                 "typical", "", "wago splice wire connector lever")
        p.box(poles * 3.3 + 1.5, 9.8, 13.5, (0, 0, 0), "white" if poles < 8 else "grey")
        out.append(p)
    return out


def switches():
    out = []
    S = "Switches and controls"
    for name, L, W, D, tags in (("Rocker switch KCD1 (21 × 15)", 21, 15, 18, "rocker power switch kcd1"),
                                ("Rocker switch KCD3 lit (31 × 25)", 31, 25, 25, "rocker power switch lit"),
                                ("Round rocker switch Ø20", 23, 23, 18, "rocker round switch"),
                                ("Toggle switch MTS-102 (SPDT)", 13, 8, 18, "toggle switch mini spdt"),
                                ("Toggle switch MTS-202 (DPDT)", 13, 13, 18, "toggle switch mini dpdt"),
                                ("Key switch 2-position", 19, 19, 30, "key lock switch"),
                                ("Emergency stop button 22 mm", 40, 40, 45, "emergency stop e-stop mushroom"),
                                ("Push button 16 mm metal (lit)", 18, 18, 30, "push button metal momentary latching led"),
                                ("Push button 19 mm metal (lit)", 22, 22, 34, "push button metal momentary latching led"),
                                ("Push button 22 mm metal (lit)", 25, 25, 38, "push button metal momentary latching led"),
                                ("Arcade button 30 mm", 33, 33, 32, "arcade button game"),
                                ("Arcade button 60 mm (dome)", 60, 60, 40, "arcade button dome big"),
                                ("Panel LED indicator 8 mm", 10, 10, 20, "indicator led pilot lamp panel"),
                                ("Panel LED indicator 22 mm", 28, 28, 35, "indicator led pilot lamp panel")):
        p = Part(name, S, "panel switches", f"{name}; panel front at z = 0.", "typical", "panel cutout", tags)
        if name.startswith(("Emergency", "Push", "Arcade", "Panel", "Round", "Key")):
            p.cyl(L, 4 if "Emergency" not in name else 18, (0, 0, 0), "Z", "red" if "Emergency" in name else "metal", "Front")
            p.cyl(L * 0.75, D, (0, 0, -D), "Z", "black", "Body")
        else:
            p.box(L, W, 3, (-L / 2, -W / 2, 0), "black", "Bezel")
            p.box(L * 0.85, W * 0.85, D, (-L * 0.425, -W * 0.425, -D), "black", "Body")
            if "Toggle" in name:
                p.cyl(2.5, 10, (0, 0, 3), "Z", "metal", "Lever")
        out.append(p)
    for n in (1, 2, 3, 4, 5, 6, 8, 10, 12):
        p = Part(f"DIP switch {n}-position", S, "dip switches", f"{n}-way DIP switch, 2.54 mm pitch, through-hole.", "standard", "DIP footprint",
                 "dip switch configuration")
        p.box(n * 2.54 + 0.5, 9.9, 5.5, (0, 0, 0), "red" if n % 2 else "blue")
        p.leads(n, 2.54, (1.52, 0.6, 0), n2=2, pitch2=7.62)
        out.append(p)
    for name, L, W, H in (("Slide switch SS12D00 (SPDT)", 8.6, 3.6, 3.5), ("Slide switch SS12F15 (panel)", 12, 6, 7),
                          ("Micro limit switch KW11-3Z (roller)", 20, 6.4, 10), ("Micro limit switch KW12 (lever)", 28, 10, 16),
                          ("Snap-action switch V-15 (roller lever)", 28, 10, 16), ("Mechanical keyswitch (Cherry MX style)", 15.6, 15.6, 18.5),
                          ("Low-profile keyswitch (Choc style)", 15, 15, 11), ("Reed switch 2 × 14 mm (glass)", 14, 2, 2),
                          ("Tilt switch SW-520D", 12, 6, 6), ("Optical endstop (slot)", 33, 11, 11)):
        p = Part(name, S, "switches", f"{name}.", "typical", "", "switch limit endstop keyswitch slide")
        p.box(L, W, H, (0, 0, 0), "black" if "Reed" not in name else "glass")
        out.append(p)
    for name, D, L in (("Fuse holder 5 × 20 (panel)", 15, 40), ("Fuse holder blade ATO (inline)", 18, 50), ("Fuse holder blade (PCB)", 20, 10),
                       ("Resettable PTC fuse (radial)", 9, 12), ("Circuit breaker 10 A (thermal, panel)", 16, 40)):
        p = Part(name, S, "fuses", f"{name}.", "typical", "", "fuse holder protection breaker ptc")
        p.cyl(D, L, (0, 0, -L), "Z", "black", "Body")
        out.append(p)
    for name, L, W, H, col in (("Relay Omron G5LE 5 V", 22.5, 16.5, 19, "black"), ("Relay HF46F 5 V", 18.4, 10.2, 15.5, "black"),
                               ("Automotive relay 40 A (4-pin)", 28, 28, 33, "black"), ("Reed relay SIP-1A05", 19.5, 5, 7.5, "black"),
                               ("DIN-rail relay module 1-ch", 15.8, 72, 90, "grey"), ("Contactor 25 A (DIN)", 45, 76, 80, "white")):
        p = Part(name, "Power and switching", "relays", f"{name}.", "typical", "", "relay contactor switching coil")
        p.box(L, W, H, (0, 0, 0), col)
        out.append(p)
    return out


def boards_more():
    out = []
    for name, cat, L, W, color, holes, tags in (
            ("Arduino CNC Shield V3", "Motor drivers", 68.6, 53.3, "pcb_blue", [(15.24, 50.8), (66.04, 7.62), (66.04, 35.56)], "cnc shield grbl stepper"),
            ("RAMPS 1.4", "Motor drivers", 101.6, 60.5, "pcb_red", [(15.24, 50.8), (66.04, 7.62), (66.04, 35.56), (90.17, 50.8)], "ramps 3d printer"),
            ("BTT SKR Mini E3 V3", "Motor drivers", 101.8, 70.3, "pcb_black", [(3.5, 3.5), (98.3, 3.5), (3.5, 66.8), (98.3, 66.8)], "skr 3d printer board"),
            ("BTT Octopus V1.1", "Motor drivers", 160, 100, "pcb_black", [(4, 4), (156, 4), (4, 96), (156, 96)], "octopus 3d printer klipper"),
            ("Adafruit Motor Shield V2", "Motor drivers", 68.6, 53.3, "pcb_blue", [(15.24, 50.8), (66.04, 7.62), (66.04, 35.56)], "motor shield"),
            ("L293D motor shield", "Motor drivers", 68.6, 53.3, "pcb_blue", [(15.24, 50.8), (66.04, 7.62), (66.04, 35.56)], "motor shield l293d"),
            ("Cytron MDD10A dual 10 A driver", "Motor drivers", 84, 62, "pcb_red", [(3.5, 3.5), (80.5, 3.5), (3.5, 58.5), (80.5, 58.5)], "motor driver dc"),
            ("Pololu DRV8876 carrier", "Motor drivers", 15.2, 17.8, "pcb_blue", [], "motor driver dc pololu"),
            ("Arduino prototyping shield", "Prototyping", 68.6, 53.3, "pcb_blue", [(15.24, 50.8), (66.04, 7.62), (66.04, 35.56)], "proto shield"),
            ("Arduino Ethernet Shield 2", "Communication and I/O", 68.6, 53.3, "pcb_teal", [(15.24, 50.8), (66.04, 7.62), (66.04, 35.56)], "ethernet shield"),
            ("Orange Pi 5", "Single-board computers", 100, 62, "pcb_black", [(3.5, 3.5), (96.5, 3.5), (3.5, 58.5), (96.5, 58.5)], "orange pi rk3588 sbc"),
            ("Rock 5B", "Single-board computers", 100, 72, "pcb_black", [(3.5, 3.5), (96.5, 3.5), (3.5, 68.5), (96.5, 68.5)], "rock rk3588 sbc"),
            ("Raspberry Pi Compute Module 4 IO Board (CM4)", "Single-board computers", 160, 90, "pcb", [(3.5, 3.5), (156.5, 3.5), (3.5, 86.5), (156.5, 86.5)], "cm4 compute module"),
            ("Raspberry Pi Sense HAT", "Sensors", 65, 56.5, "pcb", [(3.5, 3.5), (61.5, 3.5), (3.5, 52.5), (61.5, 52.5)], "hat raspberry"),
            ("Raspberry Pi PoE+ HAT", "Power and switching", 65, 56.5, "pcb_black", [(3.5, 3.5), (61.5, 3.5), (3.5, 52.5), (61.5, 52.5)], "hat poe raspberry"),
            ("Arduino Portenta H7", "Controller boards", 66.04, 25.4, "pcb_black", [], "portenta stm32h7"),
            ("Arduino Nano 33 BLE Sense", "Controller boards", 45, 18, "pcb_teal", [], "nano ble sense"),
            ("Adafruit Feather RP2040", "Controller boards", 50.8, 22.8, "pcb_black", [(2.5, 2.5), (48.3, 2.5), (2.5, 20.3), (48.3, 20.3)], "feather rp2040"),
            ("Raspberry Pi Pico 2 W", "Controller boards", 51, 21, "pcb", [(2, 4.8), (2, 16.2), (49, 4.8), (49, 16.2)], "pico rp2350 wifi"),
            ("ESP32-C6-DevKitC-1", "Controller boards", 54, 25.4, "pcb_black", [], "esp32 c6 zigbee thread wifi6"),
            ("ESP32-H2-DevKitM-1", "Controller boards", 54, 25.4, "pcb_black", [], "esp32 h2 zigbee thread"),
            ("STM32 Nucleo-32 L432KC", "Controller boards", 50.8, 18.5, "pcb", [], "stm32 nucleo"),
            ("STM32 Nucleo-144 F767ZI", "Controller boards", 133.3, 70, "pcb", [(3, 3), (130.3, 3), (3, 67), (130.3, 67)], "stm32 nucleo"),
            ("XL6019 buck-boost converter", "Power and switching", 50, 30, "pcb_blue", [(3, 3), (47, 27)], "buck boost dc converter"),
            ("ZK-4KX buck-boost with display", "Power and switching", 52, 41, "pcb_blue", [], "buck boost dc converter display adjustable"),
            ("DC-DC 300 W 20 A buck converter", "Power and switching", 65, 47, "pcb_blue", [(3, 3), (62, 3), (3, 44), (62, 44)], "buck high current"),
            ("LM317 adjustable regulator module", "Power and switching", 36, 20, "pcb_blue", [], "lm317 linear regulator"),
            ("TP5100 2S Li-ion charger", "Power and switching", 25, 21, "pcb_blue", [], "charger 2s lithium"),
            ("ATX breakout board", "Power and switching", 60, 50, "pcb_black", [(3, 3), (57, 3), (3, 47), (57, 47)], "atx power supply breakout"),
            ("12 V to 5 V 3 A step-down (potted)", "Power and switching", 46, 27, "black", [], "dc converter car 12v 5v"),
            ("Pololu S9V11F5 5 V step-up/down", "Power and switching", 15.2, 12.7, "pcb_blue", [], "pololu regulator buck boost"),
            ("INA3221 3-ch power monitor", "Sensors", 30, 21, "pcb_blue", [], "current voltage monitor"),
            ("MCP4725 DAC", "Communication and I/O", 18, 15, "pcb_blue", [], "dac i2c analog output"),
            ("MCP23017 I/O expander", "Communication and I/O", 40, 20, "pcb_blue", [], "gpio expander i2c"),
            ("CAN transceiver SN65HVD230", "Communication and I/O", 22, 12, "pcb_blue", [], "can bus transceiver"),
            ("ESP-NOW / LoRa SX1262 module (Wio)", "Communication and I/O", 20, 20, "pcb_black", [], "lora sx1262"),
            ("Raspberry Pi Pico motor board (Maker Pi)", "Motor drivers", 88, 64, "pcb_black", [(3, 3), (85, 3), (3, 61), (85, 61)], "cytron maker pi rp2040"),
    ):
        p = _board(name, cat, L, W, color, holes=holes, hole_d=3.2, tags=tags, desc=f"{name}, {L:g} × {W:g} mm board.")
        p.box(min(14, L * 0.3), min(14, W * 0.3), 2, (L * 0.4, W * 0.4, 1.6), "black")
        out.append(p)
    return out
