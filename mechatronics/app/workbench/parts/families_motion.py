"""Motors, servos, fans, bearings, standoffs and batteries.

NEMA stepper frames follow NEMA ICS 16 (frame, bolt circle, pilot, shaft); body lengths are the
common catalogue lengths. Bearings follow ISO 15 boundary dimensions. Fans follow the usual frame
sizes and hole spacings. Servos, DC and BLDC motors are typical sizes of those parts.
"""
from .build import Part

# frame: (square mm, hole spacing mm, hole d mm (tapped size as a pilot), pilot Ø, pilot h, shaft Ø, shaft length, lengths)
NEMA = {
    8: (20.3, 16.0, 1.6, 15.0, 1.5, 4.0, 10.0, (30, 38)),
    11: (28.2, 23.0, 2.1, 22.0, 1.5, 5.0, 20.0, (32, 45, 51)),
    14: (35.2, 26.0, 2.5, 22.0, 2.0, 5.0, 24.0, (28, 34, 42, 52)),
    17: (42.3, 31.0, 2.5, 22.0, 2.0, 5.0, 24.0, (20, 23, 34, 40, 48, 60)),
    23: (56.4, 47.14, 5.1, 38.1, 1.6, 6.35, 21.0, (41, 56, 76, 100, 112)),
    34: (86.0, 69.6, 6.5, 73.0, 1.6, 14.0, 32.0, (66, 80, 98, 114, 156)),
}


def steppers():
    out = []
    for frame, (sq, hs, hd, pd, ph, sd, sl, lengths) in NEMA.items():
        for L in lengths:
            p = Part(f"NEMA {frame} stepper {L} mm", "Motors", "steppers",
                     f"Hybrid stepper, NEMA {frame} frame ({sq} mm), body {L} mm, Ø{sd} mm shaft.", "standard",
                     f"4 × holes on {hs} mm square, pilot Ø{pd} mm", f"nema{frame} stepper motor")
            cap = min(8.0, L * 0.2)
            p.box(sq, sq, cap, (-sq / 2, -sq / 2, -cap), "black", "Front")
            p.box(sq - 0.6, sq - 0.6, L - 2 * cap, (-(sq - 0.6) / 2, -(sq - 0.6) / 2, -L + cap), "steel", "Stack")
            p.box(sq, sq, cap, (-sq / 2, -sq / 2, -L), "black", "Rear")
            for sx in (-1, 1):
                for sy in (-1, 1):
                    p.hole(hd, 4.5, (sx * hs / 2, sy * hs / 2, -4.5))
            p.cyl(pd, ph, (0, 0, 0), "Z", "alu", "Pilot")
            p.cyl(sd, sl, (0, 0, ph), "Z", "steel", "Shaft")
            p.box(7.5, 6, 5.5, (sq / 2 - 0.5, -3, -L + 2), "white", "Connector")
            out.append(p)
    p = Part("28BYJ-48 geared stepper", "Motors", "steppers", "5 V unipolar geared stepper, flatted 5 mm shaft.", "datasheet",
             "2 × Ø4.2 mm tabs, 35 mm", "28byj-48 stepper geared")
    p.cyl(28.0, 19.0, (0, 0, -19), "Z", "metal", "Can")
    p.box(42, 7, 0.8, (-21, -3.5, -0.8), "metal", "Tabs")
    p.hole(4.2, 1, (-17.5, 0, -0.9))
    p.hole(4.2, 1, (17.5, 0, -0.9))
    p.cyl(9.0, 1.5, (0, -8, 0), "Z", "metal")
    p.cyl(5.0, 10, (0, -8, 1.5), "Z", "metal", "Shaft")
    p.box(15, 17, 16, (-7.5, 12, -17), "blue", "Cover")
    out.append(p)
    return out


