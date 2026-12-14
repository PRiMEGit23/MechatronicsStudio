"""Robotics and actuators: wheels and casters, servo horns and brackets, grippers and suction cups,
pneumatic cylinders, valves and fittings, linear actuators, solenoids, brushless outrunners and
gimbal motors, planetary gearboxes, encoders, slip rings and propellers.

Sizes are the common catalogue ones ("typical"): check the seller's drawing for a tight fit.
Wheels lie on the XY plane with their axle along Z; motors and gearboxes have the mounting face
at z = 0 and the shaft up.
"""
import math

from .build import Part

CAT = "Robotics and actuators"


def wheels():
    out = []
    for d, w, hub in ((43, 19, 3), (48, 22, 3), (65, 26, 5.3), (80, 30, 5), (100, 40, 6), (125, 45, 8)):
        name = "TT motor wheel 65 × 26" if d == 65 else f"Rubber wheel Ø{d} × {w}"
        p = Part(name, CAT, "Wheels", f"Robot wheel Ø{d} × {w} mm with a rubber tyre, axle bore {hub:g} mm.", "typical", f"bore {hub:g} mm",
                 "wheel robot rubber tyre car", pid=name.lower().replace(" ", "-").replace("×", "x"))
        p.ring(d, d * 0.7, w, (0, 0, 0), "black", "Tyre")
        p.ring(d * 0.7, hub, w * 0.8, (0, 0, w * 0.1), "yellow", "Rim")
        out.append(p)
    for d, n in ((38, 9), (48, 10), (58, 12), (60, 12), (100, 15), (127, 16)):
        p = Part(f"Omni wheel Ø{d}", CAT, "Wheels", f"Double-row omni wheel Ø{d} mm, {n} rollers per row.", "typical", "hub bore 6 mm",
                 "wheel omni omnidirectional holonomic", pid=f"omni-{d}")
        rw = d * 0.18
        p.ring(d * 0.75, 6, rw * 2.2, (0, 0, 0), "grey", "Hub")
        for row in range(2):
            r = p.cyl(rw, d * 0.22, (-d * 0.11, d * 0.5 - rw / 2, rw * (0.5 + row * 1.2)), "X", "black", f"Roller row {row + 1}")
            p.cmds.append({"command": "solid.pattern.circular", "params": {"bodies": [r], "axis": "Z", "count": n,
                                                                           "angle": 360}})
        out.append(p)
    for d in (48, 60, 80, 97, 100, 152):
        for hand in ("left", "right"):
            p = Part(f"Mecanum wheel Ø{d} ({hand})", CAT, "Wheels", f"Mecanum wheel Ø{d} mm, {hand}-hand rollers at 45°.", "typical", "hub bore 6 mm",
                     "wheel mecanum omnidirectional holonomic", pid=f"mecanum-{d}-{hand}")
            w = d * 0.42
            p.ring(d * 0.56, 6, w, (0, 0, 0), "grey", "Hub")
            # rollers at 45°, sized so they stay inside the wheel's Ø d and width w (real rollers are barrels)
            ln, sgn = w * 1.0, 1 if hand == "left" else -1
            ax = (0.7071 * sgn, 0.0, 0.7071)
            cx, cy, cz = 0.0, d * 0.36, w / 2
            r = p._name("Roller")
            p.cmds.append({"command": "solid.cylinder", "params": {"diameter": round(d * 0.18, 3), "height": round(ln, 3),
                                                                   "base": [round(cx - ax[0] * ln / 2, 3), cy, round(cz - ax[2] * ln / 2, 3)],
                                                                   "axis": [ax[0], ax[1], ax[2]], "body_name": r, "operation": "new"}})
            p._grow((-d / 2, -d / 2, 0), (d / 2, d / 2, w))
            p._color(r, "black")
            p.cmds.append({"command": "solid.pattern.circular", "params": {"bodies": [r], "axis": "Z", "count": 9 if d < 80 else 10, "angle": 360}})
            out.append(p)
    for name, ball, h in (("Ball caster 1/2 in", 12.7, 17), ("Ball caster 5/8 in", 15.9, 20), ("Ball caster 3/4 in", 19, 25), ("Ball caster 1 in", 25.4, 33)):
        p = Part(name, CAT, "Casters", f"Metal ball caster, Ø{ball} mm ball, {h} mm high.", "typical", "2 × M3", "caster ball robot pololu",
                 pid=name.lower().replace(" ", "-").replace("/", "-"))
        p.box(ball * 2.2, ball * 1.2, 2, (-ball * 1.1, -ball * 0.6, h - 2), "metal", "Plate")
        p.cyl(ball * 1.25, h - 2 - ball * 0.5, (0, 0, ball * 0.5), "Z", "black", "Housing")
        p.sphere(ball, (0, 0, ball / 2), "steel", "Ball")
        out.append(p)
    for d in (25, 38, 50, 75):
        p = Part(f"Swivel caster {d} mm", CAT, "Casters", f"Swivel plate caster, Ø{d} mm wheel.", "typical", "4 × M5 plate", "caster swivel wheel",
                 pid=f"swivel-caster-{d}")
        h = d * 1.35
        p.box(d * 0.9, d * 0.9, 2, (-d * 0.45, -d * 0.45, h - 2), "steel", "Plate")
        p.box(d * 0.5, d * 0.08, h * 0.6, (-d * 0.25, d * 0.2, d * 0.45), "steel", "Fork A")
        p.box(d * 0.5, d * 0.08, h * 0.6, (-d * 0.25, -d * 0.28, d * 0.45), "steel", "Fork B")
        p.cyl(d, d * 0.35, (0, -d * 0.175, d / 2), "Y", "black", "Wheel")
        out.append(p)
    return out


