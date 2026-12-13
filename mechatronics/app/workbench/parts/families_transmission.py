"""Motion and power transmission: spur gears and racks, timing pulleys and belts, couplings, shaft
collars, lead screws and ball screws with their nuts and supports, linear rails and carriages,
shaft supports, pillow blocks, flange and thrust bearings, sprockets.

Gears use a true involute flank (20° pressure angle) sampled into straight segments; pulleys use
the belt's tooth count and pitch for the outside diameter. Gears, pulleys and couplings lie on
z = 0 with the bore on the Z axis; rails and screws run along +X.
"""
import math

from .build import Part

CAT = "Motion and power transmission"


def gear_outline(m, z, pa=20.0, steps=5):
    """A spur gear's outline (module m, z teeth) as points, centred on the origin."""
    r = m * z / 2
    ra, rf, rb = r + m, max(r - 1.25 * m, 0.5 * m), r * math.cos(math.radians(pa))
    inv = lambda a: math.tan(a) - a
    half = math.pi / (2 * z) + inv(math.radians(pa))          # half tooth angle at the base circle
    r0 = max(rb, rf)
    flank = []
    for i in range(steps + 1):
        rr = r0 + (ra - r0) * i / steps
        a = math.acos(min(1.0, rb / rr))
        flank.append((rr, half - inv(a)))
    pts = []
    for k in range(z):
        c = 2 * math.pi * k / z
        pts.append((rf * math.cos(c - math.pi / z), rf * math.sin(c - math.pi / z)))
        for rr, t in flank:
            pts.append((rr * math.cos(c - t), rr * math.sin(c - t)))
        for rr, t in reversed(flank):
            pts.append((rr * math.cos(c + t), rr * math.sin(c + t)))
    return pts


def toothed_outline(n, d_out, tooth_depth, tooth_w):
    """A timing pulley's outline: n round-bottomed grooves in a circle of d_out."""
    pts, R = [], d_out / 2
    for k in range(n):
        c = 2 * math.pi * k / n
        w = tooth_w / R / 2
        for a, rr in ((c - math.pi / n, R), (c - w, R), (c - w * 0.6, R - tooth_depth), (c + w * 0.6, R - tooth_depth), (c + w, R)):
            pts.append((rr * math.cos(a), rr * math.sin(a)))
    return pts


def _circle(r, n=48, cx=0.0, cy=0.0):
    return [(cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n)) for i in range(n)]


