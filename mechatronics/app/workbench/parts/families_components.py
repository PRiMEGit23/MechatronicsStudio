"""Connectors, passives, semiconductor packages, switches and other board-level parts.

Pitches and package bodies follow the standard (JEDEC/EIA sizes, connector series pitches);
housing heights are the series' typical values.
"""
from .build import Part


def _header(name, n, rows, pitch, h, color, pin_len, below, family, tags, female=False, right_angle=False):
    p = Part(name, "Connectors", family, f"{n * rows} positions, {pitch} mm pitch.", "standard", "through-hole", tags)
    L, W = n * pitch, rows * pitch
    p.box(L, W, h, (-L / 2, -W / 2, 0), color, "Housing")
    if not female:
        side = 0.64 if pitch >= 2.0 else 0.4
        if right_angle:
            pin = p.box(side, side, below + h / 2, (-L / 2 + pitch / 2 - side / 2, -W / 2 + pitch / 2 - side / 2, -below), "gold", "Pin")
            p.pattern(pin, n, (1, 0, 0), pitch, rows, (0, 1, 0), pitch)
            arm = p.box(side, pin_len, side, (-L / 2 + pitch / 2 - side / 2, -W / 2, h / 2), "gold", "Arm")
            p.pattern(arm, n, (1, 0, 0), pitch)
        else:
            pin = p.box(side, side, pin_len, (-L / 2 + pitch / 2 - side / 2, -W / 2 + pitch / 2 - side / 2, -below), "gold", "Pin")
            p.pattern(pin, n, (1, 0, 0), pitch, rows, (0, 1, 0), pitch)
    return p