def servo_hardware():
    out = []
    for name, spline, L in (("Servo horn single arm (25T)", 25, 35), ("Servo horn double arm (25T)", 25, 40), ("Servo horn cross (25T)", 25, 36),
                            ("Servo disc horn Ø25 (25T)", 25, 25), ("Servo horn single arm (21T, SG90)", 21, 18),
                            ("Servo horn double arm (21T, SG90)", 21, 33), ("Aluminium servo disc horn Ø25", 25, 25)):
        p = Part(name, CAT, "Servo horns and brackets", f"{name}.", "typical", "", "servo horn arm disc spline", pid=name.lower().replace(" ", "-"))
        col = "alu" if "Aluminium" in name else "white"
        p.cyl(8 if spline == 25 else 6, 4, (0, 0, 0), "Z", col, "Hub")
        if "disc" in name.lower():
            p.cyl(L, 2, (0, 0, 2), "Z", col, "Disc")
        else:
            if "single" in name:
                p.box(L, 5, 1.8, (0, -2.5, 3), col, "Arm")
            else:
                p.box(L, 5, 1.8, (0, 0, 3.9), col, "Arm A", center=True)
                if "cross" in name:
                    p.box(5, L, 1.8, (0, 0, 3.9), col, "Arm B", center=True)
        out.append(p)
    for name, L, W, H in (("Servo U bracket (MG996R)", 57, 26, 40), ("Servo multi-function bracket (MG996R)", 56, 24, 45),
                          ("Servo L bracket (MG996R)", 50, 26, 35), ("Servo mount (SG90)", 32, 13, 15), ("Pan-tilt bracket (SG90)", 50, 40, 60),
                          ("Pan-tilt bracket (MG996R)", 80, 60, 100)):
        p = Part(name, CAT, "Servo horns and brackets", f"{name}, 2 mm aluminium.", "typical", "", "servo bracket mount pan tilt",
                 pid=name.lower().replace(" ", "-").replace("(", "").replace(")", ""))
        p.box(L, W, 2, (0, 0, 0), "alu", "Base")
        p.box(2, W, H, (0, 0, 0), "alu", "Side A")
        if "U " in name or "multi" in name or "Pan" in name:
            p.box(2, W, H, (L - 2, 0, 0), "alu", "Side B")
        out.append(p)
    return out