def gears():
    out = []
    for m, teeth, width, bores in ((0.5, (12, 16, 20, 24, 30, 40, 50, 60), 4, (2, 3)), (1.0, (12, 15, 16, 20, 25, 30, 40, 50, 60, 80), 8, (5, 8)),
                                   (1.5, (12, 15, 20, 25, 30, 40, 50, 60), 12, (8, 10)), (2.0, (12, 15, 20, 25, 30, 40, 50), 15, (10, 12))):
        for z in teeth:
            bore = bores[0] if z < 30 else bores[1]
            bore = min(bore, m * z * 0.45)
            p = Part(f"Spur gear m{m:g} {z}T", CAT, f"Spur gears module {m:g}",
                     f"Spur gear, module {m:g}, {z} teeth, 20° pressure angle; pitch Ø{m * z:g} mm, outside Ø{m * (z + 2):g} mm, "
                     f"face {width} mm, bore Ø{bore:g} mm. Centre distance with a mate of z2 teeth: {m:g} × ({z} + z2) / 2.",
                     "standard", f"bore Ø{bore:g} mm", f"gear spur involute module m{m:g} {z}t", pid=f"gear-m{m:g}-{z}")
            p.prism(gear_outline(m, z), width, 0, "steel" if m >= 1.5 else "white", "Gear", holes=[(0, 0, bore)])
            out.append(p)
    for m in (1.0, 1.5, 2.0):
        for L in (100, 200, 300, 500):
            n = int(L // (math.pi * m))
            h = 10 * m + 5
            pts = [(0, 0), (L, 0), (L, h)]
            pitch = math.pi * m
            tip, root = 0.25 * pitch * 0.85, 0.25 * pitch * 1.15
            for i in range(n, 0, -1):
                x = (i - 0.5) * pitch
                if x + root > L:
                    continue
                pts += [(x + root, h), (x + tip / 1.0, h + 2.25 * m), (x - tip, h + 2.25 * m), (x - root, h)]
            pts.append((0, h))
            p = Part(f"Gear rack m{m:g} × {L}", CAT, "Racks", f"Straight rack, module {m:g}, {L} mm long, teeth along +Y.", "standard", "",
                     f"rack gear linear module m{m:g}", pid=f"rack-m{m:g}-{L}")
            p.prism(pts, 10 * m + 5, 0, "steel", "Rack")
            out.append(p)
    return out


def pulleys_belts():
    out = []
    # GT2: 2 mm pitch, belt 6 or 9 mm
    for n, bores in ((16, (5,)), (20, (5, 6.35, 8)), (30, (5, 8)), (36, (5, 8)), (40, (5, 8)), (48, (8,)), (60, (5, 8)), (80, (8, 10))):
        pd = n * 2 / math.pi
        od = pd - 0.508
        for bore in bores:
            for belt in (6, 10):
                if belt == 10 and n not in (20, 40, 60):
                    continue
                p = Part(f"GT2 pulley {n}T bore {bore:g} ({belt} mm belt)", CAT, "Timing pulleys GT2",
                         f"GT2 timing pulley, {n} teeth, pitch Ø{pd:.2f} mm, for {belt} mm belt, Ø{bore:g} mm bore with 2 M3 set screws.",
                         "standard", f"bore Ø{bore:g} mm", f"pulley gt2 timing belt {n}t {bore:g}mm 3d printer", pid=f"gt2-{n}t-{bore:g}-{belt}")
                hub_d = max(bore + 6, min(od * 0.75, 16))
                p.ring(hub_d, bore, 7, (0, 0, 0), "alu", "Hub")
                p.ring(od + 3.5, bore, 1, (0, 0, 7), "alu", "Flange A")
                p.prism(toothed_outline(n, od, 0.75, 1.0), belt + 1, 8, "alu", "Teeth", holes=[(0, 0, bore)])
                p.ring(od + 3.5, bore, 1, (0, 0, 9 + belt), "alu", "Flange B")
                out.append(p)
    for n, bore, toothed in ((16, 3, True), (20, 3, True), (20, 5, True), (0, 3, False), (0, 5, False)):
        name = f"GT2 idler {n}T bore {bore}" if toothed else f"GT2 smooth idler bore {bore}"
        od = n * 2 / math.pi - 0.5 if toothed else 12
        p = Part(name, CAT, "Timing pulleys GT2", f"{name} with bearings, for 6 mm belt.", "typical", f"bore Ø{bore} mm",
                 "pulley idler gt2 bearing", pid=name.lower().replace(" ", "-"))
        p.ring(od + 6, bore, 1, (0, 0, 0), "alu", "Flange A")
        if toothed:
            p.prism(toothed_outline(n, od, 0.75, 1.0), 7, 1, "alu", "Body", holes=[(0, 0, bore)])
        else:
            p.ring(od, bore, 7, (0, 0, 1), "alu", "Body")
        p.ring(od + 6, bore, 1, (0, 0, 8), "alu", "Flange B")
        out.append(p)
    for profile, pitch, widths, teeth in (("HTD 3M", 3, (9, 15), (15, 20, 30, 40, 60)), ("HTD 5M", 5, (15, 25), (15, 20, 30, 40))):
        for n in teeth:
            for w in widths:
                pd = n * pitch / math.pi
                od = pd - 0.762 if pitch == 3 else pd - 1.144
                bore = 8 if pitch == 3 else 10
                p = Part(f"{profile} pulley {n}T {w} mm", CAT, f"Timing pulleys {profile}", f"{profile} pulley, {n} teeth, pitch Ø{pd:.2f} mm, "
                         f"for {w} mm belt.", "standard", f"bore Ø{bore} mm", f"pulley htd timing {profile.lower()} {n}t",
                         pid=f"{profile.lower().replace(' ', '')}-{n}t-{w}")
                p.ring(od + 4, bore, 1.5, (0, 0, 0), "alu", "Flange A")
                p.prism(toothed_outline(n, od, pitch * 0.38, pitch * 0.6), w + 1, 1.5, "alu", "Teeth", holes=[(0, 0, bore)])
                p.ring(od + 4, bore, 1.5, (0, 0, w + 2.5), "alu", "Flange B")
                p.ring(max(bore + 8, od * 0.6), bore, 8, (0, 0, w + 4), "alu", "Hub")
                out.append(p)
    for L in (110, 122, 158, 200, 232, 280, 300, 400, 500, 610, 852, 1000):
        pd = 20 * 2 / math.pi
        cdist = (L - math.pi * pd) / 2
        if cdist <= 0:
            continue
        outer = _stadium(cdist, pd / 2 + 1.4)
        inner = _stadium(cdist, pd / 2 - 0.3)
        p = Part(f"GT2 closed belt {L} mm × 6", CAT, "Timing belts", f"Closed-loop GT2 belt, {L} mm pitch length ({L // 2} teeth), 6 mm wide; "
                 f"shown round two 20T pulleys {cdist:.1f} mm apart.", "standard", "", "belt gt2 timing closed loop", pid=f"gt2-belt-{L}")
        p.prism([outer, list(reversed(inner))], 6, 0, "black", "Belt")
        out.append(p)
    return out


def _stadium(c, r, n=24):
    pts = []
    for i in range(n + 1):
        a = -math.pi / 2 + math.pi * i / n
        pts.append((c + r * math.cos(a), r * math.sin(a)))
    for i in range(n + 1):
        a = math.pi / 2 + math.pi * i / n
        pts.append((r * math.cos(a), r * math.sin(a)))
    return pts


def couplings_collars():
    out = []
    pairs = [(3, 5), (4, 5), (5, 5), (5, 6.35), (5, 8), (6, 8), (6.35, 8), (8, 8), (8, 10), (10, 10), (10, 12), (12, 12)]
    for a, b in pairs:
        big = max(a, b)
        for kind, D, L, color in (("Rigid coupling", 14 if big <= 6.35 else 20, 22 if big <= 6.35 else 30, "alu"),
                                  ("Flexible beam coupling", 19 if big <= 8 else 25, 25 if big <= 8 else 30, "alu"),
                                  ("Jaw coupling", 25 if big <= 8 else 30, 30 if big <= 8 else 35, "alu")):
            p = Part(f"{kind} {a:g}–{b:g} mm", CAT, "Shaft couplings", f"{kind}, bores Ø{a:g} and Ø{b:g} mm, Ø{D} × {L} mm.", "typical",
                     "set screws or clamp screws", f"coupling coupler shaft motor {kind.split()[0].lower()} {a:g} {b:g}",
                     pid=f"{kind.split()[0].lower()}-coupling-{a:g}-{b:g}")
            if kind == "Jaw coupling":
                p.ring(D, a, L * 0.42, (0, 0, 0), color, "Hub A")
                p.ring(D * 0.85, a, L * 0.16, (0, 0, L * 0.42), "red", "Spider")
                p.ring(D, b, L * 0.42, (0, 0, L * 0.58), color, "Hub B")
            elif kind == "Flexible beam coupling":
                p.ring(D, a, L * 0.3, (0, 0, 0), color, "Hub A")
                for i in range(4):
                    p.ring(D * 0.92, big, L * 0.06, (0, 0, L * (0.32 + i * 0.1)), color, f"Beam {i + 1}")
                p.ring(D, b, L * 0.3, (0, 0, L * 0.7), color, "Hub B")
            else:
                p.ring(D, a, L / 2, (0, 0, 0), color, "Half A")
                p.ring(D, b, L / 2, (0, 0, L / 2), color, "Half B")
            out.append(p)
    for bore, D, w in ((3, 8, 5), (4, 10, 6), (5, 10, 6), (6, 12, 7), (8, 16, 8), (10, 20, 9), (12, 22, 10), (15, 25, 11), (20, 32, 12)):
        p = Part(f"Shaft collar Ø{bore}", CAT, "Shaft collars", f"Set-screw shaft collar Ø{bore} mm, Ø{D} × {w} mm.", "typical", "",
                 "collar shaft stop set screw", pid=f"collar-{bore}")
        p.ring(D, bore, w, (0, 0, 0), "steel", "Collar")
        out.append(p)
    return out


def screws_rails():
    out = []
    for name, d, lead in (("T8 lead screw (2 mm lead)", 8, 2), ("T8 lead screw (8 mm lead)", 8, 8), ("Tr10x2 lead screw", 10, 2),
                          ("Tr12x3 lead screw", 12, 3)):
        for L in (100, 150, 200, 250, 300, 400, 500):
            p = Part(f"{name} × {L}", CAT, "Lead screws", f"{name}, Ø{d} mm, {lead} mm per turn, {L} mm long, along +X.", "typical", "",
                     f"lead screw acme trapezoidal t8 tr {d}mm", pid=f"leadscrew-{d}-{lead}-{L}")
            p.cyl(d, L, (0, 0, 0), "X", "steel", "Screw")
            out.append(p)
    for name, d in (("T8 brass flange nut", 8), ("T8 POM anti-backlash nut", 8), ("Tr12 brass flange nut", 12)):
        p = Part(name, CAT, "Lead screws", f"{name}, flange with 4 mounting holes.", "typical", "4 × M3 on Ø16" if d == 8 else "4 × M4 on Ø25",
                 f"nut lead screw flange t8 brass pom", pid=name.lower().replace(" ", "-"))
        fd, bd = (22, 10.2) if d == 8 else (36, 18)
        p.ring(fd, d, 3.5, (0, 0, 0), "brass" if "brass" in name else "white", "Flange")
        p.ring(bd, d, 15 if "POM" not in name else 25, (0, 0, 3.5), "brass" if "brass" in name else "white", "Body")
        for k in range(4):
            a = math.radians(45 + 90 * k)
            p.hole(3.5, 5, (fd * 0.36 * math.cos(a), fd * 0.36 * math.sin(a), -0.5))
        out.append(p)
    for name, d, nut_d, flange in (("SFU1204", 12, 24, 40), ("SFU1605", 16, 28, 48), ("SFU1610", 16, 28, 48), ("SFU2005", 20, 36, 58)):
        for L in (200, 300, 400, 500, 600, 800, 1000):
            p = Part(f"Ball screw {name} × {L}", CAT, "Ball screws", f"{name} ball screw Ø{d} mm, {L} mm, along +X.", "typical", "",
                     f"ball screw sfu {name.lower()} cnc", pid=f"ballscrew-{name.lower()}-{L}")
            p.cyl(d, L, (0, 0, 0), "X", "steel", "Screw")
            out.append(p)
        p = Part(f"Ball screw nut {name}", CAT, "Ball screws", f"Flanged ball nut for {name}.", "typical", "6 holes in the flange",
                 f"ball nut sfu {name.lower()}", pid=f"ballnut-{name.lower()}")
        p.ring(flange, d, 10, (0, 0, 0), "steel", "Flange")
        p.ring(nut_d, d, 32, (0, 0, 10), "steel", "Body")
        out.append(p)
    for sup, d, L, W, H in (("BK10", 10, 60, 25, 39), ("BF10", 8, 60, 20, 39), ("BK12", 12, 60, 25, 43), ("BF12", 10, 60, 20, 43),
                            ("BK15", 15, 70, 27, 48), ("BF15", 15, 70, 20, 48)):
        p = Part(f"Ball screw support {sup}", CAT, "Ball screws", f"{sup} ball screw end support block.", "typical", "2 × M6 mounting",
                 f"support bk bf ball screw end bearing block {sup.lower()}", pid=f"support-{sup.lower()}")
        p.box(L, W, H, (-L / 2, -W / 2, 0), "black", "Block")
        p.hole(d + 1, W + 2, (0, -W / 2 - 1, H * 0.6), "Y")
        out.append(p)
    for rail, w, h, cw, cl, ch, holes in (("MGN7", 7, 5, 17, 23, 8, 15), ("MGN9", 9, 6.5, 20, 29, 10, 20), ("MGN12", 12, 8, 27, 34.7, 13, 25),
                                          ("MGN15", 15, 10, 32, 42.1, 16, 40), ("HGR15", 15, 15, 34, 61.4, 28, 60), ("HGR20", 20, 17.5, 44, 77.5, 30, 60)):
        for L in (100, 150, 200, 250, 300, 350, 400, 500, 600, 800):
            p = Part(f"Linear rail {rail} × {L}", CAT, "Linear rails", f"{rail} linear guide rail, {L} mm, along +X; hole pitch {holes} mm.",
                     "typical", f"M{3 if w <= 12 else 4} screws every {holes} mm", f"linear rail guide {rail.lower()} mgn hgr",
                     pid=f"rail-{rail.lower()}-{L}")
            p.box(L, w, h, (0, -w / 2, 0), "steel", "Rail")
            for i in range(int((L - holes / 2) // holes) + 1):
                x = holes / 2 + i * holes
                if x < L:
                    p.hole(w * 0.3 + 0.5, h + 1, (x, 0, -0.5))
            out.append(p)
        for kind, length in (("C", cl), ("H", cl * 1.35)):
            if rail.startswith("HGR") and kind == "C":
                kind = "CA"
            p = Part(f"Linear carriage {rail.replace('R', 'H', 1) if rail.startswith('HG') else rail}{kind}", CAT, "Linear rails",
                     f"Carriage block for the {rail} rail.", "typical", "4 × M3/M4 on top", f"carriage block linear {rail.lower()}",
                     pid=f"carriage-{rail.lower()}-{kind.lower()}")
            p.box(length, cw, ch, (-length / 2, -cw / 2, h * 0.35), "steel", "Block")
            p.box(length * 0.1, cw * 0.8, ch * 0.8, (length / 2, -cw * 0.4, h * 0.35), "black", "Seal A")
            p.box(length * 0.1, cw * 0.8, ch * 0.8, (-length / 2 - length * 0.1, -cw * 0.4, h * 0.35), "black", "Seal B")
            out.append(p)
    for name, d, L, W, H in (("SK8", 8, 14, 42, 32.8), ("SK10", 10, 14, 42, 32.8), ("SK12", 12, 14, 42, 37.5), ("SK16", 16, 16, 48, 44),
                             ("SK20", 20, 20, 60, 51), ("SHF8", 8, 10, 43, 20), ("SHF12", 12, 13, 47, 26)):
        p = Part(f"Shaft support {name}", CAT, "Shaft supports and blocks", f"{name} shaft end support for Ø{d} mm rod.", "typical",
                 "2 × M4/M5", f"shaft support rod holder {name.lower()}", pid=f"shaftsupport-{name.lower()}")
        p.box(W, L, H * 0.3, (-W / 2, -L / 2, 0), "alu", "Base")
        p.box(W * 0.45, L, H * 0.7, (-W * 0.225, -L / 2, H * 0.3), "alu", "Clamp")
        p.hole(d, L + 2, (0, -L / 2 - 1, H * 0.62), "Y")
        out.append(p)
    for name, d, L, W, H in (("SCS8UU", 8, 30, 34, 22), ("SCS10UU", 10, 35, 40, 26), ("SCS12UU", 12, 36, 42, 28), ("SCS16UU", 16, 44, 50, 38.5),
                             ("SCS8LUU", 8, 58, 34, 22), ("SCS12LUU", 12, 76, 42, 28)):
        p = Part(f"Linear bearing block {name}", CAT, "Shaft supports and blocks", f"{name} pillow block with a linear bearing for Ø{d} mm rod.",
                 "typical", "4 × M4", f"linear bearing block scs {name.lower()} sc8uu", pid=f"block-{name.lower()}")
        p.box(L, W, H, (-L / 2, -W / 2, 0), "alu", "Block")
        p.hole(d, L + 2, (-L / 2 - 1, 0, H * 0.5), "X")
        out.append(p)
    for name, d, D, h, base in (("KP08", 8, 27, 15, 55), ("KP000", 10, 30, 16, 60), ("UCP204", 20, 47, 33, 127), ("UCP205", 25, 52, 36, 140)):
        p = Part(f"Pillow block bearing {name}", CAT, "Shaft supports and blocks", f"{name} pillow block bearing, bore Ø{d} mm.", "typical",
                 "2 bolts", f"pillow block bearing kp08 ucp {name.lower()}", pid=f"pillow-{name.lower()}")
        p.box(base, D * 0.6, h * 0.5, (-base / 2, -D * 0.3, 0), "grey", "Base")
        p.ring(D * 1.25, d, D * 0.6, (0, 0, 0), "grey", "Housing")
        out.append(p)
    for name, d, D, flange in (("KFL08", 8, 27, 48), ("KFL000", 10, 30, 60), ("UCFL204", 20, 47, 113)):
        p = Part(f"Flange bearing {name}", CAT, "Shaft supports and blocks", f"{name} 2-bolt flange bearing, bore Ø{d} mm.", "typical", "2 bolts",
                 f"flange bearing kfl08 ucfl {name.lower()}", pid=f"flangebearing-{name.lower()}")
        p.prism([(-flange / 2, -D * 0.5), (flange / 2, -D * 0.5), (flange / 2, D * 0.5), (-flange / 2, D * 0.5)], 5, 0, "grey", "Flange",
                holes=[(-flange * 0.38, 0, 5.5), (flange * 0.38, 0, 5.5)])
        p.ring(D, d, 10, (0, 0, 5), "steel", "Bearing")
        out.append(p)
    return out


def bearings_more():
    out = []
    for name, d, D, B, fd, fb in (("F623ZZ", 3, 10, 4, 11.5, 1), ("F624ZZ", 4, 13, 5, 15, 1), ("F625ZZ", 5, 16, 5, 18, 1), ("F688ZZ", 8, 16, 5, 18, 1.1),
                                  ("F695ZZ", 5, 13, 4, 15, 1), ("F608ZZ", 8, 22, 7, 25, 1.5)):
        p = Part(f"Flanged bearing {name}", CAT, "Flanged and thrust bearings", f"{name} flanged ball bearing {d} × {D} × {B} mm.", "standard",
                 f"housing Ø{D} H7", f"bearing flanged ball {name.lower()}", pid=f"bearing-{name.lower()}")
        p.ring(fd, d, fb, (0, 0, B - fb), "steel", "Flange")
        p.ring(D, d, B - fb, (0, 0, 0), "steel", "Ring")
        out.append(p)
    for name, d, D, H in (("51100", 10, 24, 9), ("51101", 12, 26, 9), ("51102", 15, 28, 9), ("51103", 17, 30, 9), ("51104", 20, 35, 10),
                          ("51105", 25, 42, 11), ("51106", 30, 47, 11), ("F8-16M", 8, 16, 5)):
        p = Part(f"Thrust bearing {name}", CAT, "Flanged and thrust bearings", f"{name} thrust ball bearing {d} × {D} × {H} mm.", "standard", "",
                 f"bearing thrust axial {name.lower()}", pid=f"thrust-{name.lower()}")
        p.ring(D, d, H * 0.35, (0, 0, 0), "steel", "Washer A")
        p.ring(D * 0.92, d + (D - d) * 0.15, H * 0.3, (0, 0, H * 0.35), "brass", "Cage")
        p.ring(D, d + 0.2, H * 0.35, (0, 0, H * 0.65), "steel", "Washer B")
        out.append(p)
    for chain, pitch, roller, teeth in (("04C (#25)", 6.35, 3.3, (9, 11, 15, 17, 25, 30)), ("06B", 9.525, 6.35, (9, 12, 15, 20, 30))):
        for n in teeth:
            pd = pitch / math.sin(math.pi / n)
            p = Part(f"Sprocket {chain} {n}T", CAT, "Sprockets", f"Roller chain sprocket {chain}, {n} teeth, pitch Ø{pd:.1f} mm.", "standard", "",
                     f"sprocket chain roller {chain.split()[0].lower()} {n}t", pid=f"sprocket-{chain.split()[0].lower()}-{n}")
            pts = []
            for k in range(n):
                c = 2 * math.pi * k / n
                w = (roller / 2) / (pd / 2)
                for a, rr in ((c - math.pi / n, pd / 2 + roller * 0.45), (c - w, pd / 2 - roller * 0.1), (c, pd / 2 - roller / 2),
                              (c + w, pd / 2 - roller * 0.1)):
                    pts.append((rr * math.cos(a + math.pi / n), rr * math.sin(a + math.pi / n)))
            p.prism(pts, pitch * 0.45, 0, "steel", "Sprocket", holes=[(0, 0, max(5, pd * 0.25))])
            out.append(p)
    return out