def servos():
    out = []
    # name: body L, W, H(below tabs), tab span, tab z (from bottom), top h, spline Ø, spline offset from end
    for name, L, W, H, tab, tz, top, spline, off, tags in (
            ("SG90 micro servo", 22.8, 12.2, 22.7, 32.3, 15.9, 4.2, 4.8, 6.1, "sg90 micro servo 9g"),
            ("MG90S micro servo", 22.8, 12.2, 22.7, 32.3, 15.9, 4.2, 4.8, 6.1, "mg90s metal gear"),
            ("MG996R standard servo", 40.7, 19.7, 37.2, 54.5, 26.6, 5.7, 5.8, 10.0, "mg996r standard servo"),
            ("DS3218 20 kg servo", 40.0, 20.0, 37.0, 54.5, 26.5, 3.5, 5.9, 10.0, "ds3218 high torque servo"),
            ("Futaba S3003 servo", 40.4, 19.8, 36.1, 54.0, 26.0, 4.0, 5.8, 10.0, "futaba standard servo"),
            ("ES08MA mini servo", 23.0, 11.5, 24.0, 32.5, 16.0, 3.5, 4.0, 6.0, "mini servo"),
            ("Feetech STS3215 bus servo", 45.2, 24.7, 35.0, 45.2, 0.0, 0.0, 6.0, 11.5, "feetech bus servo smart"),
            ("Dynamixel XL430-W250", 28.5, 34.0, 46.5, 28.5, 0.0, 0.0, 6.0, 11.0, "dynamixel robotis smart servo")):
        p = Part(name, "Motors", "servos", "Hobby/robot servo; output spline on top.", "typical",
                 f"2 tabs, {tab} mm span" if tab > L else "threaded inserts in the case", tags)
        p.box(L, W, H, (-off, -W / 2, 0), "blue" if "SG90" in name else "black", "Case")
        if tab > L:
            p.box(tab, W, 2.5, (-off - (tab - L) / 2, -W / 2, tz), "blue" if "SG90" in name else "black", "Tabs")
        if top:
            p.cyl(min(W, 12.0), top, (0, 0, H), "Z", "blue" if "SG90" in name else "black", "Top")
        p.cyl(spline, 3.0, (0, 0, H + top), "Z", "white" if "SG90" in name else "brass", "Spline")
        out.append(p)
    return out