def grippers_pneumatics():
    out = []
    for name, L, W, H, stroke in (("Robot claw gripper (MG996R)", 108, 75, 30, 55), ("Parallel gripper (SG90)", 70, 40, 25, 25),
                                  ("Pneumatic parallel gripper MHZ2-16", 46, 26, 38, 6), ("Pneumatic parallel gripper MHZ2-20", 62, 32, 44, 10)):
        p = Part(name, CAT, "Grippers", f"{name}, opens about {stroke} mm.", "typical", "", "gripper claw robot end effector",
                 pid=name.lower().replace(" ", "-").replace("(", "").replace(")", ""))
        p.box(W, H, L * 0.45, (-W / 2, -H / 2, 0), "black" if "Pneumatic" not in name else "alu", "Body")
        p.box(W * 0.15, H * 0.8, L * 0.55, (-W / 2, -H * 0.4, L * 0.45), "alu", "Jaw A")
        p.box(W * 0.15, H * 0.8, L * 0.55, (W / 2 - W * 0.15, -H * 0.4, L * 0.45), "alu", "Jaw B")
        out.append(p)
    for d in (6, 10, 15, 20, 30, 40, 50):
        p = Part(f"Vacuum suction cup Ø{d}", CAT, "Grippers", f"Silicone suction cup Ø{d} mm with an M5 fitting.", "typical", "M5",
                 "suction cup vacuum gripper pick place", pid=f"suction-{d}")
        p.cone(d, d * 0.35, d * 0.35, (0, 0, 0), "white", "Cup")
        p.cyl(6, 10, (0, 0, d * 0.35), "Z", "brass", "Fitting")
        out.append(p)
    for series, bores, strokes, sq in (("MAL", (16, 20, 25, 32), (25, 50, 75, 100, 150, 200), False), ("SC", (32, 40, 50, 63), (50, 100, 150, 200, 300), True)):
        for b in bores:
            for s in strokes:
                body = s + b * 1.6
                p = Part(f"Pneumatic cylinder {series}{b}×{s}", CAT, "Pneumatics", f"{series} double-acting cylinder, bore {b} mm, stroke {s} mm; "
                         f"rod along +Z, retracted.", "typical", "", f"cylinder pneumatic air {series.lower()} bore {b} stroke {s}",
                         pid=f"cyl-{series.lower()}-{b}-{s}")
                rod = max(6, b * 0.35)
                if sq:
                    p.box(b * 1.35, b * 1.35, body, (-b * 0.675, -b * 0.675, 0), "alu", "Barrel")
                else:
                    p.cyl(b + 4, body, (0, 0, 0), "Z", "alu", "Barrel")
                p.cyl(rod, b * 0.9, (0, 0, body), "Z", "steel", "Rod")
                out.append(p)
    for name, thread, tube in (("Push-in fitting PC4-M5", 5, 4), ("Push-in fitting PC4-01", 9.7, 4), ("Push-in fitting PC6-01", 9.7, 6),
                               ("Push-in fitting PC6-02", 13.2, 6), ("Push-in fitting PC8-02", 13.2, 8), ("Push-in fitting PC10-03", 16.7, 10),
                               ("Elbow fitting PL4-M5", 5, 4), ("Elbow fitting PL6-01", 9.7, 6), ("Elbow fitting PL8-02", 13.2, 8)):
        p = Part(name, CAT, "Pneumatics", f"{name}: {tube} mm tube.", "typical", "", "fitting push in pneumatic pc pl tube",
                 pid=name.lower().replace(" ", "-"))
        p.cyl(thread, 5, (0, 0, -5), "Z", "brass", "Thread")
        p.hexagon(thread + 3, 3, (0, 0, 0), "brass", "Hex")
        if name.startswith("Elbow"):
            p.cyl(tube + 4, tube + 5, (0, 0, 3), "Z", "brass", "Body")
            p.cyl(tube + 3, tube * 2.2, (0, 0, 3 + tube * 0.4), "X", "black", "Port")
        else:
            p.cyl(tube + 4, tube * 2.5, (0, 0, 3), "Z", "black", "Collet")
        out.append(p)
    for name, L, W, H in (("Solenoid valve 4V210-08 (5/2)", 70, 22, 38), ("Solenoid valve 4V310-10 (5/2)", 86, 27, 45), ("Solenoid valve 3V210-08 (3/2)", 62, 22, 38),
                          ("Mini solenoid air valve 12 V", 28, 12, 20), ("Air filter regulator AFR2000", 60, 50, 160)):
        p = Part(name, CAT, "Pneumatics", f"{name}.", "typical", "", "valve solenoid pneumatic air", pid=name.lower().replace(" ", "-").replace("/", "-"))
        p.box(L, W, H * 0.55, (-L / 2, -W / 2, 0), "alu", "Body")
        p.box(L * 0.45, W, H * 0.45, (-L / 2, -W / 2, H * 0.55), "black", "Coil")
        out.append(p)
    return out