def headers():
    out = []
    for n in range(1, 41):
        out.append(_header(f"Pin header male 1×{n} 2.54 mm", n, 1, 2.54, 2.5, "black", 11.5, 3.0, "pin headers", "pin header male dupont"))
        out.append(_header(f"Pin header male 2×{n} 2.54 mm", n, 2, 2.54, 2.5, "black", 11.5, 3.0, "pin headers", "pin header male dual"))
        out.append(_header(f"Pin header female 1×{n} 2.54 mm", n, 1, 2.54, 8.5, "black", 0, 0, "socket headers", "female header socket", True))
        out.append(_header(f"Pin header female 2×{n} 2.54 mm", n, 2, 2.54, 8.5, "black", 0, 0, "socket headers", "female header socket dual", True))
        out.append(_header(f"Pin header right-angle 1×{n} 2.54 mm", n, 1, 2.54, 2.5, "black", 6.0, 3.0, "pin headers", "pin header right angle", right_angle=True))
        if n >= 2:
            out.append(_header(f"Pin header male 1×{n} 2.0 mm", n, 1, 2.0, 2.0, "black", 8.0, 2.8, "pin headers", "pin header 2mm"))
            out.append(_header(f"Pin header male 2×{n} 1.27 mm", n, 2, 1.27, 1.5, "black", 5.0, 2.0, "pin headers", "pin header 1.27mm"))
    # wire-to-board series: (pitch, body depth, height, extra length, colour, max positions)
    for series, pitch, depth, h, extra, color, nmax, tags in (("JST XH", 2.5, 5.75, 7.0, 2.4, "white", 12, "jst xh"),
                                                              ("JST PH", 2.0, 4.5, 6.0, 1.9, "white", 12, "jst ph"),
                                                              ("JST SH", 1.0, 4.25, 2.95, 2.0, "white", 10, "jst sh qwiic stemma"),
                                                              ("JST ZH", 1.5, 3.5, 4.5, 1.5, "white", 10, "jst zh"),
                                                              ("JST VH", 3.96, 7.8, 10.5, 3.9, "white", 10, "jst vh power"),
                                                              ("Molex KK 254", 2.54, 5.8, 12.4, 0.0, "white", 12, "molex kk"),
                                                              ("Molex Micro-Fit 3.0 (1 row)", 3.0, 9.9, 9.4, 3.0, "black", 12, "microfit molex power"),
                                                              ("Molex Pico-Blade", 1.25, 4.6, 3.5, 1.9, "white", 12, "picoblade molex 1.25"),
                                                              ("JST GH", 1.25, 4.25, 4.25, 2.0, "white", 12, "jst gh pixhawk")):
        for n in range(2, nmax + 1):
            L = pitch * (n - 1) + extra + pitch
            p = Part(f"{series} {n}-pin header", "Connectors", "wire-to-board", f"{series}, {n} positions, {pitch} mm pitch, vertical.",
                     "standard", "through-hole or SMD", tags)
            p.box(L, depth, h, (-L / 2, -depth / 2, 0), color)
            out.append(p)
    for pitch, h, depth, color in ((5.08, 10.0, 7.6, "blue"), (5.0, 10.0, 7.6, "green"), (3.5, 8.5, 7.0, "green"), (2.54, 8.5, 6.5, "blue")):
        for n in range(2, 13):
            p = Part(f"Screw terminal {n}-pin {pitch} mm", "Connectors", "terminal blocks", f"PCB screw terminal, {n} ways, {pitch} mm.",
                     "standard", "through-hole", "screw terminal block")
            L = n * pitch
            p.box(L, depth, h, (-L / 2, -depth / 2, 0), color, "Block")
            s = p.cyl(pitch * 0.6, 0.5, (-L / 2 + pitch / 2, 0, h), "Z", "metal", "Screw")
            p.pattern(s, n, (1, 0, 0), pitch)
            out.append(p)
    for n in (3, 4, 5, 7, 8, 10, 12, 13, 15, 17, 20, 25, 32):
        L = 2.54 * n + 7.6
        p = Part(f"IDC box header 2×{n}", "Connectors", "idc", f"Shrouded box header, {2 * n} positions, 2.54 mm.", "standard",
                 "through-hole", "idc box header ribbon")
        p.box(L, 8.85, 9.0, (-L / 2, -4.425, 0), "black")
        p.cut(2.54 * n + 0.8, 6.4, 8.0, (-(2.54 * n + 0.8) / 2, -3.2, 1.2))
        out.append(p)
    # single connectors: (name, L, W, H, colour, tags, z offset)
    for name, L, W, H, color, tags in (("USB-C receptacle (SMD)", 8.94, 7.35, 3.26, "metal", "usb type c"),
                                       ("Micro-USB B receptacle", 7.5, 5.0, 2.5, "metal", "micro usb"),
                                       ("Mini-USB B receptacle", 7.7, 9.2, 4.0, "metal", "mini usb"),
                                       ("USB-A receptacle", 14.0, 13.1, 7.0, "metal", "usb a"),
                                       ("USB-B receptacle", 12.0, 16.0, 11.0, "metal", "usb b printer"),
                                       ("RJ45 jack with magnetics", 16.0, 21.3, 13.5, "metal", "rj45 ethernet"),
                                       ("RJ11 jack", 13.0, 16.0, 11.5, "white", "rj11 phone"),
                                       ("DC barrel jack 5.5 × 2.1 (DC-005)", 9.0, 14.0, 11.0, "black", "dc jack barrel power"),
                                       ("Audio jack 3.5 mm (PJ-320A)", 6.0, 12.0, 5.0, "black", "audio jack headphone"),
                                       ("microSD socket (push-push)", 14.0, 15.0, 1.8, "metal", "micro sd card socket"),
                                       ("SD card socket", 28.0, 29.0, 3.0, "metal", "sd card socket"),
                                       ("HDMI receptacle", 15.0, 11.5, 6.0, "metal", "hdmi"),
                                       ("SMA edge connector", 6.35, 6.35, 6.35, "gold", "sma rf antenna"),
                                       ("u.FL connector", 3.0, 3.0, 1.25, "gold", "ufl ipex rf"),
                                       ("XT30 connector (PCB)", 10.0, 5.2, 10.5, "yellow", "xt30 power"),
                                       ("XT60 connector (PCB)", 15.5, 8.0, 16.0, "yellow", "xt60 power battery"),
                                       ("XT90 connector", 21.0, 10.0, 20.0, "yellow", "xt90 power"),
                                       ("Deans T-plug", 15.0, 9.0, 15.0, "red", "deans t plug"),
                                       ("CAN/RS485 DB9 male", 30.8, 12.5, 12.0, "metal", "db9 serial d-sub"),
                                       ("Banana socket 4 mm", 12.0, 12.0, 30.0, "red", "banana socket test"),
                                       ("Aviation connector GX16-4", 19.0, 19.0, 30.0, "metal", "gx16 aviation"),
                                       ("Aviation connector GX12-4", 15.0, 15.0, 26.0, "metal", "gx12 aviation"),
                                       ("IEC C14 inlet", 27.0, 19.5, 22.0, "black", "iec mains inlet"),
                                       ("Wago 221-413 lever connector", 18.6, 13.1, 8.0, "grey", "wago lever"),
                                       ("Wago 221-415 lever connector", 30.0, 13.1, 8.0, "grey", "wago lever"),
                                       ("FFC/FPC connector 15-pin 1.0 mm", 20.0, 5.5, 2.5, "white", "ffc fpc ribbon"),
                                       ("FFC/FPC connector 22-pin 0.5 mm", 14.0, 5.5, 1.5, "white", "ffc fpc ribbon")):
        p = Part(name, "Connectors", "connectors", "", "typical", "PCB or panel", tags)
        p.box(L, W, H, (-L / 2, -W / 2, 0), color)
        out.append(p)
    return out