def dc_motors():
    out = []
    for name, d, flat, L, shaft, sl, tags in (("130 DC motor", 20.0, 15.0, 25.0, 2.0, 8.0, "130 dc hobby motor"),
                                              ("280 DC motor", 24.0, 18.0, 30.0, 2.0, 10.0, "280 dc motor"),
                                              ("370 DC motor", 24.4, 18.0, 30.5, 2.3, 10.0, "370 dc motor"),
                                              ("385 DC motor", 27.7, 22.4, 38.0, 2.3, 12.0, "385 dc motor"),
                                              ("540 DC motor", 36.0, 36.0, 50.0, 3.17, 15.0, "540 rc motor"),
                                              ("550 DC motor", 36.0, 36.0, 57.0, 3.17, 15.0, "550 dc motor"),
                                              ("775 DC motor", 42.0, 42.0, 66.7, 5.0, 17.0, "775 dc motor high power"),
                                              ("Coreless 8520 motor", 8.5, 8.5, 20.0, 0.8, 5.0, "coreless drone motor"),
                                              ("Coreless 720 motor", 7.0, 7.0, 20.0, 0.8, 5.0, "coreless")):
        p = Part(name, "Motors", "dc motors", "Brushed DC can motor; face at z = 0.", "typical", "2 × M2–M3 holes in the face", tags)
        p.cyl(d, L, (0, 0, -L), "Z", "metal", "Can")
        if flat < d:
            p.cut(d, (d - flat) / 2 + 0.01, L + 1, (-d / 2, flat / 2, -L - 0.5))
            p.cut(d, (d - flat) / 2 + 0.01, L + 1, (-d / 2, -d / 2 - 0.01, -L - 0.5))
        p.cyl(d * 0.3, 1.6, (0, 0, 0), "Z", "metal", "Boss")
        p.cyl(shaft, sl, (0, 0, 1.6), "Z", "steel", "Shaft")
        out.append(p)
    for ratio_len, ratio in ((9.0, "1:30"), (9.0, "1:100"), (11.0, "1:298")):
        p = Part(f"N20 gear motor {ratio}", "Motors", "dc motors", "N20 micro metal gearmotor, 3 mm D shaft.", "typical",
                 "2 × M1.6 in gearbox face", "n20 gearmotor micro metal")
        p.box(12, 10, ratio_len, (-6, -5, -ratio_len), "brass", "Gearbox")
        p.cyl(12, 15, (0, 0, -ratio_len - 15), "Z", "metal", "Motor")
        p.cut(12, 1.01, 16, (-6, 5, -ratio_len - 15.5))
        p.cut(12, 1.01, 16, (-6, -6.01, -ratio_len - 15.5))
        p.cyl(3, 10, (0, 0, 0), "Z", "steel", "Shaft")
        out.append(p)
    for name, d, gl, ml, sd, tags in (("JGA25-370 gear motor", 25.0, 21.0, 31.0, 4.0, "jga25 gearmotor"),
                                      ("JGB37-520 gear motor", 37.0, 26.0, 33.0, 6.0, "jgb37 gearmotor"),
                                      ("JGB37-520 gear motor with encoder", 37.0, 26.0, 51.0, 6.0, "jgb37 encoder gearmotor"),
                                      ("JGA25-370 gear motor with encoder", 25.0, 21.0, 46.0, 4.0, "jga25 encoder")):
        p = Part(name, "Motors", "dc motors", "Spur gearmotor, D shaft.", "typical", "M3 holes in gearbox face", tags)
        p.cyl(d, gl, (0, 0, -gl), "Z", "metal", "Gearbox")
        p.cyl(d - 0.5, ml, (0, 0, -gl - ml), "Z", "steel", "Motor")
        p.cyl(sd, 12, (d * 0.18, 0, 0), "Z", "steel", "Shaft")
        out.append(p)
    p = Part("TT gear motor (yellow)", "Motors", "dc motors", "Robot-car TT motor, double D output.", "typical", "2 × M3 through holes",
             "tt motor robot car yellow")
    p.box(64.0, 22.5, 18.8, (-11, -11.25, -9.4), "yellow", "Gearbox")
    p.cyl(5.4, 37, (0, -18.5, 0), "Y", "white", "Shaft")
    out.append(p)
    # brushless outrunners: stator WWHH → bell Ø ≈ WW + 7, height ≈ HH + 12
    for code in ("1104", "1404", "1806", "2204", "2205", "2207", "2212", "2216", "2306", "2804", "2806", "3508", "4108", "4114", "5010", "5208", "6215"):
        ww, hh = int(code[:2]), int(code[2:])
        bell, h = ww + 7.0, hh + 12.0
        p = Part(f"BLDC outrunner {code}", "Motors", "brushless", f"Outrunner, {ww} mm stator × {hh} mm; mount below, bell turns.",
                 "typical", "4 × M2–M4 on the base cross", "bldc brushless outrunner drone gimbal")
        p.cyl(bell * 0.85, 3.0, (0, 0, 0), "Z", "alu", "Base")
        p.cyl(bell, h - 3.0, (0, 0, 3.0), "Z", "dark", "Bell")
        p.cyl(5 if ww >= 22 else 3, 10, (0, 0, h), "Z", "steel", "Shaft")
        out.append(p)
    return out


FANS = {25: 20.0, 30: 24.0, 40: 32.0, 50: 40.0, 60: 50.0, 70: 61.5, 80: 71.5, 92: 82.5, 120: 105.0, 140: 124.5}
FAN_T = {25: (7, 10), 30: (7, 10), 40: (10, 20, 28), 50: (10, 15), 60: (10, 15, 25), 70: (15, 25), 80: (15, 25, 38),
         92: (15, 25, 38), 120: (15, 25, 38), 140: (25,)}