def actuators_motors():
    out = []
    for name, stroke, body_d in ((s, s, 0) for s in (50, 100, 150, 200, 300)):
        p = Part(f"Electric linear actuator 12 V stroke {stroke}", CAT, "Linear actuators", f"12 V DC linear actuator, {stroke} mm stroke, "
                 f"retracted length {stroke + 105} mm; rod along +Z.", "typical", "clevis Ø6 at both ends", "linear actuator electric 12v",
                 pid=f"linear-actuator-{stroke}")
        p.cyl(28, stroke + 90, (0, 0, 0), "Z", "grey", "Tube")
        p.box(40, 45, 70, (-20, 14, 10), "black", "Motor")
        p.cyl(20, 15, (0, 0, stroke + 90), "Z", "steel", "Rod")
        out.append(p)
    for name, stroke in (("Micro linear actuator L12 (30 mm)", 30), ("Micro linear actuator L12 (50 mm)", 50), ("Micro linear actuator L12 (100 mm)", 100),
                         ("Micro linear actuator L16 (50 mm)", 50), ("Micro linear actuator L16 (100 mm)", 100)):
        w = 15 if "L12" in name else 18
        p = Part(name, CAT, "Linear actuators", f"{name}.", "typical", "", "linear actuator micro actuonix", pid=name.lower().replace(" ", "-").replace("(", "").replace(")", ""))
        p.box(w, w * 1.2, stroke + 50, (-w / 2, -w * 0.6, 0), "black", "Body")
        p.cyl(5, 8, (0, 0, stroke + 50), "Z", "steel", "Rod")
        out.append(p)
    for name, D, L, stroke in (("Push-pull solenoid JF-0530B", 12, 30, 10), ("Push-pull solenoid JF-0826B", 18, 26, 10),
                               ("Push-pull solenoid JF-1039B", 24, 40, 10), ("Lock solenoid 12 V", 27, 55, 10)):
        p = Part(name, CAT, "Solenoids", f"{name}, {stroke} mm stroke.", "typical", "", "solenoid push pull plunger lock",
                 pid=name.lower().replace(" ", "-"))
        p.box(D, D * 1.1, L, (-D / 2, -D * 0.55, 0), "metal", "Frame")
        p.cyl(D * 0.45, L * 0.4, (0, 0, L), "Z", "steel", "Plunger")
        out.append(p)
    for size, kv in (("1404", 3800), ("2204", 2300), ("2207", 1950), ("2212", 1000), ("2306", 2400), ("2806", 1300), ("3508", 700),
                     ("4108", 600), ("5010", 360), ("5208", 340), ("6374", 170), ("GBM2804 gimbal", 0), ("GBM4108 gimbal", 0)):
        num = size.split()[0][-4:]
        D, H = int(num[:2]) + 4, int(num[2:]) + 12
        name = f"Brushless motor {size}" + (f" {kv} kV" if kv else "")
        p = Part(name, CAT, "Brushless outrunners", f"{name}; stator {num[:2]} × {num[2:]} mm.", "typical", "4 × M3 on the base",
                 "brushless bldc outrunner drone motor gimbal", pid=name.lower().replace(" ", "-"))
        p.cyl(D, 2.5, (0, 0, 0), "Z", "black", "Base")
        p.cyl(D, H - 2.5, (0, 0, 2.5), "Z", "metal" if "gimbal" not in size else "black", "Bell")
        p.cyl(3 if D < 30 else 5, 8, (0, 0, H), "Z", "steel", "Shaft")
        out.append(p)
    for frame, ratios in (("NEMA 17", (3.71, 5.18, 13.73, 19.2, 26.85, 51, 100)), ("NEMA 23", (3, 5, 10, 15, 20, 50))):
        for r in ratios:
            sq, D, L = (42.3, 36, 40) if frame == "NEMA 17" else (57, 56, 70)
            p = Part(f"Planetary gearbox {frame} {r:g}:1", CAT, "Gearboxes", f"{frame} planetary gearbox, {r:g}:1, mounts on the motor face.",
                     "typical", f"output shaft Ø{8 if frame == 'NEMA 17' else 14}", "gearbox planetary reducer stepper nema",
                     pid=f"planetary-{frame.replace(' ', '').lower()}-{r:g}")
            p.box(sq, sq, 8, (-sq / 2, -sq / 2, 0), "black", "Adapter")
            p.cyl(D, L, (0, 0, 8), "Z", "black", "Gearbox")
            p.cyl(8 if frame == "NEMA 17" else 14, 20, (0, 0, 8 + L), "Z", "steel", "Output")
            out.append(p)
    for name, D, L, shaft in (("Incremental encoder 600 P/R (38 mm)", 38, 36, 6), ("Incremental encoder 1000 P/R (38 mm)", 38, 36, 6),
                              ("Incremental encoder 2500 P/R (50 mm)", 50, 40, 8), ("Hollow shaft encoder 1024 P/R", 40, 30, 8),
                              ("Magnetic encoder AS5048A (disc)", 28, 5, 0)):
        p = Part(name, CAT, "Encoders and slip rings", f"{name}.", "typical", "", "encoder rotary incremental optical magnetic",
                 pid=name.lower().replace(" ", "-").replace("(", "").replace(")", "").replace("/", ""))
        p.cyl(D, L, (0, 0, 0), "Z", "black" if "Magnetic" not in name else "pcb", "Body")
        if shaft:
            p.cyl(shaft, 15, (0, 0, L), "Z", "steel", "Shaft")
        out.append(p)
    for wires, D, L in ((6, 12.5, 15), (12, 12.5, 24), (18, 12.5, 30), (24, 22, 24), (6, 22, 20)):
        p = Part(f"Capsule slip ring {wires} wires Ø{D}", CAT, "Encoders and slip rings", f"Capsule slip ring, {wires} circuits, Ø{D} mm.", "typical",
                 "flange 2 × M2.5", "slip ring rotary joint", pid=f"slipring-{wires}-{D:g}")
        p.cyl(D, L, (0, 0, 0), "Z", "metal", "Body")
        p.cyl(D * 3.3 if D < 15 else D * 2, 1.5, (0, 0, L * 0.3), "Z", "metal", "Flange")
        out.append(p)
    for d in (3, 4, 5, 6, 7, 8, 10):
        p = Part(f"Propeller {d} in (2-blade)", CAT, "Propellers", f"{d} inch 2-blade propeller.", "typical", "", "propeller prop drone",
                 pid=f"prop-{d}in")
        L = d * 25.4
        p.cyl(8, 6, (0, 0, 0), "Z", "black", "Hub")
        p.box(L, L * 0.09, 1.5, (-L / 2, -L * 0.045, 2), "black", "Blades")
        out.append(p)
    return out