def passives():
    out = []
    for name, L, d, lead, color in (("Resistor 1/8 W axial", 3.3, 1.8, 0.45, "res"), ("Resistor 1/4 W axial", 6.3, 2.4, 0.6, "res"),
                                    ("Resistor 1/4 W metal film", 6.3, 2.4, 0.6, "res_blue"), ("Resistor 1/2 W axial", 9.0, 3.2, 0.6, "res"),
                                    ("Resistor 1 W axial", 11.0, 4.5, 0.8, "res_blue"), ("Resistor 2 W axial", 15.0, 5.0, 0.8, "res_blue"),
                                    ("Diode DO-41 (1N4007)", 5.2, 2.7, 0.8, "black"), ("Diode DO-35 (1N4148)", 3.8, 1.9, 0.5, "orange"),
                                    ("Diode DO-201AD (1N5408)", 9.5, 5.3, 1.2, "black")):
        p = Part(name, "Passives", "axial", "Axial part lying along X, leads straight.", "standard", "through-hole", "resistor diode axial")
        p.cyl(d, L, (-L / 2, 0, d / 2), "X", color, "Body")
        p.cyl(lead, 8, (-L / 2 - 8, 0, d / 2), "X", "tin", "LeadA")
        p.cyl(lead, 8, (L / 2, 0, d / 2), "X", "tin", "LeadB")
        out.append(p)
    p = Part("Cement resistor 5 W", "Passives", "axial", "Ceramic power resistor.", "typical", "through-hole", "resistor power cement")
    p.box(22, 10, 9, (-11, -5, 0), "white")
    out.append(p)
    for d, h in ((4, 5), (4, 7), (5, 5), (5, 11), (6.3, 5), (6.3, 7), (6.3, 11), (8, 11.5), (8, 12), (8, 16), (8, 20), (10, 12.5), (10, 16),
                 (10, 20), (10, 25), (12.5, 20), (12.5, 25), (13, 21), (16, 25), (16, 31.5), (18, 35.5), (18, 40), (22, 30), (22, 40),
                 (25, 40), (30, 50), (35, 50)):
        p = Part(f"Electrolytic capacitor radial Ø{d:g} × {h:g} mm", "Passives", "electrolytic", "Radial aluminium electrolytic.", "standard",
                 "through-hole", "capacitor electrolytic radial")
        p.cyl(d, h, (0, 0, 0), "Z", "cap_blue" if d < 16 else "cap_black", "Can")
        p.cyl(d * 0.8, 0.3, (0, 0, h), "Z", "metal", "Top")
        pitch = 1.5 if d <= 4 else 2.0 if d <= 5 else 2.5 if d <= 6.3 else 3.5 if d <= 8 else 5.0 if d <= 10 else 7.5
        p.leads(2, pitch, (-pitch / 2, 0, 0), d=0.5 if d < 10 else 0.8, length=4)
        out.append(p)
    for d, h in ((4, 5.4), (5, 5.4), (6.3, 5.4), (6.3, 7.7), (8, 6.5), (8, 10.5), (10, 10.5)):
        p = Part(f"Electrolytic capacitor SMD Ø{d:g} × {h:g} mm", "Passives", "electrolytic", "SMD aluminium electrolytic (V-chip).",
                 "standard", "SMD", "capacitor electrolytic smd")
        p.box(d + 0.3, d + 0.3, 0.6, (-(d + 0.3) / 2, -(d + 0.3) / 2, 0), "black", "Base")
        p.cyl(d, h - 0.6, (0, 0, 0.6), "Z", "metal", "Can")
        out.append(p)
    for code, L, W, H in (("0201", 0.6, 0.3, 0.3), ("0402", 1.0, 0.5, 0.35), ("0603", 1.6, 0.8, 0.45), ("0805", 2.0, 1.25, 0.5),
                          ("1206", 3.2, 1.6, 0.55), ("1210", 3.2, 2.5, 0.55), ("1812", 4.5, 3.2, 0.6), ("2010", 5.0, 2.5, 0.6), ("2512", 6.35, 3.2, 0.6)):
        for kind, color, hf in (("resistor", "black", 1.0), ("capacitor", "ceramic", 1.6)):
            p = Part(f"Chip {kind} {code}", "Passives", "chip", f"SMD {kind}, EIA {code} ({L} × {W} mm).", "standard", "SMD", f"smd chip {kind} {code}")
            p.box(L * 0.7, W, H * hf, (-L * 0.35, -W / 2, 0), color, "Body")
            e = p.box(L * 0.15, W, H * hf, (-L / 2, -W / 2, 0), "tin", "End")
            p.pattern(e, 2, (1, 0, 0), L * 0.85)
            out.append(p)
    for pitch, d in ((2.54, 4.0), (5.08, 5.0), (5.08, 7.5), (5.08, 10.0)):
        p = Part(f"Ceramic disc capacitor Ø{d:g} mm ({pitch} mm)", "Passives", "ceramic", "Ceramic disc.", "typical", "through-hole", "capacitor ceramic disc")
        p.cyl(d, 2.5, (0, -1.25, d / 2 + 1), "Y", "orange")
        p.leads(2, pitch, (-pitch / 2, 0, 1), d=0.5, length=4)
        out.append(p)
    for s, h in ((3, 1.5), (4, 2), (5, 3), (6, 3), (6, 5), (7, 3), (7, 5), (8, 4), (10, 4), (10, 5), (12, 6), (12, 8)):
        p = Part(f"Power inductor SMD {s} × {s} × {h} mm", "Passives", "inductors", "Shielded SMD power inductor.", "standard", "SMD",
                 "inductor smd shielded")
        p.box(s, s, h, (-s / 2, -s / 2, 0), "dark")
        out.append(p)
    for od, h in ((10, 5), (13, 7), (17, 8), (23, 10), (27, 12)):
        p = Part(f"Toroid inductor Ø{od} mm", "Passives", "inductors", "Wound toroid (drawn as a solid ring).", "typical", "through-hole", "toroid inductor")
        p.cyl(od, h, (0, 0, 0), "Z", "copper")
        p.hole(od * 0.45, h + 0.2, (0, 0, -0.1))
        out.append(p)
    for name, L, W, H, tags in (("Crystal HC-49/U", 11.0, 4.65, 13.5, "crystal hc49"), ("Crystal HC-49/S", 11.0, 4.65, 3.5, "crystal hc49s"),
                                ("Crystal SMD 3225", 3.2, 2.5, 0.8, "crystal smd"), ("Crystal SMD 5032", 5.0, 3.2, 1.2, "crystal smd"),
                                ("Crystal SMD 2016", 2.0, 1.6, 0.6, "crystal smd")):
        p = Part(name, "Passives", "crystals", "", "standard", "through-hole or SMD", tags)
        p.box(L, W, H, (-L / 2, -W / 2, 0), "metal")
        out.append(p)
    p = Part("Watch crystal 32.768 kHz (2 × 6 mm)", "Passives", "crystals", "Cylinder crystal.", "standard", "through-hole", "crystal 32khz rtc")
    p.cyl(2, 6, (0, 0, 1), "X", "metal")
    out.append(p)
    for name, d, h, tags in (("Buzzer 12 × 9.5 mm (active)", 12, 9.5, "buzzer active"), ("Buzzer 9 × 5.5 mm", 9, 5.5, "buzzer"),
                             ("Piezo disc 20 mm", 20, 0.3, "piezo"), ("Piezo disc 27 mm", 27, 0.3, "piezo"), ("Piezo disc 35 mm", 35, 0.3, "piezo"),
                             ("Speaker 20 mm", 20, 4.5, "speaker"), ("Speaker 28 mm", 28, 5.0, "speaker"), ("Speaker 36 mm", 36, 5.5, "speaker"),
                             ("Speaker 40 mm", 40, 6.0, "speaker"), ("Speaker 50 mm", 50, 18.0, "speaker"), ("Speaker 57 mm", 57, 20.0, "speaker"),
                             ("Speaker 66 mm", 66, 26.0, "speaker")):
        p = Part(name, "Audio", "audio", "", "typical", "adhesive or clamps", tags)
        p.cyl(d, h, (0, 0, 0), "Z", "black" if "Speaker" in name or "Buzzer" in name else "brass")
        out.append(p)
    return out