def fans():
    out = []
    for s, hs in FANS.items():
        for t in FAN_T[s]:
            hd = 2.6 if s <= 40 else (3.4 if s <= 70 else 4.4)
            p = Part(f"Fan {s} × {s} × {t} mm", "Cooling", "fans", "Axial fan; frame holes go right through.", "standard",
                     f"4 × Ø{hd} mm on {hs} mm square", "fan cooling axial")
            p.box(s, s, t, (-s / 2, -s / 2, 0), "black", "Frame")
            p.hole(s * 0.94, t + 0.2, (0, 0, -0.1))
            for sx in (-1, 1):
                for sy in (-1, 1):
                    p.hole(hd, t + 0.2, (sx * hs / 2, sy * hs / 2, -0.1))
            p.cyl(s * 0.38, t * 0.9, (0, 0, t * 0.05), "Z", "dark", "Hub")
            out.append(p)
    for name, L, W, H, tags in (("Heatsink 20 × 20 × 6 mm", 20, 20, 6, "heatsink"), ("Heatsink 40 × 40 × 11 mm", 40, 40, 11, "heatsink"),
                                ("Heatsink 40 × 40 × 20 mm", 40, 40, 20, "heatsink"), ("Heatsink 9 × 9 × 5 mm (driver)", 9, 9, 5, "heatsink stepper driver"),
                                ("TO-220 heatsink 21 × 15 × 10 mm", 21, 15, 10, "heatsink to220"), ("Heatsink 100 × 60 × 25 mm", 100, 60, 25, "heatsink large")):
        p = Part(name, "Cooling", "heatsinks", "Extruded aluminium fin heatsink.", "typical", "thermal pad or screws", tags)
        p.box(L, W, H * 0.25, (-L / 2, -W / 2, 0), "alu", "Base")
        fins = max(3, int(L / 2.5))
        p.box(1.0, W, H * 0.75, (-L / 2, -W / 2, H * 0.25), "alu", "Fin")
        p.pattern("Fin", fins, (1, 0, 0), (L - 1) / (fins - 1))
        out.append(p)
    p = Part("Peltier TEC1-12706", "Cooling", "peltier", "40 × 40 mm thermoelectric module.", "datasheet", "clamped", "peltier tec thermoelectric")
    p.box(40, 40, 3.8, (-20, -20, 0), "white")
    out.append(p)
    return out


# ISO 15 deep-groove ball bearings: (bore, OD, width)
BEARINGS = {
    "681": (1, 3, 1), "682": (2, 5, 1.5), "683": (3, 7, 2), "684": (4, 9, 2.5), "685": (5, 11, 3), "686": (6, 13, 3.5), "688": (8, 16, 4),
    "603": (3, 9, 5), "604": (4, 12, 4), "605": (5, 14, 5), "606": (6, 17, 6), "607": (7, 19, 6), "608": (8, 22, 7), "609": (9, 24, 7),
    "623": (3, 10, 4), "624": (4, 13, 5), "625": (5, 16, 5), "626": (6, 19, 6), "627": (7, 22, 7), "628": (8, 24, 8), "629": (9, 26, 8),
    "6000": (10, 26, 8), "6001": (12, 28, 8), "6002": (15, 32, 9), "6003": (17, 35, 10), "6004": (20, 42, 12), "6005": (25, 47, 12),
    "6200": (10, 30, 9), "6201": (12, 32, 10), "6202": (15, 35, 11), "6203": (17, 40, 12), "6204": (20, 47, 14), "6205": (25, 52, 15),
    "6800": (10, 19, 5), "6801": (12, 21, 5), "6802": (15, 24, 5), "6803": (17, 26, 5), "6804": (20, 32, 7), "6805": (25, 37, 7),
    "6806": (30, 42, 7), "6807": (35, 47, 7), "6808": (40, 52, 7), "6810": (50, 65, 7),
    "MR63": (3, 6, 2.5), "MR74": (4, 7, 2.5), "MR84": (4, 8, 3), "MR85": (5, 8, 2.5), "MR95": (5, 9, 3), "MR105": (5, 10, 4),
    "MR115": (5, 11, 4), "MR106": (6, 10, 3), "MR126": (6, 12, 4), "MR117": (7, 11, 3), "MR128": (8, 12, 3.5), "MR148": (8, 14, 4),
}
# linear ball bushings (shaft, OD, length)
LINEAR = {"LM3UU": (3, 7, 10), "LM4UU": (4, 8, 12), "LM5UU": (5, 10, 15), "LM6UU": (6, 12, 19), "LM8UU": (8, 15, 24),
          "LM10UU": (10, 19, 29), "LM12UU": (12, 21, 30), "LM16UU": (16, 28, 37), "LM20UU": (20, 32, 42),
          "LM8LUU": (8, 15, 45), "LM10LUU": (10, 19, 55), "LM12LUU": (12, 21, 57)}