def leds():
    out = []
    for size, h, colors in ((3, 5.3, ("red", "green", "blue", "yellow", "white", "orange")),
                            (5, 8.6, ("red", "green", "blue", "yellow", "white", "orange", "clear RGB")),
                            (8, 12.0, ("red", "green", "blue", "white")), (10, 15.0, ("red", "green", "blue", "white"))):
        for c in colors:
            p = Part(f"LED {size} mm {c}", "LEDs", "through-hole LEDs", f"Round {size} mm LED, 2.54 mm leads.", "standard", "through-hole",
                     f"led {size}mm {c}")
            col = "led_" + c.split()[0] if c.split()[0] in ("red", "green", "blue", "yellow", "white", "orange") else "led_clear"
            p.cyl(size + 0.8, 1.0, (0, 0, 0), "Z", col, "Flange")
            p.cyl(size, h - 1.0 - size / 2, (0, 0, 1.0), "Z", col, "Body")
            p.cyl(size * 0.7, size / 2 * 0.8, (0, 0, h - size / 2), "Z", col, "Dome")
            p.leads(2 if "RGB" not in c else 4, 2.54 if "RGB" not in c else 1.27, (-1.27 if "RGB" not in c else -1.9, 0, 0), d=0.5, length=20)
            out.append(p)
    for code, L, W, H in (("0603", 1.6, 0.8, 0.6), ("0805", 2.0, 1.25, 0.8), ("1206", 3.2, 1.6, 1.1), ("3528", 3.5, 2.8, 1.9),
                          ("5050", 5.0, 5.0, 1.6), ("WS2812B 5050", 5.0, 5.0, 1.6), ("SK6812 mini 3535", 3.5, 3.5, 1.5), ("2835", 2.8, 3.5, 0.8)):
        p = Part(f"LED SMD {code}", "LEDs", "SMD LEDs", "", "standard", "SMD", "led smd " + code.lower())
        p.box(L, W, H * 0.6, (-L / 2, -W / 2, 0), "white", "Body")
        p.box(L * 0.7, W * 0.7, H * 0.4, (-L * 0.35, -W * 0.35, H * 0.6), "led_yellow", "Lens")
        out.append(p)
    return out