def bearings():
    out = []
    for code, (d, D, B) in BEARINGS.items():
        p = Part(f"Ball bearing {code} ({d} × {D} × {B} mm)", "Bearings and mounting", "bearings",
                 f"Deep-groove ball bearing, bore {d} mm, OD {D} mm, width {B} mm (2RS/ZZ).", "standard", f"press fit Ø{D} mm housing",
                 f"bearing {code}")
        ring = (D - d) / 4
        p.cyl(D, B, (0, 0, 0), "Z", "steel", "Outer")
        p.hole(D - 2 * ring * 0.8, B + 0.2, (0, 0, -0.1))
        p.cyl(D - 2 * ring * 0.8, B * 0.9, (0, 0, B * 0.05), "Z", "black", "Seal")
        p.hole(d + 2 * ring * 0.8, B + 0.2, (0, 0, -0.1))
        p.cyl(d + 2 * ring * 0.8, B, (0, 0, 0), "Z", "steel", "Inner")
        p.hole(d, B + 0.2, (0, 0, -0.1))
        out.append(p)
    for code, (d, D, L) in LINEAR.items():
        p = Part(f"Linear bearing {code} ({d} mm shaft)", "Bearings and mounting", "linear bearings",
                 f"Linear ball bushing for a {d} mm shaft, OD {D} mm, length {L} mm.", "standard", f"Ø{D} mm housing", f"linear bearing {code}")
        p.cyl(D, L, (0, 0, 0), "Z", "steel", "Shell")
        p.hole(d, L + 0.2, (0, 0, -0.1))
        out.append(p)
    for d in (3, 4, 5, 6, 8, 10, 12):
        for L in (100, 200, 300, 400, 500):
            p = Part(f"Linear rod Ø{d} × {L} mm", "Bearings and mounting", "rods", "Hardened chrome rod (h6).", "standard", "rod clamps", "linear rod shaft smooth")
            p.cyl(d, L, (0, 0, 0), "X", "metal")
            out.append(p)
    # brass hex standoffs (drawn round, across-flats Ø)
    for m, af in ((2, 3.5), (2.5, 4.5), (3, 5.0)):
        for L in (3, 4, 5, 6, 8, 10, 12, 15, 16, 20, 25, 30, 35, 40):
            p = Part(f"Standoff M{m:g} × {L} mm (female-female)", "Bearings and mounting", "standoffs",
                     f"Brass hex standoff, {af} mm across flats.", "standard", f"M{m:g} screws both ends", "standoff spacer pcb")
            p.cyl(af * 1.1, L, (0, 0, 0), "Z", "brass")
            p.hole(m * 0.85, L + 0.2, (0, 0, -0.1))
            out.append(p)
    return out


def batteries():
    out = []
    for name, d, L, color, tags in (("18650 Li-ion cell", 18.4, 65.2, "cell_blue", "18650 lithium battery"),
                                    ("21700 Li-ion cell", 21.2, 70.2, "cell_green", "21700 lithium"),
                                    ("26650 Li-ion cell", 26.2, 65.4, "cell_green", "26650 lithium"),
                                    ("14500 Li-ion cell (AA size)", 14.5, 50.5, "cell_red", "14500"),
                                    ("AA battery", 14.5, 50.5, "black", "aa battery"), ("AAA battery", 10.5, 44.5, "black", "aaa battery"),
                                    ("C battery", 26.2, 50.0, "black", "c battery"), ("D battery", 34.2, 61.5, "black", "d battery"),
                                    ("CR123A cell", 17.0, 34.5, "black", "cr123a")):
        p = Part(name, "Batteries", "cells", "Cylindrical cell lying along X.", "standard", "holder", tags)
        p.cyl(d, L - 1.0, (0, 0, d / 2), "X", color, "Cell")
        p.cyl(d * 0.35, 1.0, (L - 1.0, 0, d / 2), "X", "metal", "Cap")
        out.append(p)
    for code, (d, t) in {"CR2032": (20.0, 3.2), "CR2025": (20.0, 2.5), "CR2016": (20.0, 1.6), "CR1220": (12.5, 2.0), "LR44": (11.6, 5.4)}.items():
        p = Part(f"{code} coin cell", "Batteries", "coin cells", "Lithium coin cell.", "standard", "holder", f"coin cell {code.lower()}")
        p.cyl(d, t, (0, 0, 0), "Z", "metal")
        out.append(p)
    p = Part("9 V battery (PP3)", "Batteries", "cells", "PP3 block.", "standard", "clip", "9v battery pp3")
    p.box(26.5, 17.5, 46.5, (-13.25, -8.75, 0), "black")
    p.cyl(6, 2.5, (-6.35, 0, 46.5), "Z", "metal")
    p.cyl(8, 2.5, (6.35, 0, 46.5), "Z", "metal")
    out.append(p)
    # LiPo pouch cells named TTWWLL (thickness 0.1 mm × 10, width mm, length mm)
    for code in ("401030", "402030", "502030", "502535", "503035", "503450", "603040", "603450", "604050", "605060",
                 "702535", "703048", "803040", "803450", "804050", "902030", "903052", "103450", "104050", "105080", "906090", "1260100"):
        t = int(code[:-4]) / 10.0
        w, L = int(code[-4:-2]), int(code[-2:])
        if code == "1260100":
            t, w, L = 12.0, 60, 100
        p = Part(f"LiPo pouch cell {code} ({t:g} × {w} × {L} mm)", "Batteries", "lipo pouch", "1S LiPo pouch; size from its type code.",
                 "standard", "adhesive pad", "lipo pouch battery 1s")
        p.box(L, w, t, (0, 0, 0), "lipo", "Cell")
        p.box(6, w * 0.8, t * 0.5, (L, w * 0.1, t * 0.25), "white", "PCM")
        out.append(p)
    for cells, cap, L, W, H in ((2, 1000, 70, 35, 15), (2, 2200, 105, 34, 18), (3, 1300, 72, 35, 26), (3, 2200, 105, 34, 26),
                                (3, 5000, 138, 46, 26), (4, 1500, 74, 37, 34), (4, 5000, 140, 47, 33), (6, 5000, 152, 49, 48)):
        p = Part(f"RC LiPo {cells}S {cap} mAh", "Batteries", "lipo packs", "RC LiPo pack (XT60 lead not modelled).", "typical",
                 "strap", "lipo pack rc drone")
        p.box(L, W, H, (0, 0, 0), "lipo")
        out.append(p)
    for n in (1, 2, 3, 4):
        p = Part(f"18650 holder {n} cell{'s' if n > 1 else ''}", "Batteries", "holders", "Side-by-side 18650 holder.", "typical",
                 "2 × M3 countersunk", "18650 holder")
        p.box(77.0, 21.0 * n, 18.5, (0, 0, 0), "black")
        out.append(p)
    for n in (2, 3, 4, 6, 8):
        p = Part(f"AA holder {n} cells", "Batteries", "holders", "AA holder with leads.", "typical", "screws", "aa holder")
        cols = n if n <= 4 else n // 2
        rows = 1 if n <= 4 else 2
        p.box(58.0, 15.0 * cols, 15.0 * rows, (0, 0, 0), "black")
        out.append(p)
    return out