def packages():
    out = []
    for n in (4, 6, 8, 14, 16, 18, 20, 22, 24, 28, 40):
        for wide in ((False, True) if n in (24, 28, 40) else (False,)):
            row = 15.24 if wide else 7.62
            L = n / 2 * 2.54 - 0.4
            p = Part(f"DIP-{n}{' wide (600 mil)' if wide else ''}", "ICs and packages", "DIP",
                     f"Dual in-line, {n} pins, rows {row} mm apart.", "standard", "through-hole or socket", f"dip ic {n}")
            bw = row - 1.3
            p.box(L, bw, 3.3, (-L / 2, -bw / 2, 0.5), "black", "Body")
            p.box(0.5, 0.5, 3.5, (-L / 2 + 1.27 + 0.2 - 0.25, -row / 2 - 0.25, -3.0), "tin", "Leg")
            p.pattern("Leg", n // 2, (1, 0, 0), 2.54, 2, (0, 1, 0), row)
            out.append(p)
    for n, L, W, H, wide in ((8, 4.9, 3.9, 1.5, 6.0), (14, 8.65, 3.9, 1.5, 6.0), (16, 9.9, 3.9, 1.5, 6.0), (16, 10.3, 7.5, 2.4, 10.3),
                             (18, 11.55, 7.5, 2.4, 10.3), (20, 12.8, 7.5, 2.4, 10.3), (24, 15.4, 7.5, 2.4, 10.3), (28, 17.9, 7.5, 2.4, 10.3)):
        p = Part(f"SOIC-{n}{' wide' if W > 5 else ''}", "ICs and packages", "SOIC", f"Small-outline IC, {n} pins, 1.27 mm.", "standard", "SMD", "soic ic")
        p.box(L, W, H, (-L / 2, -W / 2, 0.1), "black")
        p.box(0.4, wide, 0.2, (-(n / 2 - 1) * 1.27 / 2 - 0.2, -wide / 2, 0), "tin", "Lead")
        p.pattern("Lead", n // 2, (1, 0, 0), 1.27)
        out.append(p)
    for n, L in ((8, 3.0), (14, 5.0), (16, 5.0), (20, 6.5), (24, 7.8), (28, 9.7), (38, 9.7), (48, 12.5)):
        p = Part(f"TSSOP-{n}", "ICs and packages", "TSSOP", f"Thin shrink small-outline, {n} pins, 0.65 mm.", "standard", "SMD", "tssop ic")
        p.box(L, 4.4 if n < 38 else 6.1, 1.1, (-L / 2, -(4.4 if n < 38 else 6.1) / 2, 0.05), "black")
        out.append(p)
    for n, s in ((8, 3.0), (10, 3.0), (16, 3.0), (20, 4.0), (24, 4.0), (28, 5.0), (32, 5.0), (40, 6.0), (48, 7.0), (56, 7.0), (64, 9.0)):
        p = Part(f"QFN-{n} {s:g} × {s:g} mm", "ICs and packages", "QFN", f"Quad flat no-lead, {n} pads.", "standard", "SMD", "qfn ic")
        p.box(s, s, 0.85, (-s / 2, -s / 2, 0), "black")
        out.append(p)
    for n, s in ((32, 7), (44, 10), (48, 7), (64, 10), (80, 12), (100, 14), (144, 20), (176, 24)):
        p = Part(f"LQFP-{n} {s} × {s} mm", "ICs and packages", "QFP", f"Low-profile quad flat package, {n} leads.", "standard", "SMD", "lqfp tqfp ic stm32")
        p.box(s, s, 1.4, (-s / 2, -s / 2, 0.1), "black", "Body")
        p.box(s + 2.0, s + 2.0, 0.15, (-(s + 2) / 2, -(s + 2) / 2, 0), "tin", "Leads")
        out.append(p)
    for name, L, W, H, tab, tags in (("TO-92", 4.8, 3.8, 4.8, 0, "to92 transistor"), ("TO-126", 7.8, 2.7, 11.0, 0, "to126"),
                                     ("TO-220", 10.0, 4.5, 9.0, 6.5, "to220 transistor regulator mosfet"),
                                     ("TO-220F (isolated)", 10.0, 4.7, 15.8, 0, "to220f"), ("TO-247", 15.9, 5.0, 20.8, 0, "to247 igbt mosfet"),
                                     ("TO-3P", 15.6, 4.8, 20.0, 0, "to3p")):
        p = Part(f"{name} package", "ICs and packages", "power packages", "Standing through-hole package, leads 2.54 mm (5.45 mm for TO-247/3P).",
                 "standard", "through-hole", tags)
        if name == "TO-92":
            p.cyl(4.8, 4.8, (0, 0, 2), "Z", "black")
            p.cut(4.8, 1.1, 5, (-2.4, 1.3, 1.9))
        else:
            p.box(L, W, H, (-L / 2, -W / 2, 3.0), "black", "Body")
        if tab:
            p.box(L, 1.3, tab, (-L / 2, W / 2 - 1.3, 3.0 + H), "tin", "Tab")
            p.hole(3.7, 1.5, (0, W / 2 - 1.4, 3.0 + H + tab - 2.8), "Y")
        pitch = 5.45 if name in ("TO-247", "TO-3P") else 2.54
        p.box(0.8, 0.5, 6, (-pitch - 0.4, -0.25, -3), "tin", "Lead")
        p.pattern("Lead", 3 if name != "TO-126" else 3, (1, 0, 0), pitch)
        out.append(p)
    for name, L, W, H in (("SOT-23", 2.9, 1.3, 1.1), ("SOT-23-5", 2.9, 1.6, 1.1), ("SOT-23-6", 2.9, 1.6, 1.1), ("SOT-89", 4.5, 2.5, 1.5),
                          ("SOT-223", 6.5, 3.5, 1.6), ("SC-70", 2.0, 1.25, 0.9), ("TO-252 (DPAK)", 6.6, 6.1, 2.3), ("TO-263 (D2PAK)", 10.2, 9.0, 4.5),
                          ("SOD-123", 2.7, 1.6, 1.1), ("SOD-323", 1.7, 1.25, 0.9), ("SMA (DO-214AC)", 4.3, 2.6, 2.1), ("SMB (DO-214AA)", 4.3, 3.6, 2.2),
                          ("SMC (DO-214AB)", 6.9, 5.9, 2.2), ("PowerPAK SO-8", 5.15, 6.15, 1.04), ("BGA 10 × 10 mm", 10.0, 10.0, 1.2)):
        p = Part(f"{name} package", "ICs and packages", "small packages", "", "standard", "SMD", name.lower())
        p.box(L, W, H, (-L / 2, -W / 2, 0), "black")
        out.append(p)
    return out


def switches():
    out = []
    for h in (4.3, 5.0, 6.0, 7.0, 8.0, 9.5, 11.0, 13.0, 15.0, 17.0):
        p = Part(f"Tactile switch 6 × 6 × {h:g} mm", "Switches and controls", "tactile switches", "4-pin through-hole push button.",
                 "standard", "through-hole", "tactile switch push button")
        p.box(6, 6, 3.5, (-3, -3, 0), "black", "Base")
        p.box(6, 6, 0.3, (-3, -3, 3.5), "metal", "Cover")
        p.cyl(3.5, h - 3.8, (0, 0, 3.8), "Z", "black", "Plunger")
        out.append(p)
    for h in (7.3, 8.0, 10.0, 12.0, 13.0, 15.0):
        p = Part(f"Tactile switch 12 × 12 × {h:g} mm", "Switches and controls", "tactile switches", "12 mm push button.", "standard", "through-hole",
                 "tactile switch 12mm")
        p.box(12, 12, 4, (-6, -6, 0), "black", "Base")
        p.box(12, 12, 0.3, (-6, -6, 4), "metal")
        p.box(6.5, 6.5, h - 4.3, (-3.25, -3.25, 4.3), "black", "Plunger")
        out.append(p)
    for name, L, W, H, tags in (("Tactile switch 3 × 6 mm SMD", 6.0, 3.5, 2.5, "tactile smd"), ("Tactile switch 4 × 4 mm SMD", 4.0, 4.0, 1.5, "tactile smd"),
                                ("Slide switch SS12D00", 8.6, 3.6, 3.5, "slide switch"), ("Slide switch SK12D07", 8.6, 4.0, 4.5, "slide switch"),
                                ("DIP switch 4 positions", 10.2, 9.9, 5.0, "dip switch"), ("DIP switch 8 positions", 20.3, 9.9, 5.0, "dip switch")):
        p = Part(name, "Switches and controls", "switches", "", "standard", "PCB", tags)
        p.box(L, W, H, (-L / 2, -W / 2, 0), "black" if "DIP" not in name else "red")
        out.append(p)
    for name, L, W, D, tags in (("Rocker switch KCD1 (21 × 15 mm)", 21.0, 15.0, 22.0, "rocker kcd1"),
                                ("Rocker switch KCD3 (31 × 25 mm)", 31.0, 25.0, 30.0, "rocker kcd3"),
                                ("Rocker switch round 20 mm", 23.0, 23.0, 20.0, "rocker round")):
        p = Part(name, "Switches and controls", "panel switches", "Snap-in rocker; face at z = 0, body behind.", "typical", "panel cut-out", tags)
        p.box(L, W, 2.0, (-L / 2, -W / 2, 0), "black", "Bezel")
        p.box(L - 4, W - 4, D, (-(L - 4) / 2, -(W - 4) / 2, -D), "black", "Body")
        out.append(p)
    for name, thread, body, lever in (("Toggle switch MTS-101", 6.0, 13.0, 18.0), ("Toggle switch MTS-102", 6.0, 13.0, 18.0),
                                      ("Toggle switch MTS-201 (DPDT)", 6.0, 13.0, 18.0), ("Mini toggle switch 3 A", 6.0, 8.0, 10.0)):
        p = Part(name, "Switches and controls", "panel switches", "Panel toggle, M6 bush; panel face at z = 0.", "typical", "Ø6.2 mm panel hole",
                 "toggle switch")
        p.box(body, 8.0, 10.0, (-body / 2, -4, -10), "metal", "Body")
        p.cyl(thread, 9.0, (0, 0, 0), "Z", "metal", "Bush")
        p.cyl(3.0, lever, (0, 0, 9.0), "Z", "metal", "Lever")
        out.append(p)
    for d in (12, 16, 19, 22, 25):
        p = Part(f"Metal push button {d} mm", "Switches and controls", "panel switches", "Stainless anti-vandal push button; panel face z = 0.",
                 "typical", f"Ø{d} mm panel hole", "push button metal panel")
        p.cyl(d + 2, 2, (0, 0, 0), "Z", "metal", "Head")
        p.cyl(d, d * 1.3, (0, 0, -d * 1.3), "Z", "metal", "Body")
        out.append(p)
    for name, lever in (("Micro limit switch KW11-3Z (no lever)", 0), ("Micro limit switch KW11-3Z (lever)", 15), ("Micro limit switch KW11-3Z (roller lever)", 17)):
        p = Part(name, "Switches and controls", "limit switches", "Snap-action switch 20 × 10 × 6.4 mm, holes 9.5 mm apart.", "standard",
                 "2 × M2.5, 9.5 mm", "limit switch endstop microswitch")
        p.box(20, 6.4, 10, (-10, -3.2, 0), "black", "Body")
        p.hole(2.5, 6.6, (-4.75, -3.3, 2.9), "Y")
        p.hole(2.5, 6.6, (4.75, -3.3, 2.9), "Y")
        if lever:
            p.box(lever + 5, 4, 0.4, (-10, -2, 10.5), "metal", "Lever")
        out.append(p)
    p = Part("Optical endstop (TCST2103 board)", "Switches and controls", "limit switches", "Slotted optical endstop.", "typical", "2 × M3", "optical endstop")
    p.box(33, 10.5, 1.6, (-16.5, -5.25, 0), "pcb_red")
    p.box(12, 6, 11, (-6, -3, 1.6), "black")
    out.append(p)
    for name, body, shaft_d, lens in (("Potentiometer 9 mm (RV09)", 9.5, 6.0, (12, 15, 20)), ("Potentiometer 16 mm (RV16)", 16.0, 6.0, (15, 20, 25, 30)),
                                      ("Potentiometer 24 mm (RV24)", 24.0, 6.0, (20, 25))):
        for sl in lens:
            p = Part(f"{name} shaft {sl} mm", "Switches and controls", "potentiometers", "Rotary pot, M7 bush; front at z = 0.", "typical",
                     "Ø7.5 mm panel hole", "potentiometer pot rotary")
            p.cyl(body, 7, (0, 0, -7), "Z", "metal" if body > 10 else "black", "Body")
            p.cyl(7, 7, (0, 0, 0), "Z", "metal", "Bush")
            p.cyl(shaft_d, sl - 7, (0, 0, 7), "Z", "metal", "Shaft")
            out.append(p)
    for travel, L in ((30, 45.0), (45, 60.0), (60, 75.0), (75, 88.0)):
        p = Part(f"Slide potentiometer {travel} mm travel", "Switches and controls", "potentiometers", "Linear fader.", "typical", "2 × M2.5",
                 "slide pot fader")
        p.box(L, 9, 6.5, (-L / 2, -4.5, 0), "metal")
        p.box(4, 1.2, 15, (-2, -0.6, 6.5), "metal")
        out.append(p)
    for name, L, W, H in (("Trimmer 3296W", 9.5, 4.8, 10.0), ("Trimmer RM065", 6.5, 6.5, 4.5), ("Trimmer 3362P", 7.0, 4.5, 7.0)):
        p = Part(name, "Switches and controls", "potentiometers", "Trimmer potentiometer.", "standard", "through-hole", "trimmer pot")
        p.box(L, W, H, (-L / 2, -W / 2, 0), "blue")
        out.append(p)
    for name, d in (("Knob 15 mm (6 mm D shaft)", 15), ("Knob 20 mm (6 mm D shaft)", 20), ("Knob 25 mm (6 mm D shaft)", 25), ("Knob 30 mm aluminium", 30)):
        p = Part(name, "Switches and controls", "knobs", "", "typical", "set screw", "knob")
        p.cyl(d, d * 0.6, (0, 0, 0), "Z", "black" if "alu" not in name else "alu")
        p.hole(6, d * 0.45, (0, 0, -0.1))
        out.append(p)
    return out
