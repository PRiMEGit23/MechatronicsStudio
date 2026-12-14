"""Machine elements a design engineer reaches for besides motors and boards: bevel and worm gears,
internal gears, V-belt pulleys, keys and D-shafts, cam followers; needle, one-way, tapered, angular
contact and spherical plain bearings, plain bushings, turntables and ball transfer units; rod ends,
angle joints, clevises, universal joints, gas springs, shock absorbers and dampers; knobs, levers,
handles, handwheels, toggle clamps, latches, catches, cam locks and hinges; spring and indexing
plungers and ball lock pins; extension, torsion, disc and constant-force springs; O-rings, shaft
seals, grommets, anti-vibration mounts and levelling feet; cable chains and tie mounts; tube, angle,
flat and carbon stock; hose barbs, clamps, pumps and valves; turnbuckles and rope sheaves.

Where a standard fixes the numbers (DIN 6885 keys, ISO 3601 / AS568 O-rings, DIN 3760 seals, ISO 12240
spherical plain bearings and rod ends, ISO 355 tapered bearings, DIN 2093 disc springs, DIN 6336 knobs,
DIN 950 handwheels, DIN 71752 clevises, DIN 71802 joints, ISO 3245 needle bearings) the parts follow it
and say "standard"; the rest are the common catalogue sizes and say "typical" (check the maker's
drawing before a tight fit). Rotating parts have their axis on Z; long parts (stock, shafts, springs,
struts) stand along Z from z = 0 unless the description says otherwise.
"""
import math

from .build import Part
from .families_transmission import gear_outline

T = "Motion and power transmission"
B = "Bearings and mounting"
J = "Joints and linkages"
H = "Handles, knobs and clamps"
L = "Locating and indexing"
S = "Springs"
SE = "Seals and isolation"
C = "Cable management"
ST = "Stock material"
F = "Fluid handling"
R = "Rigging"


def _g(v):
    return f"{v:g}"


def _circle(r, n=48, cx=0.0, cy=0.0, a0=0.0):
    return [(cx + r * math.cos(a0 + 2 * math.pi * i / n), cy + r * math.sin(a0 + 2 * math.pi * i / n)) for i in range(n)]


def _stadium(L_, w, n=12):
    """A slot outline: length L_ overall, width w, along X, centred."""
    r = w / 2
    c = L_ / 2 - r
    pts = [(c + r * math.cos(-math.pi / 2 + math.pi * i / n), r * math.sin(-math.pi / 2 + math.pi * i / n)) for i in range(n + 1)]
    pts += [(-c + r * math.cos(math.pi / 2 + math.pi * i / n), r * math.sin(math.pi / 2 + math.pi * i / n)) for i in range(n + 1)]
    return pts


def _circular(p: Part, body, n, axis="Z"):
    p.cmds.append({"command": "solid.pattern.circular", "params": {"bodies": [body], "axis": axis, "count": int(n), "angle": 360}})


def _bearing(p: Part, d, D, Bw, at=(0, 0, 0), name="Bearing", seal="black"):
    """A rolling bearing envelope: rings and a seal face."""
    x, y, z = at
    t = (D - d) / 2
    p.ring(D, D - 0.3 * t * 2, Bw, (x, y, z), "steel", f"{name} outer ring")
    p.ring(d + 0.3 * t * 2, d, Bw, (x, y, z), "steel", f"{name} inner ring")
    p.ring(D - 0.3 * t * 2, d + 0.3 * t * 2, Bw * 0.9, (x, y, z + Bw * 0.05), seal, f"{name} seal")


# ============================================================================== gears and drives
def gears_more():
    out = []
    # ---- bevel gears (straight, 20°, shaft angle 90°): pairs by module and ratio
    for m, z1, z2, bore1, bore2 in ((1, 20, 20, 6, 6), (1, 15, 30, 5, 8), (1, 20, 40, 6, 8), (1.5, 20, 20, 8, 8), (1.5, 16, 32, 8, 10),
                                    (2, 20, 20, 10, 10), (2, 15, 30, 10, 12)):
        for z, zo, bore in ((z1, z2, bore1), (z2, z1, bore2)) if z1 != z2 else ((z1, z2, bore1),):
            delta = math.atan2(z, zo)                        # pitch cone angle
            d = m * z
            Re = d / (2 * math.sin(delta))                   # cone distance
            Fw = round(min(Re / 3, 10 * m), 1)               # face width
            tag = "1:1" if z1 == z2 else f"1:{z2 // z1}"
            p = Part(f"Bevel gear m{_g(m)} {z}T ({tag} pair)", T, "Bevel gears",
                     f"Straight bevel gear, module {_g(m)}, {z} teeth, pitch Ø{_g(d)} mm, pitch cone {math.degrees(delta):.1f}°, face width "
                     f"{_g(Fw)} mm, meshes with the {zo}T at 90°. Back face on z = 0, teeth up +Z, axis on Z.", "standard",
                     f"bore Ø{bore} H7, set screw M{3 if bore < 8 else 4}; mounting distance from the pair's apex {Re * math.cos(delta):.1f} mm",
                     f"gear bevel miter right angle 90 degree m{_g(m)} {z}t", pid=f"bevel-m{_g(m)}-{z}t-{tag.replace(':', 'to')}")
            hub_h = max(4.0, bore * 0.9)
            p.cyl(max(bore * 2, d * 0.45), hub_h, (0, 0, 0), "Z", "steel", "Hub")
            p.prism(gear_outline(m, z, steps=3), Fw, hub_h, "steel", "Teeth")
            # the cone: cut away what lies outside the tip cone so the teeth shrink toward the apex
            ra = d / 2 + m * math.cos(delta)
            k = math.tan(delta)                                  # radius lost per mm of height
            z0, z1_ = hub_h, hub_h + Fw
            p.revolve([(ra - (z1_ - z0) * k * 1.0 - 0.01, z1_ + 0.01), (ra + 2 * m, z1_ + 0.01), (ra + 2 * m, z0 - 0.01),
                       (ra + 0.01, z0 - 0.01)], (0, 0, 0), op="cut")
            p.hole(bore, hub_h + Fw + 1, (0, 0, -0.5))
            out.append(p)
    # ---- worm and worm wheel, module m, single start
    for m, q, zs, bore_w, bore_g in ((0.5, 16, (20, 30, 40, 60), 3, 4), (1, 12, (20, 30, 40, 50), 5, 6), (1.5, 11, (20, 30, 40), 8, 8),
                                     (2, 10, (20, 30, 40), 10, 10)):
        d1 = m * q
        Lw = round(max(4 * math.pi * m + 4, 2.2 * d1), 1)
        p = Part(f"Worm m{_g(m)} single start (Ø{_g(d1)})", T, "Worm gears",
                 f"Steel worm, module {_g(m)}, single start, pitch Ø{_g(d1)} mm, lead {math.pi * m:.2f} mm, lead angle "
                 f"{math.degrees(math.atan(1 / q)):.1f}° (self-locking below about 5°), threaded length {_g(Lw)} mm. Axis along Z from z = 0.",
                 "standard", f"bore Ø{bore_w} H7 with set screw; centre distance to a z-tooth wheel = (q + z) × m / 2 = ({q} + z) × {_g(m)} / 2",
                 f"worm screw gear reduction right angle m{_g(m)}", pid=f"worm-m{_g(m)}")
        root = d1 - 2.4 * m
        hub = max(4.0, bore_w * 1.2)
        p.cyl(root, Lw, (0, 0, hub), "Z", "steel", "Core")
        p.cyl(max(bore_w * 2, root * 0.9), hub, (0, 0, 0), "Z", "steel", "Hub")
        turns = round((Lw - 1.2 * m) / (math.pi * m), 2)
        p.coil(root + 1.1 * m, 1.3 * m, math.pi * m, turns, (0, 0, hub + 0.6 * m + 0.65 * m), "steel", "Thread")
        p.hole(bore_w, Lw + hub + 1, (0, 0, -0.5))
        out.append(p)
        for z in zs:
            d2 = m * z
            b = round(min(0.75 * d1, 12 * m), 1)
            p = Part(f"Worm wheel m{_g(m)} {z}T (ratio {z}:1)", T, "Worm gears",
                     f"Worm wheel, module {_g(m)}, {z} teeth, pitch Ø{_g(d2)} mm, face {_g(b)} mm, for the single-start m{_g(m)} worm "
                     f"(ratio {z}:1, centre distance {(q + z) * m / 2:g} mm). Bronze or POM in practice. Axis on Z, hub down from z = 0.",
                     "standard", f"bore Ø{bore_g} H7", f"worm wheel gear reduction m{_g(m)} {z}t", pid=f"wormwheel-m{_g(m)}-{z}t")
            hub_h = max(5.0, bore_g)
            p.cyl(max(bore_g * 2.2, d2 * 0.35), hub_h, (0, 0, -hub_h), "Z", "brass", "Hub")
            p.prism(gear_outline(m, z, steps=3), b, 0, "brass", "Teeth")
            # throat: the worm's curvature cut into the rim (approximated by a chamfer each side)
            ra = d2 / 2 + m
            c = b * 0.3
            p.revolve([(ra - c, b + 0.01), (ra + m, b + 0.01), (ra + m, b - c)], (0, 0, 0), op="cut")
            p.revolve([(ra - c, -0.01), (ra + m, -0.01), (ra + m, c)], (0, 0, 0), op="cut")
            p.hole(bore_g, b + hub_h + 1, (0, 0, -hub_h - 0.5))
            out.append(p)
    # ---- internal (ring) gears for planetary sets
    for m, z, w in ((0.5, 60, 5), (0.5, 72, 5), (1, 36, 8), (1, 48, 8), (1, 60, 8), (1, 72, 10), (1.5, 48, 12), (2, 48, 15)):
        d = m * z
        D = d + 8 * m + 6
        p = Part(f"Internal ring gear m{_g(m)} {z}T", T, "Internal gears",
                 f"Internal (ring) gear, module {_g(m)}, {z} teeth, pitch Ø{_g(d)} mm, width {w} mm, outer Ø{_g(D)} mm. For a planetary "
                 f"stage: sun zs and planets zp fit when z = zs + 2 zp, assemble evenly when (z + zs) / planets is whole.", "standard",
                 "outer rim: press into a housing or bolt through a flange", f"ring gear internal planetary annulus m{_g(m)} {z}t",
                 pid=f"ringgear-m{_g(m)}-{z}t")
        p.prism([_circle(D / 2, 72), gear_outline(m, z, steps=3)], w, 0, "steel", "Ring")
        out.append(p)
    # ---- V-belt pulleys (SPZ / Z, single groove) and round-belt pulleys
    for sec, top, depth, ang in (("SPZ", 9.7, 11.0, 34), ("A", 12.7, 12.5, 34)):
        for dp in (50, 63, 71, 80, 100, 125, 160, 200):
            if sec == "A" and dp < 63:
                continue
            Bw = top + 2 * 8.0
            de = dp + 2 * (2.0 if sec == "SPZ" else 2.75)
            p = Part(f"V-belt pulley {sec} Ø{dp}", T, "V-belt pulleys",
                     f"Single-groove V-belt pulley for {sec} belts (groove {ang}° below Ø190, top width {top} mm), datum Ø{dp} mm, outer Ø{_g(de)}, "
                     f"width {_g(Bw)} mm (DIN 2211). Axis on Z from z = 0.", "standard", "bore pilot Ø10, or taper-lock bush",
                     f"pulley vee v-belt {sec.lower()} sheave", pid=f"vpulley-{sec.lower()}-{dp}")
            gz = Bw / 2
            hw = top / 2
            prof = [(5, 0), (de / 2, 0), (de / 2, gz - hw), (de / 2 - depth, gz - hw + depth * math.tan(math.radians(ang / 2))),
                    (de / 2 - depth, gz + hw - depth * math.tan(math.radians(ang / 2))), (de / 2, gz + hw), (de / 2, Bw), (5, Bw)]
            p.revolve(prof, (0, 0, 0), "steel" if dp < 120 else "grey", "Pulley")
            out.append(p)
    for dp, belt in ((20, 3), (30, 3), (40, 4), (50, 4), (60, 5), (80, 5)):
        p = Part(f"Round belt pulley Ø{dp} for {belt} mm belt", T, "Round belt pulleys",
                 f"Pulley with a round groove for a {belt} mm polyurethane round belt (weldable to length), Ø{dp} mm.", "typical",
                 "bore Ø5 or Ø8 with set screw", "pulley round belt o-ring urethane", pid=f"roundpulley-{dp}-{belt}")
        w = belt * 2.2
        prof = [(2.5, 0), (dp / 2, 0), (dp / 2, w / 2 - belt / 2)] + \
               [(dp / 2 - belt / 2 * math.cos(math.radians(a)), w / 2 + belt / 2 * math.sin(math.radians(a))) for a in range(-80, 81, 20)] + \
               [(dp / 2, w / 2 + belt / 2), (dp / 2, w), (2.5, w)]
        p.revolve(prof, (0, 0, 0), "white", "Pulley")
        out.append(p)
    # ---- parallel keys DIN 6885 A and the keyways
    KEYS = (((6, 8), 2, 2, 1.2, 1.0), ((8, 10), 3, 3, 1.8, 1.4), ((10, 12), 4, 4, 2.5, 1.8), ((12, 17), 5, 5, 3.0, 2.3),
            ((17, 22), 6, 6, 3.5, 2.8), ((22, 30), 8, 7, 4.0, 3.3), ((30, 38), 10, 8, 5.0, 3.3), ((38, 44), 12, 8, 5.0, 3.3))
    for (s0, s1), b, h, t1, t2 in KEYS:
        for Lk in (6, 8, 10, 12, 14, 16, 18, 20, 25, 28, 32, 36, 40, 45, 50):
            if Lk < 2 * b or Lk > 6 * b + 8:
                continue
            p = Part(f"Parallel key {b} × {h} × {Lk}", T, "Keys (DIN 6885)",
                     f"Parallel key DIN 6885 form A (round ends) {b} × {h} × {Lk} mm for shafts over Ø{s0} up to Ø{s1}.", "standard",
                     f"shaft keyway {b} P9 × {t1} deep; hub keyway {b} JS9 × {t2} deep", f"key keyway shaft hub feather din6885 {b}x{h}",
                     pid=f"key-{b}x{h}x{Lk}")
            p.prism(_stadium(Lk, b), h, 0, "steel", "Key")
            out.append(p)
    # ---- D-cut shafts
    for d, flat in ((4, 0.5), (5, 0.5), (6, 0.5), (8, 0.8), (10, 1.0)):
        for Ls in (50, 100, 150, 200, 300):
            p = Part(f"D-shaft Ø{d} × {Ls}", T, "D-shafts", f"Ground steel shaft Ø{d} h6 with a flat {flat} mm deep along its length, {Ls} mm.",
                     "typical", f"set screws bear on the flat; bearing seats Ø{d}", f"shaft d-cut flat ground {d}mm", pid=f"dshaft-{d}x{Ls}")
            r = d / 2
            a = math.acos((r - flat) / r)
            pts = [(r * math.cos(a + (2 * math.pi - 2 * a) * i / 40), r * math.sin(a + (2 * math.pi - 2 * a) * i / 40)) for i in range(41)]
            p.prism([(y, x) for x, y in pts], Ls, 0, "steel", "Shaft")
            out.append(p)
    # ---- cam followers (stud type, CF / KR)
    for name, D, Bw, th, stud_L, d_head in (("CF3", 10, 7, 3, 9, 6.5), ("CF5", 13, 9, 5, 13, 8), ("CF6 (KR16)", 16, 11, 6, 16, 10),
                                            ("CF8 (KR19)", 19, 11, 8, 20, 12), ("CF10 (KR22)", 22, 12, 10, 23, 14), ("CF12 (KR30)", 30, 14, 12, 25, 18),
                                            ("CF16 (KR35)", 35, 18, 16, 32.5, 20)):
        p = Part(f"Cam follower {name}", T, "Cam followers",
                 f"Stud-type track roller {name}: roller Ø{D} × {Bw} mm (needle bearing inside), stud M{th} × {_g(stud_L)} mm with a hex socket "
                 f"in its end. Roller face on z = 0, stud down -Z.", "typical", f"hole Ø{th} H7 or tapped M{th}; nut on the far side",
                 f"cam follower track roller stud kr cf {name.split()[0].lower()}", pid=f"camfollower-{name.split()[0].lower()}")
        p.ring(D, d_head * 0.7, Bw, (0, 0, 0), "steel", "Roller")
        p.cyl(d_head * 0.7, Bw + 0.6, (0, 0, -0.3), "Z", "steel", "Head")
        p.cyl(d_head, 0.8, (0, 0, Bw - 0.2), "Z", "steel", "Flange")
        p.cyl(th, stud_L, (0, 0, -stud_L), "Z", "steel", "Stud")
        p.hex_socket(max(1.5, th * 0.5), min(4, stud_L * 0.25), (0, 0, Bw + 0.6))
        out.append(p)
    # ---- grooved guide bearings (U / V groove) and V-slot wheels
    for name, d, D, Bw, kind in (("U604ZZ", 4, 13, 4, "U"), ("U624ZZ", 4, 13, 7, "U"), ("U608ZZ", 8, 24, 11, "U"), ("V623ZZ", 3, 12, 4, "V"),
                                 ("V624ZZ", 4, 13, 6, "V"), ("V608ZZ", 8, 24, 10, "V")):
        p = Part(f"Grooved bearing {name}", T, "Guide wheels", f"Ball bearing with a {kind}-groove outer ring for rods, wire or rail "
                 f"edges: bore {d}, OD {D}, width {Bw} mm.", "typical", f"shaft Ø{d}", f"bearing groove guide wheel {kind.lower()} {name.lower()}",
                 pid=f"groovebearing-{name.lower()}")
        g = Bw * 0.35
        if kind == "U":
            prof = [(d / 2, 0), (D / 2, 0), (D / 2, Bw / 2 - g)] + \
                   [(D / 2 - g * 0.9 * math.cos(math.radians(a)), Bw / 2 + g * math.sin(math.radians(a))) for a in range(-80, 81, 20)] + \
                   [(D / 2, Bw / 2 + g), (D / 2, Bw), (d / 2, Bw)]
        else:
            prof = [(d / 2, 0), (D / 2, 0), (D / 2, Bw / 2 - g), (D / 2 - g, Bw / 2), (D / 2, Bw / 2 + g), (D / 2, Bw), (d / 2, Bw)]
        p.revolve(prof, (0, 0, 0), "steel", "Bearing")
        out.append(p)
    for name, od, w, mat in (("Solid V-wheel (Delrin) for V-slot", 23.9, 10.23, "black"), ("Mini V-wheel (Delrin) for V-slot", 15.23, 8.8, "black"),
                             ("Xtreme V-wheel (polycarbonate) for V-slot", 23.9, 10.23, "white")):
        p = Part(name, T, "Guide wheels", f"{name}: Ø{od} × {w} mm, runs on the V-slot profile's 45° rails, with two 625 bearings "
                 f"(the mini wheel two MR105) and a spacer inside. Use an eccentric spacer on one side to preload.", "typical",
                 "M5 through bolt, 6 mm spacer to the plate", "v-slot wheel delrin openbuilds gantry", pid=name.lower().split(" (")[0].replace(" ", "-"))
        c = (od - 16.0 if od > 20 else od - 10.0) / 2
        prof = [(2.5, 0), (od / 2 - c, 0), (od / 2, c), (od / 2, w - c), (od / 2 - c, w), (2.5, w)]
        p.revolve(prof, (0, 0, 0), mat, "Wheel")
        out.append(p)
    p = Part("Eccentric spacer 6 mm (M5)", T, "Guide wheels", "Hex eccentric spacer, 6 mm long, M5 bore 0.79 mm off centre: turning it "
             "moves a V-wheel against the rail.", "typical", "hole Ø7.12 in the gantry plate", "eccentric spacer v-slot preload",
             pid="eccentric-spacer-6")
    p.hexagon(10, 6, (0, 0, 0), "alu", "Spacer")
    p.cyl(7.12, 2.5, (0.0, 0, -2.5), "Z", "alu", "Shoulder")
    p.hole(5.1, 9, (0.79, 0, -3))
    out.append(p)
    # ---- telescopic drawer slides (ball bearing, 45 mm)
    for Ls in (250, 300, 350, 400, 450, 500):
        p = Part(f"Drawer slide {Ls} mm (45 mm, full extension)", T, "Drawer slides",
                 f"Ball-bearing telescopic slide, 45 mm high, 12.7 mm thick, {Ls} mm closed, full extension (travel ≈ {Ls} mm), about "
                 f"35 kg per pair. Lies along X from x = 0, mounting face on y = 0.", "typical", "M4 / #8 screws through the slots",
                 "drawer slide telescopic linear ball bearing rail", pid=f"drawer-slide-{Ls}")
        p.box(Ls, 1.2, 45, (0, 0, 0), "metal", "Outer")
        p.box(Ls, 1.0, 43, (0, 1.2, 1), "metal", "Outer flange")
        p.box(Ls - 6, 4.0, 35, (3, 3.2, 5), "steel", "Middle")
        p.box(Ls - 10, 4.0, 25, (5, 7.6, 10), "metal", "Inner")
        for x in (Ls * 0.1, Ls * 0.5, Ls * 0.9):
            p.hole(4.2, 15, (x, -1, 22.5), axis="Y")
        out.append(p)
    return out


# ============================================================================== bearings
def bearings_extra():
    out = []
    # drawn-cup needle roller bearings HK (ISO 3245)
    for name, d, D, Cw in (("HK0306", 3, 6.5, 6), ("HK0408", 4, 8, 8), ("HK0509", 5, 9, 9), ("HK0609", 6, 10, 9), ("HK0808", 8, 12, 8),
                           ("HK0810", 8, 12, 10), ("HK1010", 10, 14, 10), ("HK1012", 10, 14, 12), ("HK1210", 12, 18, 10), ("HK1212", 12, 18, 12),
                           ("HK1512", 15, 21, 12), ("HK1612", 16, 22, 12), ("HK2016", 20, 26, 16), ("HK2020", 20, 26, 20)):
        p = Part(f"Needle bearing {name}", B, "Needle bearings", f"Drawn-cup needle roller bearing {name} (ISO 3245): runs on a hardened "
                 f"Ø{d} shaft, housing Ø{_g(D)}, width {Cw} mm. Very thin section for its load.", "standard",
                 f"housing Ø{_g(D)} N7 press fit; shaft Ø{d} h6, 58 HRC", f"needle bearing drawn cup hk {name.lower()}", pid=f"needle-{name.lower()}")
        p.ring(D, D - 0.8, Cw, (0, 0, 0), "steel", "Cup")
        p.ring(D - 0.8, d, Cw - 0.6, (0, 0, 0.3), "grey", "Needles")
        out.append(p)
    # one-way (sprag) needle clutch bearings HF
    for name, d, D, Cw in (("HF0612", 6, 10, 12), ("HF0812", 8, 12, 12), ("HF1012", 10, 14, 12), ("HF1216", 12, 18, 16), ("HF1416", 14, 20, 16),
                           ("HF1616", 16, 22, 16), ("HF2016", 20, 26, 16), ("HF2520", 25, 32, 20)):
        p = Part(f"One-way clutch bearing {name}", B, "One-way bearings", f"Drawn-cup roller clutch {name}: turns freely one way and locks "
                 f"the other (ratchets, free-wheels, anti-reverse). Shaft Ø{d}, housing Ø{D}, width {Cw} mm. An arrow on the cup shows the "
                 f"free direction.", "standard", f"housing Ø{D} N7 press fit; shaft Ø{d} h6 hardened", f"one way clutch bearing freewheel sprag {name.lower()}",
                 pid=f"oneway-{name.lower()}")
        p.ring(D, D - 0.8, Cw, (0, 0, 0), "steel", "Cup")
        p.ring(D - 0.8, d, Cw - 0.6, (0, 0, 0.3), "black", "Clutch")
        p.cut(D * 0.25, 0.6, 0.2, (0, -D / 2 + 0.3, Cw - 0.1), center=True)
        out.append(p)
    # sintered bronze plain bushings, sleeve and flanged (ISO 2795)
    for d, D, Ls, Df, tf in ((3, 6, 6, 9, 1.5), (4, 8, 8, 12, 2), (5, 8, 8, 11, 1.5), (6, 10, 10, 14, 2), (8, 12, 12, 16, 2), (10, 16, 16, 22, 3),
                             (12, 18, 16, 24, 3), (15, 21, 20, 27, 3), (16, 22, 20, 28, 3), (20, 26, 25, 32, 3)):
        for fl in (False, True):
            kind = "flanged" if fl else "sleeve"
            p = Part(f"Bronze bushing {kind} {d} × {D} × {Ls}", B, "Plain bushings", f"Oil-impregnated sintered bronze {kind} bushing "
                     f"(ISO 2795): bore {d}, outside {D}, length {Ls} mm{f', flange Ø{Df} × {tf}' if fl else ''}. Needs no grease; fine for "
                     f"slow pivots and slides.", "standard", f"housing Ø{D} H7 (press, then the bore closes about 0.01 mm); shaft Ø{d} f7",
                     f"bushing bronze plain bearing oilite sleeve {kind} {d}mm", pid=f"bushing-bronze-{kind}-{d}x{D}x{Ls}")
            p.ring(D, d, Ls, (0, 0, 0), "brass", "Bushing")
            if fl:
                p.ring(Df, d, tf, (0, 0, Ls), "brass", "Flange")
            out.append(p)
    # polymer plain bearings (iglidur-style), sleeve and flanged
    for d, D, Df, tf, Ls in ((3, 4.5, 7.5, 0.75, 4), (4, 5.5, 9.5, 0.75, 6), (5, 7, 11, 1, 6), (6, 8, 12, 1, 8), (8, 10, 15, 1, 10),
                             (10, 12, 18, 1, 10), (12, 14, 20, 1, 12), (16, 18, 24, 1, 15), (20, 23, 30, 1.5, 20)):
        for fl in (False, True):
            kind = "flanged" if fl else "sleeve"
            p = Part(f"Polymer bushing {kind} {d} × {_g(D)} × {Ls}", B, "Plain bushings", f"Self-lubricating polymer plain bearing "
                     f"(iglidur-style), {kind}: bore {d}, outside {_g(D)}, length {Ls} mm. Quiet, dry-running, good on aluminium and steel shafts; "
                     f"about 80 °C continuous.", "typical", f"housing Ø{_g(D)} H7; shaft Ø{d} h9", f"bushing polymer plastic igus iglidur plain bearing {kind} {d}mm",
                     pid=f"bushing-polymer-{kind}-{d}x{_g(D)}x{Ls}")
            p.ring(D, d, Ls, (0, 0, 0), "white", "Bushing")
            if fl:
                p.ring(Df, d, tf, (0, 0, Ls), "white", "Flange")
            out.append(p)
    # spherical plain bearings GE..E/ES (ISO 12240-1)
    for name, d, D, Bw, Cw, dk in (("GE6E", 6, 14, 6, 4, 10), ("GE8E", 8, 16, 8, 5, 13), ("GE10E", 10, 19, 9, 6, 16), ("GE12E", 12, 22, 10, 7, 18),
                                   ("GE15ES", 15, 26, 12, 9, 22), ("GE17ES", 17, 30, 14, 10, 25), ("GE20ES", 20, 35, 16, 12, 29), ("GE25ES", 25, 42, 20, 16, 35.5)):
        p = Part(f"Spherical plain bearing {name}", B, "Spherical plain bearings", f"Spherical plain bearing {name} (ISO 12240-1): bore {d}, "
                 f"outside {D}, inner ring width {Bw}, outer ring width {Cw} mm, ball Ø{dk}. Takes misalignment of a few degrees.", "standard",
                 f"housing Ø{D} M7; shaft Ø{d} m6", f"spherical plain bearing ge rod end joint misalignment {name.lower()}", pid=f"sph-{name.lower()}")
        p.ring(D, dk * 0.95, Cw, (0, 0, (Bw - Cw) / 2), "steel", "Outer ring")
        prof = [(d / 2, 0), (dk / 2 * math.cos(math.asin(min(0.99, (Bw / 2) / (dk / 2)))), 0)]
        prof += [(dk / 2 * math.cos(math.asin(max(-0.99, min(0.99, (zz - Bw / 2) / (dk / 2))))), zz) for zz in [Bw * i / 8 for i in range(1, 8)]]
        prof += [(dk / 2 * math.cos(math.asin(min(0.99, (Bw / 2) / (dk / 2)))), Bw), (d / 2, Bw)]
        p.revolve(prof, (0, 0, 0), "metal", "Inner ring")
        out.append(p)
    # tapered roller bearings (ISO 355) and angular contact ball bearings
    for name, d, D, Tt in (("30202", 15, 35, 11.75), ("30203", 17, 40, 13.25), ("30204", 20, 47, 15.25), ("30205", 25, 52, 16.25),
                           ("30206", 30, 62, 17.25), ("32005", 25, 47, 15), ("32006", 30, 55, 17)):
        p = Part(f"Tapered roller bearing {name}", B, "Tapered roller bearings", f"Tapered roller bearing {name}: bore {d}, outside {D}, "
                 f"width {Tt} mm. Takes radial and one-way axial load; use in pairs, adjusted against each other (wheel hubs, spindles).",
                 "standard", f"shaft Ø{d} k5, housing Ø{D} J7", f"bearing tapered roller cone cup {name}", pid=f"taper-{name}")
        p.ring(D, D - (D - d) * 0.35, Tt * 0.85, (0, 0, 0), "steel", "Cup")
        p.revolve([(d / 2, 0), (d / 2 + (D - d) * 0.3, 0), (d / 2 + (D - d) * 0.42, Tt * 0.9), (d / 2 + (D - d) * 0.32, Tt), (d / 2, Tt)],
                  (0, 0, 0), "metal", "Cone")
        p.revolve([(d / 2 + (D - d) * 0.3, Tt * 0.12), (D / 2 - (D - d) * 0.16, Tt * 0.12), (D / 2 - (D - d) * 0.2, Tt * 0.82),
                   (d / 2 + (D - d) * 0.4, Tt * 0.82)], (0, 0, 0), "grey", "Rollers")
        out.append(p)
    for name, d, D, Bw in (("7200", 10, 30, 9), ("7201", 12, 32, 10), ("7202", 15, 35, 11), ("7203", 17, 40, 12), ("7204", 20, 47, 14),
                           ("7205", 25, 52, 15), ("3200 (double row)", 10, 30, 14), ("3201 (double row)", 12, 32, 15.9), ("3202 (double row)", 15, 35, 15.9)):
        p = Part(f"Angular contact bearing {name}", B, "Angular contact bearings", f"Angular contact ball bearing {name}: bore {d}, outside {D}, "
                 f"width {Bw} mm. Single row (40°) carries axial load one way and is mounted in pairs; double row (32..) both ways.",
                 "standard", f"shaft Ø{d} k5, housing Ø{D} J6", f"bearing angular contact {name.split()[0]}", pid=f"angular-{name.split()[0]}")
        _bearing(p, d, D, Bw)
        out.append(p)
    # turntables (lazy susan) and ball transfer units
    for inch, a, h in ((3, 76, 8), (4, 102, 8), (6, 152, 8), (9, 229, 9), (12, 305, 9)):
        p = Part(f"Turntable bearing {inch} in ({a} mm)", B, "Turntables", f"Lazy-susan turntable: two {a} mm square steel plates with a ball "
                 f"race, {h} mm high, for slow rotating platforms (displays, camera bases, small robots). Load about {40 * inch} kg.", "typical",
                 "#6 / M3.5 wood screws through each plate; access hole in the top plate to reach the lower screws",
                 "turntable lazy susan swivel plate bearing rotating", pid=f"lazysusan-{inch}in")
        p.box(a, a, 1.2, (-a / 2, -a / 2, 0), "metal", "Base plate")
        p.ring(a * 0.86, a * 0.6, h - 2.4, (0, 0, 1.2), "steel", "Race")
        p.box(a, a, 1.2, (-a / 2, -a / 2, h - 1.2), "metal", "Top plate")
        p.hole(a * 0.55, 3, (0, 0, h - 2))
        out.append(p)
    for name, ball, D, Hh, kind in (("SP-8 press-in", 8, 12.7, 11, "press"), ("CY-15A flange", 15.9, 36, 21.5, "flange"),
                                    ("CY-22A flange", 22, 50, 26, "flange"), ("CY-25A flange", 25.4, 56, 30, "flange"), ("SP-30 stud M8", 30, 45, 40, "stud")):
        p = Part(f"Ball transfer unit {name}", B, "Ball transfer units", f"Ball transfer unit, Ø{ball} mm main ball on small balls, rolls a "
                 f"load any direction (conveyor tables, robot skids). Ball top {Hh} mm above the mounting face (z = 0).", "typical",
                 "press into a Ø{0} hole".format(D) if kind == "press" else ("M8 stud" if kind == "stud" else "3 × M5 on the flange"),
                 "ball transfer unit caster omni roller conveyor", pid=f"ballxfer-{name.split()[0].lower()}")
        if kind == "flange":
            p.prism(_circle(D / 2, 36), 2.5, 0, "steel", "Flange")
            p.cyl(ball * 1.35, Hh - ball * 0.55, (0, 0, -(Hh * 0.35)), "Z", "steel", "Cup")
        elif kind == "stud":
            p.cyl(D, Hh - ball * 0.5, (0, 0, 0), "Z", "steel", "Cup")
            p.cyl(8, 15, (0, 0, -15), "Z", "steel", "Stud")
        else:
            p.cyl(D, Hh - ball * 0.6, (0, 0, -(Hh - ball * 0.6) + 1), "Z", "steel", "Cup")
            p.cyl(D + 2, 1, (0, 0, 0), "Z", "steel", "Lip")
        p.sphere(ball, (0, 0, Hh - ball / 2), "metal", "Ball")
        out.append(p)
    return out


# ============================================================================== joints and linkages
def joints():
    out = []
    # rod ends ISO 12240-4 series E (SI = female, SA = male), right-hand thread
    RE = ((5, "M5", 8, 18, 27, 9, 10, 33, 19), (6, "M6", 9, 20, 30, 10, 12, 36, 21), (8, "M8", 12, 24, 36, 12.5, 16, 42, 25),
          (10, "M10", 14, 28, 43, 15, 20, 48, 28), (12, "M12", 16, 32, 50, 17.5, 22, 54, 32), (16, "M16", 21, 42, 64, 22, 28, 66, 36),
          (20, "M20×1.5", 25, 50, 77, 27.5, 33, 78, 43))
    for d, th, Bw, d2, h, sd, tl, h_m, tl_m in RE:
        for male in (False, True):
            name = f"Rod end {'SA' if male else 'SI'}{d} T/K ({'male' if male else 'female'} {th})"
            hh = h_m if male else h
            p = Part(name, J, "Rod ends", f"Rod end (heim joint) ISO 12240-4 series E, bore {d} mm, ball width {Bw} mm, head Ø{d2}, "
                     f"{'male' if male else 'female'} thread {th} right hand; {hh} mm from the ball centre to the end of the shank. Ball centre at "
                     f"the origin, bore on Z, shank along -X.", "standard", f"bolt Ø{d} through the ball; lock nut on the thread",
                     f"rod end heim joint spherical bearing linkage {th.lower()} {'sa' if male else 'si'}{d}", pid=f"rodend-{'sa' if male else 'si'}{d}")
            p.cyl(d2, Bw * 0.75, (0, 0, -Bw * 0.375), "Z", "steel", "Head")
            p.sphere(min(d2 * 0.62, d * 1.7), (0, 0, 0), "metal", "Ball")
            p.hole(d, Bw * 2, (0, 0, -Bw))
            neck = hh - (tl_m if male else 0) - d2 / 2
            p.cyl(sd, neck + d2 * 0.2, (-d2 / 2 - neck, 0, 0), "X", "steel", "Shank")
            if male:
                p.cyl(float(th.split("×")[0][1:]), tl_m, (-hh, 0, 0), "X", "steel", "Thread")
            else:
                p.hole(float(th.split("×")[0][1:]) * 0.85, tl, (-hh - 0.01, 0, 0), axis="X")
            out.append(p)
    # angle joints DIN 71802 (ball socket + ball stud)
    for size, ball, th, Dh, Lh, stud in ((10, 10, "M6", 15, 22, 8), (13, 13, "M8", 19, 28, 10), (16, 16, "M10", 23, 34, 13), (19, 19, "M12", 27, 40, 15)):
        p = Part(f"Angle joint DIN 71802 size {size} ({th})", J, "Angle joints", f"Angle joint DIN 71802 CS {size}: Ø{ball} ball stud in a "
                 f"socket with a {th} female thread, spring clip retainer. For gas springs, linkages and push rods. Ball centre at the origin; "
                 f"socket thread along -X, stud thread down -Z.", "standard", f"stud {th} into the lever; socket on the rod's {th} thread",
                 f"angle joint ball socket din71802 linkage {th.lower()}", pid=f"anglejoint-{size}")
        # the socket first, opened underneath, so the cut leaves the ball and stud alone
        p.sphere(Dh, (0, 0, ball * 0.1), "steel", "Socket")
        p.cut(Dh + 2, Dh + 2, Dh, (0, 0, -Dh * 0.7), center=True)
        p.cyl(Dh * 0.75, Lh - Dh / 2, (-Lh, 0, 0), "X", "steel", "Socket shank")
        p.hole(float(th[1:]) * 0.85, Lh * 0.5, (-Lh - 0.01, 0, 0), axis="X")
        p.sphere(ball, (0, 0, 0), "metal", "Ball")
        p.cyl(ball * 0.6, stud * 0.9, (0, 0, -ball / 2 - stud * 0.6), "Z", "steel", "Neck")
        p.hexagon(ball * 1.1, ball * 0.35, (0, 0, -ball / 2 - ball * 0.35 - 0.5), "steel", "Stud hex")
        p.cyl(float(th[1:]), stud, (0, 0, -ball / 2 - ball * 0.35 - 0.5 - stud), "Z", "steel", "Stud thread")
        out.append(p)
    # clevises DIN 71752 with pins
    for th, b, g, Lc, w in (("M4", 4, 8, 21, 8), ("M5", 5, 10, 26, 10), ("M6", 6, 12, 31, 12), ("M8", 8, 16, 42, 16), ("M10", 10, 20, 52, 20),
                            ("M12", 12, 24, 62, 24), ("M16", 16, 32, 83, 32)):
        d = float(th[1:])
        p = Part(f"Clevis DIN 71752 G{_g(d)}×{g} ({th})", J, "Clevises", f"Fork head (clevis) DIN 71752 G {_g(d)} × {g}: {th} female thread, slot "
                 f"{b} mm wide and {g} mm deep, pin Ø{_g(d)} with spring clip, body {w} mm wide, {Lc} mm long. For cylinder rods and linkages. "
                 f"Pin axis on Y through the origin, thread end along -X.", "standard", f"slot takes a {b} mm tongue; pin Ø{_g(d)}",
                 f"clevis fork head yoke din71752 pneumatic cylinder {th.lower()}", pid=f"clevis-g{_g(d)}x{g}")
        t = w * 0.8
        p.box(Lc - d, t, w, (-(Lc - d), -t / 2, -w / 2), "steel", "Body")
        p.cyl(w, t, (0, -t / 2, 0), "Y", "steel", "Nose")
        p.cut(g + d, b, w + 2, (-(g + d) / 2 + d / 2, 0, 0), center=True)
        p.cyl(d, t + 4, (0, -t / 2 - 2, 0), "Y", "metal", "Pin")
        p.hole(d * 0.85, Lc * 0.45, (-Lc - 0.01, 0, 0), axis="X")
        out.append(p)
    # universal joints DIN 808 (single, plain bearing)
    for d, D, Lu in ((6, 16, 40), (8, 16, 40), (10, 22, 52), (12, 25, 58), (16, 32, 74), (20, 40, 92)):
        p = Part(f"Universal joint DIN 808 Ø{d}", J, "Universal joints", f"Single cardan joint DIN 808, bore Ø{d} both ends, body Ø{D}, length "
                 f"{Lu} mm, up to 45° bend. Two in series (same phase) give constant velocity. Axis on Z from z = 0.", "standard",
                 f"pin or set screw through each hub, Ø{d} shaft", f"universal joint cardan u-joint din808 knuckle {d}mm", pid=f"ujoint-{d}")
        hub = Lu * 0.32
        p.cyl(D, hub, (0, 0, 0), "Z", "steel", "Hub A")
        p.cyl(D, hub, (0, 0, Lu - hub), "Z", "steel", "Hub B")
        p.box(D * 0.6, D, Lu - 2 * hub + D * 0.5, (0, 0, Lu / 2), "steel", "Fork A", center=True)
        p.box(D, D * 0.6, Lu - 2 * hub + D * 0.5, (0, 0, Lu / 2), "steel", "Fork B", center=True)
        p.box(D * 0.55, D * 0.55, D * 0.55, (0, 0, Lu / 2), "metal", "Cross", center=True)
        p.hole(d, hub + 0.5, (0, 0, -0.1))
        p.hole(d, hub + 0.5, (0, 0, Lu - hub - 0.4))
        out.append(p)
    # gas springs: body Ø / rod Ø, stroke; M8 threads with eyelets
    for Db, dr, F_ in ((15, 6, "50–400"), (18, 8, "100–650"), (22, 10, "150–1200")):
        for stroke in (50, 80, 100, 150, 200, 250, 300):
            if Db == 15 and stroke > 200:
                continue
            ext = 2 * stroke + (60 if Db == 15 else 75 if Db == 18 else 90)
            p = Part(f"Gas spring Ø{Db}/{dr} stroke {stroke}", J, "Gas springs", f"Gas spring (strut), body Ø{Db}, rod Ø{dr}, stroke {stroke} mm, "
                     f"{ext} mm eye to eye extended, {ext - stroke} mm compressed; force {F_} N to order. Mount rod down so the oil seal stays "
                     f"wet. Eye centres on Z: z = 0 and z = {ext} (extended).", "typical", "M8 eyelets Ø8.2 or 10 mm ball sockets (DIN 71802)",
                     f"gas spring strut lift support damper lid {Db}mm", pid=f"gasspring-{Db}-{stroke}")
            body = stroke + (ext - 2 * stroke) * 0.55
            p.cyl(16, 4, (0, -2, 0), "Y", "steel", "Eye A")
            p.hole(8.2, 6, (0, -3, 0), axis="Y")
            p.cyl(Db, body, (0, 0, 8), "Z", "black", "Body")
            p.cyl(dr, ext - body - 16, (0, 0, 8 + body), "Z", "metal", "Rod")
            p.cyl(16, 4, (0, -2, ext), "Y", "steel", "Eye B")
            p.hole(8.2, 6, (0, -3, ext), axis="Y")
            out.append(p)
    # industrial shock absorbers (adjustable, threaded body)
    for th, pitch, stroke, Lb, stop in (("M8×1", 1, 6, 42, 10), ("M10×1", 1, 8, 50, 12), ("M12×1", 1, 10, 60, 14), ("M14×1.5", 1.5, 12, 70, 16),
                                        ("M20×1.5", 1.5, 16, 90, 22), ("M25×1.5", 1.5, 25, 120, 28)):
        d = float(th[1:].split("×")[0])
        p = Part(f"Shock absorber {th} stroke {stroke}", J, "Shock absorbers", f"Industrial hydraulic shock absorber, threaded body {th}, "
                 f"stroke {stroke} mm, body {Lb} mm, with stop collar and two lock nuts. Stops a moving carriage without bounce. Rod tip up "
                 f"+Z, body down from z = 0.", "typical", f"tapped {th} hole or two lock nuts through a Ø{d + 0.5:g} hole",
                 f"shock absorber damper stopper hydraulic end stop {th.split('×')[0].lower()}", pid=f"shock-{th.split('×')[0].lower()}-{stroke}")
        p.cyl(d, Lb, (0, 0, -Lb), "Z", "steel", "Body")
        p.cyl(d * 0.4, stroke + 2, (0, 0, 0), "Z", "metal", "Rod")
        p.cyl(stop, 3, (0, 0, stroke + 1), "Z", "black", "Button")
        p.hexagon(d * 1.4, d * 0.4, (0, 0, -d * 0.4 - 3), "steel", "Lock nut")
        out.append(p)
    # rotary dampers (gear type)
    for name, D, Hh, m, z, torque in (("small", 12, 9, 0.5, 11, "0.2–1 N·cm"), ("medium", 20, 11, 0.6, 12, "1–5 N·cm"), ("large", 28, 14, 0.8, 12, "5–20 N·cm")):
        p = Part(f"Rotary damper gear type {name}", J, "Dampers", f"Viscous rotary damper with a module {m} gear ({z} teeth): slows a lid or "
                 f"flap through a rack or gear, {torque}. Two-ear flange on z = 0, gear on top.", "typical", "2 screws through the ears",
                 "rotary damper soft close viscous gear", pid=f"rotdamper-{name}")
        p.prism(_stadium(D * 1.9, D * 0.6), 1.5, 0, "black", "Ears")
        p.hole(2.6, 3, (-D * 0.75, 0, -0.5))
        p.hole(2.6, 3, (D * 0.75, 0, -0.5))
        p.cyl(D, Hh - 4, (0, 0, 0), "Z", "black", "Housing")
        p.prism(gear_outline(m, z, steps=2), 3.5, Hh - 4 + 0.5, "white", "Gear")
        out.append(p)
    return out


# ============================================================================== handles, knobs, clamps
def handles_clamps():
    out = []
    # star knobs DIN 6336 (female thread insert)
    for d1, th, h1, d2 in ((25, "M5", 15, 12), (32, "M6", 19, 15), (40, "M8", 22, 18), (50, "M10", 26, 22), (63, "M12", 32, 26)):
        p = Part(f"Star knob DIN 6336 Ø{d1} ({th} female)", H, "Knobs", f"Five-lobe star knob DIN 6336, Ø{d1} mm, {h1} mm high, steel {th} "
                 f"threaded insert. Underside on z = 0.", "standard", f"on a {th} stud or threaded rod", f"knob star grip din6336 clamping {th.lower()}",
                 pid=f"starknob-{d1}")
        R_ = d1 / 2
        pts = []
        for i in range(60):
            a = 2 * math.pi * i / 60
            r = R_ * (0.78 + 0.22 * math.cos(5 * a))
            pts.append((r * math.cos(a), r * math.sin(a)))
        p.prism(pts, h1 * 0.55, 0, "black", "Grip")
        p.cone(d2 * 1.15, d2, h1 * 0.45, (0, 0, h1 * 0.55), "black", "Hub")
        p.hole(float(th[1:]) * 0.85, h1 * 0.8, (0, 0, -0.1))
        out.append(p)
    # ball knobs DIN 319
    for d1, th in ((16, "M4"), (20, "M5"), (25, "M6"), (32, "M8"), (40, "M10"), (50, "M12")):
        p = Part(f"Ball knob DIN 319 Ø{d1} ({th})", H, "Knobs", f"Ball knob DIN 319 form E, Ø{d1} mm, {th} threaded insert, for levers and "
                 f"cranks.", "standard", f"on a {th} thread", f"knob ball lever din319 {th.lower()}", pid=f"ballknob-{d1}")
        p.cone(d1 * 0.55, d1 * 0.45, d1 * 0.35, (0, 0, 0), "black", "Neck")
        p.sphere(d1, (0, 0, d1 * 0.35 + d1 * 0.42), "black", "Ball")
        p.hole(float(th[1:]) * 0.85, d1 * 0.6, (0, 0, -0.1))
        out.append(p)
    # adjustable clamping levers (male and female)
    for th, Ll, Hh, male_len in (("M5", 45, 25, 16), ("M6", 63, 32, 20), ("M8", 78, 38, 25), ("M10", 92, 45, 30)):
        for male in (False, True):
            p = Part(f"Clamping lever {th} {'male' if male else 'female'} ({Ll} mm)", H, "Clamping levers",
                     f"Adjustable (ratchet) clamping lever, {Ll} mm long: pull up and turn back to re-index, so it clamps where there is no room "
                     f"to turn a full circle. {'Male ' + th + ' × ' + str(male_len) + ' stud' if male else th + ' female insert'}.", "typical",
                     f"{th}", f"clamping lever adjustable handle ratchet {th.lower()}", pid=f"clamplever-{th.lower()}-{'m' if male else 'f'}")
            hub = float(th[1:]) * 2.6
            p.cyl(hub, Hh * 0.55, (0, 0, 0), "Z", "black", "Hub")
            p.side_prism([(0, Hh * 0.2), (Ll * 0.8, Hh * 0.55), (Ll * 0.8, Hh * 0.9), (0, Hh * 0.55)], hub * 0.55, "black", "Lever")
            p.cyl(hub * 0.6, Hh * 0.35, (Ll * 0.78, 0, Hh * 0.55), "Z", "black", "Lever end")
            if male:
                p.cyl(float(th[1:]), male_len, (0, 0, -male_len), "Z", "steel", "Stud")
            else:
                p.hole(float(th[1:]) * 0.85, Hh * 0.5, (0, 0, -0.1))
            out.append(p)
    # pull handles (U), aluminium
    for c, th, Hh, dh in ((64, "M4", 25, 8), (96, "M5", 30, 10), (128, "M5", 32, 10), (160, "M6", 35, 12), (192, "M6", 38, 12)):
        p = Part(f"Pull handle {c} mm centres", H, "Handles", f"Aluminium U pull handle, {c} mm hole centres, {Hh} mm high, Ø{dh} bar, "
                 f"{th} female threads in the feet (screws from behind). Feet on z = 0 at x = 0 and x = {c}.", "typical",
                 f"2 × {th} from behind, holes Ø{float(th[1:]) + 0.5:g}", "handle pull grip u bar cabinet enclosure", pid=f"pullhandle-{c}")
        p.cyl(dh, Hh, (0, 0, 0), "Z", "alu", "Leg A")
        p.cyl(dh, Hh, (c, 0, 0), "Z", "alu", "Leg B")
        p.cyl(dh, c + dh, (-dh / 2, 0, Hh - dh / 2), "X", "alu", "Bar")
        p.hole(float(th[1:]) * 0.85, 10, (0, 0, -0.1))
        p.hole(float(th[1:]) * 0.85, 10, (c, 0, -0.1))
        out.append(p)
    # handwheels DIN 950 (3 spokes), optional revolving handle
    for d1, hub_d, hub_l, rim, bore in ((80, 22, 26, 14, 8), (100, 26, 30, 16, 10), (125, 30, 34, 18, 12), (160, 36, 40, 20, 14), (200, 40, 45, 22, 16)):
        for crank in (False, True):
            p = Part(f"Handwheel DIN 950 Ø{d1}{' with handle' if crank else ''}", H, "Handwheels",
                     f"Three-spoke handwheel DIN 950, Ø{d1} mm, hub Ø{hub_d} × {hub_l}, rim {rim} mm{', revolving handle on the rim' if crank else ''}. "
                     f"Axis on Z, hub from z = 0.", "standard", f"bore Ø{bore} H7 with keyway or cross pin", f"handwheel hand wheel crank din950 {d1}mm",
                     pid=f"handwheel-{d1}{'-crank' if crank else ''}")
            p.torus(d1 - rim, rim, (0, 0, hub_l * 0.75), "grey", "Rim")
            p.cyl(hub_d, hub_l, (0, 0, 0), "Z", "grey", "Hub")
            sp = p.box(d1 / 2 - rim / 2 - hub_d / 2 + 2, rim * 0.55, rim * 0.6, (hub_d / 2 - 1, -rim * 0.275, hub_l * 0.75 - rim * 0.3), "grey", "Spoke")
            _circular(p, sp, 3)
            p.hole(bore, hub_l + 1, (0, 0, -0.5))
            if crank:
                p.cyl(rim * 1.3, d1 * 0.45, (d1 / 2 - rim / 2, 0, hub_l * 0.75 + rim / 2), "Z", "black", "Handle")
            out.append(p)
    # toggle clamps
    for name, kind, hold, base, Hh in (("GH-101-A", "vertical", 90, (26, 52), 60), ("GH-101-D", "vertical", 225, (40, 72), 95),
                                       ("GH-201-B", "horizontal", 90, (27, 40), 30), ("GH-201-E", "horizontal", 230, (33, 52), 38),
                                       ("GH-301-AM", "push-pull", 135, (22, 50), 30), ("GH-305-E", "push-pull", 380, (32, 70), 45),
                                       ("GH-40323", "latch", 340, (36, 64), 28)):
        p = Part(f"Toggle clamp {name} ({kind})", H, "Toggle clamps", f"Quick-release toggle clamp {name}, {kind}, holding force about {hold} kg. "
                 f"Over-centre: it stays clamped until the handle is pulled. Base {base[0]} × {base[1]} mm on z = 0.", "typical",
                 "4 × M5 or M6 through the base; spindle M6–M10 with a rubber tip", f"toggle clamp quick release jig fixture {kind} {name.lower()}",
                 pid=f"toggle-{name.lower()}")
        bw, bl = base
        p.box(bl, bw, 2.5, (0, -bw / 2, 0), "steel", "Base")
        for x in (bl * 0.15, bl * 0.4):
            for y in (-bw * 0.3, bw * 0.3):
                p.hole(5.5, 4, (x, y, -0.5))
        if kind == "vertical":
            p.box(14, bw * 0.6, Hh * 0.5, (bl * 0.55, -bw * 0.3, 2.5), "steel", "Frame")
            p.box(Hh * 1.2, 8, 6, (bl * 0.55 - Hh * 0.9, -4, Hh * 0.5), "steel", "Arm")
            p.cyl(10, Hh * 0.6, (bl * 0.55 - Hh * 0.8, 0, Hh * 0.5 - Hh * 0.6 + 6), "Z", "black", "Spindle tip")
            p.box(10, 10, Hh * 0.9, (bl * 0.75, -5, Hh * 0.5), "red", "Handle")
        elif kind == "horizontal":
            p.box(14, bw * 0.6, Hh * 0.6, (bl * 0.6, -bw * 0.3, 2.5), "steel", "Frame")
            p.box(Hh * 2.0, 8, 6, (bl * 0.6 - Hh * 1.6, -4, Hh * 0.6 - 3), "steel", "Arm")
            p.cyl(10, Hh * 0.5, (bl * 0.6 - Hh * 1.4, 0, Hh * 0.6 - 3 - Hh * 0.5), "Z", "black", "Spindle tip")
            p.box(Hh * 2.2, 10, 10, (bl * 0.7, -5, Hh * 0.5), "red", "Handle")
        elif kind == "push-pull":
            p.box(bl * 0.8, bw * 0.6, Hh * 0.5, (0, -bw * 0.3, 2.5), "steel", "Body")
            p.cyl(Hh * 0.35, bl * 0.9, (-bl * 0.6, 0, Hh * 0.4), "X", "metal", "Plunger")
            p.box(10, 10, Hh * 1.4, (bl * 0.8, -5, 2.5), "red", "Handle")
        else:
            p.box(bl * 0.6, bw * 0.7, Hh * 0.5, (0, -bw * 0.35, 2.5), "steel", "Body")
            p.box(bl * 0.9, 6, 3, (bl * 0.5, -3, Hh * 0.4), "steel", "U-hook")
            p.box(bl * 0.7, 10, 8, (bl * 0.2, -5, Hh * 0.6), "red", "Handle")
            p.box(20, bw * 0.6, 2.5, (bl * 1.4, -bw * 0.3, 0), "steel", "Catch plate")
        out.append(p)
    # latches, catches, cam locks
    for name, Lt, W, Hh in (("Draw latch small", 45, 18, 10), ("Draw latch medium", 70, 28, 14), ("Draw latch large", 100, 38, 18)):
        p = Part(name, H, "Latches and catches", f"{name}: over-centre spring-free toggle latch with keeper, {Lt} mm closed, {W} mm wide. "
                 "Pulls a lid tight against a gasket. Base on z = 0, keeper at +X.", "typical", "rivets or M3–M5 screws (4 on the latch, 2 on the keeper)",
                 "draw latch toggle latch case lid catch hasp", pid=name.lower().replace(" ", "-"))
        p.box(Lt * 0.55, W, 1.5, (0, -W / 2, 0), "metal", "Base")
        p.box(Lt * 0.5, W * 0.8, Hh * 0.6, (Lt * 0.05, -W * 0.4, 1.5), "metal", "Lever")
        p.box(Lt * 0.45, 2, Hh * 0.25, (Lt * 0.5, -W * 0.35, 2), "steel", "Loop A")
        p.box(Lt * 0.45, 2, Hh * 0.25, (Lt * 0.5, W * 0.35 - 2, 2), "steel", "Loop B")
        p.box(Lt * 0.2, W * 0.8, 1.5, (Lt * 0.85, -W * 0.4, 0), "metal", "Keeper")
        out.append(p)
    for name, Lc, W, Hh, F_ in (("Magnetic catch small", 26, 12, 14, "3 kg"), ("Magnetic catch large", 46, 15, 18, "6 kg")):
        p = Part(name, H, "Latches and catches", f"{name} with its steel strike plate, holding {F_}. Body on z = 0.", "typical", "2 screws",
                 "magnetic catch door latch cabinet magnet", pid=name.lower().replace(" ", "-"))
        p.box(Lc, W, Hh, (-Lc / 2, -W / 2, 0), "white", "Body")
        p.box(Lc * 0.5, W * 0.7, 2, (-Lc * 0.25, -W * 0.35, Hh), "metal", "Pole plates")
        p.box(Lc * 0.7, W * 1.6, 1, (-Lc * 0.35, -W * 0.8, Hh + 6), "steel", "Strike plate")
        out.append(p)
    for Lc in (16, 20, 25, 30):
        p = Part(f"Quarter-turn cam lock {Lc} mm", H, "Latches and catches", f"Quarter-turn cam lock (MS705 style) for a {Lc} mm thick door, "
                 "with key and cam. Barrel through a 19 × 16 mm D-hole, nut behind.", "typical", "D-cut hole 19 × 16 mm",
                 "cam lock quarter turn cabinet enclosure door key", pid=f"camlock-{Lc}")
        p.cyl(22, 3, (0, 0, 0), "Z", "metal", "Face")
        p.cyl(19, Lc + 4, (0, 0, -Lc - 4), "Z", "metal", "Barrel")
        p.box(30, 10, 2, (-5, -5, -Lc - 6), "steel", "Cam")
        out.append(p)
    # hinges
    for Lh in (150, 300, 600, 1000):
        p = Part(f"Piano hinge {Lh} mm", H, "Hinges", f"Continuous (piano) hinge, {Lh} mm long, 32 mm open, 1 mm leaves, Ø2.5 pin; cut to length. "
                 "Lies along X, open flat on z = 0.", "typical", "M3 / #4 countersunk every 50 mm", "hinge piano continuous lid", pid=f"pianohinge-{Lh}")
        p.box(Lh, 14.5, 1, (0, -16, 0), "metal", "Leaf A")
        p.box(Lh, 14.5, 1, (0, 1.5, 0), "metal", "Leaf B")
        p.cyl(3.2, Lh, (0, 0, 0.5), "X", "metal", "Knuckle")
        out.append(p)
    for name, torque, Lh, W in (("Friction hinge 0.5 N·m", 0.5, 32, 40), ("Friction hinge 1 N·m", 1.0, 40, 48), ("Friction hinge 2 N·m", 2.0, 50, 60)):
        p = Part(name, H, "Hinges", f"Constant-torque (positioning) hinge, {torque} N·m: a lid or screen stays at any angle. Leaves {Lh} × {W / 2:g} mm.",
                 "typical", "2 + 2 × M4 countersunk", "hinge friction torque positioning detent lid screen", pid=f"frictionhinge-{_g(torque)}")
        p.box(Lh, W / 2 - 4, 2, (-Lh / 2, -W / 2, 0), "black", "Leaf A")
        p.box(Lh, W / 2 - 4, 2, (-Lh / 2, 4, 0), "black", "Leaf B")
        p.cyl(8, Lh * 0.9, (-Lh * 0.45, 0, 2), "X", "black", "Barrel")
        out.append(p)
    p = Part("Lift-off hinge 50 mm", H, "Hinges", "Lift-off (flag) hinge, 50 mm, steel: the door lifts off its pin. Leaves 50 × 18 × 1.5.", "typical",
             "3 + 3 × M4", "hinge lift off flag removable door", pid="liftoff-hinge-50")
    p.box(25, 18, 1.5, (0, -20, 0), "metal", "Leaf A")
    p.box(25, 18, 1.5, (25, 2, 0), "metal", "Leaf B")
    p.cyl(5, 50, (0, 0, 0.75), "X", "metal", "Knuckles")
    out.append(p)
    return out


# ============================================================================== locating and indexing
def locating():
    out = []
    for th, Ll, ball, F_ in (("M3", 7, 1.5, "1–3"), ("M4", 9, 2.5, "3–8"), ("M5", 12, 3, "5–12"), ("M6", 14, 3.5, "6–15"), ("M8", 16, 5, "10–30"),
                             ("M10", 19, 6, "15–40"), ("M12", 22, 8, "20–60")):
        d = float(th[1:])
        p = Part(f"Ball spring plunger {th} × {Ll}", L, "Spring plungers", f"Slotted ball spring plunger, {th} × {Ll} mm, Ø{ball} ball with "
                 f"{F_} N end force: a detent that clicks into a dimple. Ball tip at z = 0 pointing +Z, body down.", "typical",
                 f"tapped {th}; detent: Ø{ball * 0.8:g} cone or hole in the moving part", f"spring plunger ball detent indexing {th.lower()}",
                 pid=f"ballplunger-{th.lower()}")
        p.cyl(d, Ll, (0, 0, -Ll - ball * 0.3), "Z", "steel", "Body")
        p.sphere(ball, (0, 0, -ball / 2), "metal", "Ball")
        p.cut(d + 1, d * 0.15, d * 0.3, (0, 0, -Ll - ball * 0.3 + d * 0.15 - 0.01), center=True)
        out.append(p)
    for th, pin, knob, Ll in (("M10×1", 5, 21, 30), ("M12×1.5", 6, 25, 35), ("M16×1.5", 8, 31, 42), ("M20×1.5", 12, 36, 50)):
        d = float(th[1:].split("×")[0])
        p = Part(f"Indexing plunger {th} pin Ø{pin}", L, "Indexing plungers", f"Spring indexing plunger {th}, Ø{pin} pin, Ø{knob} pull knob "
                 f"with rest position (turn 90° to hold it back). Locates a rotating or sliding part in drilled holes. Pin tip at z = 0, knob up "
                 f"+Z.", "typical", f"tapped {th} or nut; index holes Ø{pin} H8", f"indexing plunger pull pin locating detent {th.split('×')[0].lower()}",
                 pid=f"indexplunger-{th.split('×')[0].lower()}")
        p.cyl(pin, 6, (0, 0, 0), "Z", "metal", "Pin")
        p.cyl(d, Ll * 0.55, (0, 0, 6), "Z", "steel", "Body")
        p.hexagon(d * 1.4, d * 0.5, (0, 0, 6 + Ll * 0.55 - d * 0.5), "steel", "Lock nut")
        p.cyl(knob, knob * 0.7, (0, 0, 6 + Ll * 0.55 + 2), "Z", "red", "Knob")
        out.append(p)
    for d in (5, 6, 8, 10, 12, 16):
        for grip in (10, 20, 30, 40):
            if grip < d * 1.5:
                continue
            p = Part(f"Ball lock pin Ø{d} × {grip}", L, "Ball lock pins", f"Quick-release ball lock pin Ø{d}, grip {grip} mm, push-button head: two "
                     f"balls lock it until the button is pressed. Under the head at z = 0, pin down -Z.", "typical",
                     f"hole Ø{d} H11 through both parts", f"ball lock pin quick release push button detent pin {d}mm", pid=f"balllockpin-{d}x{grip}")
            p.cyl(d * 2.6, d * 1.5, (0, 0, 0), "Z", "red", "Handle")
            p.cyl(d * 1.1, d * 0.6, (0, 0, d * 1.5), "Z", "metal", "Button")
            p.cyl(d, grip + d * 0.8, (0, 0, -grip - d * 0.8), "Z", "metal", "Pin")
            for s in (-1, 1):
                p.sphere(d * 0.32, (s * d * 0.42, 0, -grip - d * 0.2), "steel", "Ball")
            out.append(p)
    for d, Ll in ((4, 12), (6, 16), (8, 20), (10, 25), (12, 30)):
        p = Part(f"Locating pin Ø{d} (diamond and round pair)", L, "Locating pins", f"Locating pins Ø{d} g6, a round and a diamond (relieved) pin, "
                 f"{Ll} mm, press-fit shank: locate a part on two holes without over-constraining it.", "typical",
                 f"press holes Ø{d} H7; part holes Ø{d} H7 / slot", f"locating pin diamond pin fixture dowel jig {d}mm", pid=f"locpin-{d}")
        p.cyl(d, Ll, (0, 0, 0), "Z", "metal", "Round pin")
        p.cone(d, d * 0.6, d * 0.3, (0, 0, Ll), "metal", "Round tip")
        p.cyl(d, Ll, (d * 4, 0, 0), "Z", "metal", "Diamond pin")
        p.cut(d, d * 0.35, Ll * 0.6, (d * 4, d * 0.5 + d * 0.0, Ll * 0.7), center=True)
        p.cut(d, d * 0.35, Ll * 0.6, (d * 4, -d * 0.5, Ll * 0.7), center=True)
        out.append(p)
    return out


# ============================================================================== springs
def springs_more():
    out = []
    # extension springs with crossover hooks
    for od, wire, body in ((5, 0.5, 15), (6, 0.6, 20), (8, 0.8, 25), (8, 0.8, 40), (10, 1.0, 30), (10, 1.0, 50), (12, 1.2, 40), (16, 1.6, 60)):
        D = od - wire
        p = Part(f"Extension spring Ø{od} × {body} (wire {_g(wire)})", S, "Extension springs", f"Steel extension spring, OD {od}, wire {_g(wire)}, "
                 f"body {body} mm with a hook each end ({body + 2 * od} mm inside hooks). Coils close-wound with initial tension. Along Z from "
                 f"the first hook.", "typical", "hooks over Ø2–3 pins or posts", "spring extension tension hook coil", pid=f"extspring-{od}x{body}-{_g(wire)}")
        turns = round(body / wire - 1, 2)
        p.coil(D, wire, wire * 1.02, turns, (0, 0, od), "steel", "Body")
        for zc, nm in ((od * 0.5, "Hook A"), (od + body + od * 0.5, "Hook B")):
            p.side_prism([(D / 2 * math.cos(math.radians(a)), zc + D / 2 * math.sin(math.radians(a))) for a in range(0, 360, 15)], wire, "steel", nm)
            p.hole(D - 2 * wire, wire + 1, (0, -wire / 2 - 0.5, zc), axis="Y")
        out.append(p)
    # torsion springs (legs at 90° or 180°)
    for od, wire, turns, leg in ((5, 0.5, 4, 15), (6, 0.6, 5, 20), (8, 0.8, 5, 25), (10, 1.0, 6, 30), (12, 1.2, 6, 35), (16, 1.5, 6, 45)):
        for ang in (90, 180):
            D = od - wire
            p = Part(f"Torsion spring Ø{od} {ang}° (wire {_g(wire)}, legs {leg})", S, "Torsion springs",
                     f"Steel torsion spring, OD {od}, wire {_g(wire)}, {turns} turns, legs {leg} mm at {ang}° free angle. Mount on a Ø{D - wire - 0.8:.1f} "
                     f"mandrel (it closes as it winds up). Axis on Z.", "typical", f"arbor Ø{D - wire - 0.8:.1f}",
                     "spring torsion coil leg hinge return", pid=f"torspring-{od}-{ang}-{_g(wire)}")
            p.coil(D, wire, wire * 1.05, turns, (0, 0, wire / 2), "steel", "Coil")
            p.cyl(wire, leg, (0, D / 2, wire / 2), "X", "steel", "Leg A")
            ztop = wire / 2 + wire * 1.05 * turns
            if ang == 180:
                p.cyl(wire, leg, (-leg, D / 2, ztop), "X", "steel", "Leg B")
            else:
                p.cyl(wire, leg, (D / 2, 0, ztop), "Y", "steel", "Leg B")
            out.append(p)
    # disc springs DIN 2093 series A
    for De, Di, t, l0 in ((8, 4.2, 0.4, 0.6), (10, 5.2, 0.5, 0.75), (12.5, 6.2, 0.7, 1.0), (16, 8.2, 0.9, 1.25), (20, 10.2, 1.1, 1.55),
                          (25, 12.2, 1.5, 1.95), (31.5, 16.3, 1.75, 2.45), (40, 20.4, 2.25, 3.15), (50, 25.4, 3.0, 4.1)):
        p = Part(f"Disc spring DIN 2093 A {_g(De)} × {_g(Di)} × {_g(t)}", S, "Disc springs", f"Disc (Belleville) spring DIN 2093 series A: "
                 f"outside {_g(De)}, inside {_g(Di)}, thickness {_g(t)}, free height {_g(l0)} mm; stiff, short travel ({(l0 - t) * 0.75:.2f} mm at 75 %). "
                 "Stack in series for travel, in parallel for force.", "standard", f"guide on a Ø{_g(Di - 0.2)} bolt", f"disc spring belleville washer din2093 {_g(De)}",
                 pid=f"discspring-{_g(De)}")
        h0 = l0 - t
        p.revolve([(Di / 2, h0), (Di / 2, h0 + t), (De / 2, t), (De / 2, 0)], (0, 0, 0), "steel", "Disc")
        out.append(p)
    # constant-force springs
    for w, F_, dD in ((6, 2.5, 10), (10, 5, 14), (12.7, 10, 18), (19, 20, 25), (25, 40, 32)):
        p = Part(f"Constant-force spring {_g(w)} mm ({F_} N)", S, "Constant-force springs", f"Rolled steel strip spring {_g(w)} mm wide, "
                 f"about {F_} N over its whole extension (counterbalances, cable retractors). Coil Ø{dD} on a drum, tail along +X.", "typical",
                 f"drum Ø{dD * 1.1:.0f}; tail screwed down", "spring constant force negator strip coil counterbalance", pid=f"cfspring-{_g(w)}")
        p.ring(dD, dD * 0.75, w, (0, 0, 0), "steel", "Coil")
        p.box(60, 0.3, w, (0, dD / 2 - 0.3, 0), "steel", "Tail")
        out.append(p)
    # wave springs (crest-to-crest) as stacked rings
    for De, Di, h in ((12, 8, 6), (16, 12, 8), (22, 16, 10), (30, 22, 12), (40, 32, 15)):
        p = Part(f"Wave spring Ø{De} × {h}", S, "Wave springs", f"Crest-to-crest wave spring, OD {De}, ID {Di}, free height {h} mm: the force "
                 f"of a coil spring in half the height (bearing preload, valves).", "typical", f"bore Ø{De + 0.5} / shaft Ø{Di - 0.5}",
                 "wave spring crest preload bearing", pid=f"wavespring-{De}x{h}")
        n = 5
        for i in range(n):
            p.ring(De, Di, h / n * 0.45, (0, 0, h / n * i), "steel", f"Turn {i + 1}")
        out.append(p)
    return out


# ============================================================================== seals and isolation
def seals():
    out = []
    for d1, cs in ((3, 1), (4, 1.5), (5, 1.5), (6, 1.5), (8, 1.5), (8, 2), (10, 2), (12, 2), (14, 2), (15, 2.5), (16, 2), (18, 2.5), (20, 2.5),
                   (22, 2.5), (25, 3), (30, 3), (35, 3), (40, 3), (45, 3.5), (50, 3.5), (60, 4), (80, 4), (100, 5)):
        p = Part(f"O-ring {_g(d1)} × {_g(cs)} NBR", SE, "O-rings (metric)", f"O-ring ISO 3601, inside Ø{_g(d1)}, cross-section {_g(cs)} mm, NBR 70 "
                 f"(oil, water, air; -30 to 100 °C). Lies on the XY plane.", "standard",
                 f"static groove {cs * 1.35:.2f} wide × {cs * 0.75:.2f} deep (25 % squeeze); dynamic {cs * 1.35:.2f} × {cs * 0.85:.2f}",
                 f"o-ring oring seal gasket nbr {_g(d1)}x{_g(cs)}", pid=f"oring-{_g(d1)}x{_g(cs)}")
        p.torus(d1 + cs, cs, (0, 0, cs / 2), "black", "O-ring")
        out.append(p)
    for dash, idi, csi in (("006", 0.114, 0.070), ("008", 0.176, 0.070), ("010", 0.239, 0.070), ("012", 0.364, 0.070), ("014", 0.489, 0.070),
                           ("016", 0.614, 0.070), ("018", 0.739, 0.070), ("110", 0.362, 0.103), ("112", 0.487, 0.103), ("114", 0.612, 0.103),
                           ("116", 0.737, 0.103), ("210", 0.734, 0.139), ("214", 0.984, 0.139), ("218", 1.234, 0.139), ("222", 1.484, 0.139),
                           ("228", 2.234, 0.139), ("325", 1.475, 0.210), ("330", 2.100, 0.210)):
        d1, cs = idi * 25.4, csi * 25.4
        p = Part(f"O-ring AS568-{dash}", SE, "O-rings (AS568)", f"O-ring AS568-{dash}: ID {idi:.3f} in ({d1:.2f} mm), cross-section {csi:.3f} in "
                 f"({cs:.2f} mm), NBR 70.", "standard", f"static groove {cs * 1.35:.2f} wide × {cs * 0.75:.2f} deep", f"o-ring oring as568 {dash}",
                 pid=f"oring-as568-{dash}")
        p.torus(d1 + cs, cs, (0, 0, cs / 2), "black", "O-ring")
        out.append(p)
    for d, D, b in ((6, 16, 7), (8, 16, 5), (8, 22, 7), (10, 22, 7), (12, 22, 7), (12, 24, 7), (15, 24, 7), (15, 30, 7), (17, 30, 7), (20, 32, 7),
                    (20, 35, 7), (25, 35, 7), (25, 40, 7), (30, 42, 7), (30, 47, 7), (35, 47, 7), (40, 52, 7)):
        p = Part(f"Shaft seal {d} × {D} × {b} (TC)", SE, "Shaft seals", f"Radial shaft seal DIN 3760 form AS (TC, double lip with spring), "
                 f"shaft Ø{d}, housing Ø{D}, width {b} mm, NBR. Keeps grease in and dirt out at a rotating shaft. Lip side down (z = 0).", "standard",
                 f"housing bore Ø{D} H8, chamfer 15–30°; shaft Ø{d} h11, Ra 0.2–0.8 µm, ground without lead", f"oil seal shaft seal lip tc din3760 {d}x{D}x{b}",
                 pid=f"oilseal-{d}x{D}x{b}")
        t = (D - d) / 2
        p.revolve([(D / 2 - t * 0.25, 0), (D / 2, 0), (D / 2, b), (d / 2 + t * 0.15, b), (d / 2 + t * 0.15, b - 1.2), (D / 2 - t * 0.25, b - 1.2)],
                  (0, 0, 0), "brown", "Case")
        p.revolve([(d / 2, b * 0.25), (d / 2 + t * 0.2, b * 0.1), (D / 2 - t * 0.25, b * 0.1), (D / 2 - t * 0.25, b * 0.85), (d / 2 + t * 0.35, b * 0.85),
                   (d / 2 + 0.1, b * 0.45)], (0, 0, 0), "brown", "Lip")
        out.append(p)
    for hole, panel, od, idd, Hh in ((6, 1.6, 10, 3.2, 6), (8, 1.6, 12, 4.8, 6.5), (10, 1.6, 14, 6.4, 7), (13, 2, 17.5, 8, 8), (16, 2, 21, 10.5, 9),
                                     (20, 2, 25.5, 13, 10), (25, 2.5, 31, 17, 11)):
        p = Part(f"Rubber grommet for Ø{hole} hole", SE, "Grommets", f"Rubber cable grommet for a Ø{hole} hole in a panel up to {panel} mm, "
                 f"cable through Ø{idd} mm. Panel at z = 0.", "typical", f"panel hole Ø{hole}", "grommet rubber cable bushing edge protection",
                 pid=f"grommet-{hole}")
        gw = panel + 0.2
        p.revolve([(idd / 2, -Hh / 2), (od / 2, -Hh / 2), (od / 2, -gw / 2), (hole / 2, -gw / 2), (hole / 2, gw / 2), (od / 2, gw / 2), (od / 2, Hh / 2),
                   (idd / 2, Hh / 2)], (0, 0, 0), "black", "Grommet")
        out.append(p)
    # anti-vibration mounts
    for D, Hh, th, stud in ((15, 10, "M4", 10), (20, 15, "M6", 15), (25, 20, "M6", 18), (30, 20, "M8", 20), (40, 30, "M8", 23), (50, 30, "M10", 28)):
        for kind in ("MM", "MF", "FF"):
            d = float(th[1:])
            p = Part(f"Anti-vibration mount {D} × {Hh} {th} {kind}", SE, "Anti-vibration mounts",
                     f"Cylindrical rubber mount Ø{D} × {Hh} mm, {th} {'stud both ends' if kind == 'MM' else 'stud one end, thread the other' if kind == 'MF' else 'female both ends'}"
                     f" ({stud} mm studs). Isolates pumps, fans and motors. Rubber from z = 0 to {Hh}.", "typical", f"{th}",
                     f"anti vibration mount rubber isolator damper bobbin {th.lower()} {kind.lower()}", pid=f"avm-{D}x{Hh}-{kind.lower()}")
            p.cyl(D, Hh, (0, 0, 0), "Z", "black", "Rubber")
            p.cyl(D * 0.7, 1, (0, 0, -0.5), "Z", "metal", "Plate A")
            p.cyl(D * 0.7, 1, (0, 0, Hh - 0.5), "Z", "metal", "Plate B")
            if kind[0] == "M":
                p.cyl(d, stud, (0, 0, -stud), "Z", "steel", "Stud A")
            else:
                p.hole(d * 0.85, stud * 0.6, (0, 0, -0.6))
            if kind[1] == "M":
                p.cyl(d, stud, (0, 0, Hh), "Z", "steel", "Stud B")
            else:
                p.hole(d * 0.85, stud * 0.6, (0, 0, Hh - stud * 0.6 + 0.6))
            out.append(p)
    # levelling feet
    for th, Ls, base in (("M6", 30, 30), ("M8", 40, 40), ("M10", 50, 50), ("M12", 60, 60), ("M16", 80, 80)):
        d = float(th[1:])
        p = Part(f"Levelling foot {th} × {Ls} Ø{base}", SE, "Levelling feet", f"Swivel levelling foot, {th} × {Ls} mm stud, Ø{base} base with "
                 f"a non-slip pad, ±10° tilt. Pad on z = 0.", "typical", f"tapped {th} or T-nut in the frame; lock nut", "levelling foot leveling feet swivel machine pad",
                 pid=f"levelfoot-{th.lower()}")
        p.cyl(base, 3, (0, 0, 0), "Z", "black", "Pad")
        p.cone(base, base * 0.55, base * 0.25, (0, 0, 3), "steel", "Base")
        p.sphere(d * 1.6, (0, 0, 3 + base * 0.25), "steel", "Ball")
        p.cyl(d, Ls, (0, 0, 3 + base * 0.25 + d * 0.5), "Z", "steel", "Stud")
        p.hexagon(d * 1.6, d * 0.8, (0, 0, 3 + base * 0.25 + d * 0.5 + 4), "steel", "Nut")
        out.append(p)
    return out


# ============================================================================== cable management
def cables():
    out = []
    CH = ((7, 7, 15, 18, 3), (10, 10, 20, 18, 3.5), (10, 15, 20, 18, 3.5), (10, 20, 20, 28, 3.5), (15, 20, 25, 28, 4),
          (15, 30, 25, 38, 4), (18, 25, 25, 38, 4), (18, 37, 25, 38, 4), (25, 38, 33, 48, 5), (25, 57, 33, 55, 5))
    for hi, wi, pitch, R_, wall in CH:
        for total in (500, 1000):
            ho, wo = hi + 2 * wall, wi + 2 * wall
            run = (total - math.pi * R_) / 2
            n = max(2, int(run // pitch))
            p = Part(f"Cable chain {hi} × {wi} R{R_} ({total} mm)", C, "Cable chains", f"Plastic energy chain (drag chain), inside {hi} × {wi} mm, "
                     f"outside about {ho} × {wo}, pitch {pitch} mm, bend radius R{R_}, {total} mm long ({int(total // pitch)} links), with end "
                     f"brackets. Drawn as a U: lower run on z = 0 along +X, the bend at x = {run:.0f}, upper run back. Travel ≈ 2 × the moving "
                     f"run.", "typical", "end brackets with 2 × M3/M4 each; fill no more than 60 % of the inside",
                     f"cable chain drag chain energy chain carrier igus {hi}x{wi}", pid=f"cablechain-{hi}x{wi}-{total}")
            link = p.box(pitch * 0.92, wo, ho, (0, -wo / 2, 0), "black", "Link")
            p.pattern(link, n, (1, 0, 0), pitch)
            Rc = R_ + ho / 2
            arc = [(run + (R_ + ho) * math.sin(math.radians(a)), Rc - (R_ + ho) * math.cos(math.radians(a))) for a in range(0, 181, 10)]
            arc += [(run + R_ * math.sin(math.radians(a)), Rc - R_ * math.cos(math.radians(a))) for a in range(180, -1, -10)]
            p.side_prism([(x, z - ho / 2 + ho / 2) for x, z in arc], wo, "black", "Bend")
            top = p.box(pitch * 0.92, wo, ho, (run - n * pitch, -wo / 2, 2 * Rc - ho), "black", "Upper link")
            p.pattern(top, n, (1, 0, 0), pitch)
            p.box(pitch, wo + 8, 3, (-pitch, -wo / 2 - 4, 0), "grey", "End bracket A")
            p.box(pitch, wo + 8, 3, (run - n * pitch - pitch, -wo / 2 - 4, 2 * Rc - 3), "grey", "End bracket B")
            out.append(p)
    for s, hole in ((20, 3.5), (25, 4.5), (30, 5)):
        p = Part(f"Cable tie mount {s} × {s}", C, "Cable ties and clips", f"Adhesive-backed cable tie mount {s} × {s} mm with a screw hole Ø{hole}, "
                 "for ties up to 4.8 mm wide.", "typical", f"adhesive or M{hole - 0.5:g} screw", "cable tie mount base adhesive zip tie",
                 pid=f"tiemount-{s}")
        p.box(s, s, 1.5, (-s / 2, -s / 2, 0), "white", "Base")
        p.box(s * 0.4, s * 0.8, 4.5, (-s * 0.2, -s * 0.4, 1.5), "white", "Bridge")
        p.hole(hole, 8, (0, 0, -1))
        out.append(p)
    for d in (4, 6, 8, 10, 12, 16, 20):
        p = Part(f"Cable clip P-clamp Ø{d}", C, "Cable ties and clips", f"Rubber-lined P-clip for a Ø{d} mm cable or tube bundle, one M4 screw.",
                 "typical", "M4 screw", "cable clip p clamp saddle loom rubber", pid=f"pclip-{d}")
        p.ring(d + 3, d, 12, (0, 0, 0), "metal", "Loop")
        p.box(12, 1.5, 12, (d / 2 - 1, -d / 2 - 1.5, 0), "metal", "Tab")
        out.append(p)
    return out


# ============================================================================== stock
def stock():
    out = []
    lengths = (250, 500, 1000)
    def make(name, family, desc, outline, mat, tags, pid):
        for Ls in lengths:
            p = Part(f"{name} × {Ls}", ST, family, f"{desc} {Ls} mm long, standing along Z (cut to length).", "standard", "", tags, pid=f"{pid}-{Ls}")
            p.prism(outline, Ls, 0, mat, "Stock")
            out.append(p)
    for a, t in ((10, 1), (15, 1.5), (20, 1.5), (20, 2), (25, 2), (30, 2), (40, 2), (50, 3)):
        make(f"Aluminium square tube {a} × {a} × {_g(t)}", "Aluminium tube", f"6063-T5 square tube {a} × {a} mm, wall {_g(t)} mm.",
             [[(-a / 2, -a / 2), (a / 2, -a / 2), (a / 2, a / 2), (-a / 2, a / 2)], [(-a / 2 + t, -a / 2 + t), (a / 2 - t, -a / 2 + t), (a / 2 - t, a / 2 - t), (-a / 2 + t, a / 2 - t)]],
             "alu", "tube square aluminium box section", f"alu-sq-{a}x{_g(t)}")
    for a, b, t in ((40, 20, 2), (50, 25, 2), (60, 30, 2)):
        make(f"Aluminium rectangular tube {a} × {b} × {_g(t)}", "Aluminium tube", f"6063-T5 rectangular tube {a} × {b} mm, wall {_g(t)} mm.",
             [[(-a / 2, -b / 2), (a / 2, -b / 2), (a / 2, b / 2), (-a / 2, b / 2)], [(-a / 2 + t, -b / 2 + t), (a / 2 - t, -b / 2 + t), (a / 2 - t, b / 2 - t), (-a / 2 + t, b / 2 - t)]],
             "alu", "tube rectangular aluminium box section", f"alu-rect-{a}x{b}x{_g(t)}")
    for D, t in ((6, 1), (8, 1), (10, 1), (12, 1), (16, 1.5), (20, 2), (25, 2), (30, 2), (40, 2)):
        make(f"Aluminium round tube Ø{D} × {_g(t)}", "Aluminium tube", f"6061-T6 round tube Ø{D} mm, wall {_g(t)} mm.",
             [_circle(D / 2, 48), _circle(D / 2 - t, 48)], "alu", "tube round aluminium pipe", f"alu-rt-{D}x{_g(t)}")
    for a, t in ((15, 1.5), (20, 2), (25, 3), (30, 3), (40, 4), (50, 5)):
        make(f"Aluminium angle {a} × {a} × {_g(t)}", "Aluminium angle and flat", f"6063 equal angle {a} × {a} mm, {_g(t)} mm thick.",
             [(0, 0), (a, 0), (a, t), (t, t), (t, a), (0, a)], "alu", "angle aluminium l profile", f"alu-angle-{a}x{_g(t)}")
    for w, t in ((10, 2), (20, 3), (25, 5), (30, 5), (40, 5), (50, 6), (50, 10)):
        make(f"Aluminium flat bar {w} × {t}", "Aluminium angle and flat", f"6082 flat bar {w} × {t} mm.", [(0, 0), (w, 0), (w, t), (0, t)], "alu",
             "flat bar aluminium strip", f"alu-flat-{w}x{t}")
    for D, d in ((4, 2), (6, 4), (8, 6), (10, 8), (12, 10), (16, 14), (20, 18), (25, 22)):
        make(f"Carbon fibre tube Ø{D} × {d}", "Carbon fibre", f"Roll-wrapped carbon fibre tube, outside Ø{D}, inside Ø{d}.", [_circle(D / 2, 48), _circle(d / 2, 48)],
             "black", "carbon fibre tube cf lightweight", f"cf-tube-{D}x{d}")
    for D in (2, 3, 4, 5, 6, 8):
        make(f"Carbon fibre rod Ø{D}", "Carbon fibre", f"Pultruded carbon fibre rod Ø{D}.", _circle(D / 2, 32), "black", "carbon fibre rod cf", f"cf-rod-{D}")
    for D, t in ((12, 1.5), (16, 1.5), (20, 2), (25, 2)):
        make(f"Stainless round tube Ø{D} × {_g(t)}", "Steel tube", f"304 stainless round tube Ø{D}, wall {_g(t)} mm.", [_circle(D / 2, 48), _circle(D / 2 - t, 48)],
             "metal", "tube stainless steel round", f"ss-rt-{D}x{_g(t)}")
    for a, t in ((20, 1.5), (25, 1.5), (30, 2), (40, 2)):
        make(f"Steel square tube {a} × {a} × {_g(t)}", "Steel tube", f"Mild steel square hollow section {a} × {a}, wall {_g(t)} mm (weldable frames).",
             [[(-a / 2, -a / 2), (a / 2, -a / 2), (a / 2, a / 2), (-a / 2, a / 2)], [(-a / 2 + t, -a / 2 + t), (a / 2 - t, -a / 2 + t), (a / 2 - t, a / 2 - t), (-a / 2 + t, a / 2 - t)]],
             "steel", "tube steel square hollow section shs", f"st-sq-{a}x{_g(t)}")
    return out


# ============================================================================== fluid handling
def fluid():
    out = []
    for th, hose in (("M5", 3), ("M5", 4), ("1/8 BSP", 4), ("1/8 BSP", 6), ("1/4 BSP", 6), ("1/4 BSP", 8), ("1/4 BSP", 10), ("3/8 BSP", 10), ("3/8 BSP", 12),
                     ("1/2 BSP", 12), ("1/2 BSP", 16)):
        tdia = {"M5": 5, "1/8 BSP": 9.73, "1/4 BSP": 13.16, "3/8 BSP": 16.66, "1/2 BSP": 20.96}[th]
        p = Part(f"Hose barb {th} × {hose} mm", F, "Hose barbs and clamps", f"Brass hose barb, {th} male thread to a {hose} mm ID hose. Thread down "
                 "from z = 0, barb up.", "typical", f"tapped {th}; PTFE tape or sealing washer", f"hose barb tail fitting brass {hose}mm", pid=f"barb-{th.split()[0].replace('/', '-')}-{hose}")
        p.cyl(tdia, 6, (0, 0, -6), "Z", "brass", "Thread")
        p.hexagon(max(tdia * 1.3, hose * 1.4), 4, (0, 0, 0), "brass", "Hex")
        for i in range(3):
            p.cone(hose * 1.15, hose * 0.8, hose * 0.9, (0, 0, 4 + i * hose * 0.9), "brass", f"Barb {i + 1}")
        p.hole(max(1.5, hose * 0.6), 30, (0, 0, -6.5))
        out.append(p)
    for lo, hi, band in ((6, 12, 8), (8, 16, 9), (10, 16, 9), (12, 22, 9), (16, 27, 9), (20, 32, 9), (25, 40, 12), (32, 50, 12)):
        p = Part(f"Hose clamp {lo}–{hi} mm", F, "Hose barbs and clamps", f"Worm-drive hose clamp for {lo}–{hi} mm, {band} mm band, stainless.",
                 "typical", "", "hose clamp jubilee worm drive band", pid=f"hoseclamp-{lo}-{hi}")
        D = (lo + hi) / 2
        p.ring(D + 1.4, D, band, (0, 0, 0), "metal", "Band")
        p.box(14, 9, band + 2, (-7, D / 2, -1), "metal", "Housing")
        p.cyl(7, 16, (-8, D / 2 + 5, band / 2), "X", "metal", "Screw")
        out.append(p)
    for name, L_, W, Hh, flow, v, body in (("Peristaltic pump 12 V (3 rollers)", 70, 32, 48, "up to 100 ml/min", "12 V", "pump"),
                                           ("Mini diaphragm pump R385", 90, 40, 35, "1.5–2 l/min", "6–12 V", "diaphragm"),
                                           ("Submersible mini pump 3–6 V", 45, 24, 33, "80–120 l/h", "3–6 V", "submersible"),
                                           ("Brushless water pump 12 V", 80, 52, 50, "240–800 l/h", "12 V", "brushless")):
        p = Part(name, F, "Pumps", f"{name}: {flow} at {v}. Envelope about {L_} × {W} × {Hh} mm, motor along X, ports up.", "typical",
                 "bracket or 2 screws", f"pump water liquid {body} dc", pid=name.lower().split(" (")[0].replace(" ", "-").replace("–", "-"))
        p.cyl(W * 0.8, L_ * 0.55, (0, 0, W * 0.4), "X", "black" if body != "diaphragm" else "metal", "Motor")
        p.cyl(W, L_ * 0.4, (L_ * 0.55, 0, W * 0.45), "X", "white" if body != "submersible" else "black", "Head")
        for y in (-W * 0.2, W * 0.2):
            p.cyl(5, Hh - W * 0.85, (L_ * 0.75, y, W * 0.85), "Z", "white", "Port")
        out.append(p)
    for size, port in (("1/4", 13.16), ("1/2", 20.96)):
        p = Part(f"Solenoid water valve {size} in 12 V", F, "Valves", f"Normally closed plastic solenoid valve, {size} in BSP ports, 12 V DC, "
                 "0.02–0.8 MPa (needs some pressure to open). Flow along X.", "typical", "2 × M4 under the body", "solenoid valve water normally closed 12v",
                 pid=f"solenoidvalve-{size.replace('/', '-')}")
        p.box(60, 30, 28, (-30, -15, 0), "white", "Body")
        p.cyl(port, 14, (-44, 0, 14), "X", "white", "Port A")
        p.cyl(port, 14, (30, 0, 14), "X", "white", "Port B")
        p.box(30, 26, 36, (-15, -13, 28), "black", "Coil")
        out.append(p)
    for d in (4, 6, 8, 10):
        p = Part(f"Inline check valve {d} mm", F, "Valves", f"Inline non-return valve for {d} mm push-in tube (or barb), arrow = flow direction "
                 "(+X).", "typical", "", "check valve non return one way inline", pid=f"checkvalve-{d}")
        p.cyl(d * 1.8, d * 4, (0, 0, 0), "X", "white", "Body")
        p.cyl(d * 1.1, d * 1.5, (-d * 1.5, 0, 0), "X", "white", "Inlet")
        p.cyl(d * 1.1, d * 1.5, (d * 4, 0, 0), "X", "white", "Outlet")
        out.append(p)
    for th, D, Ls in (("M5", 6, 12), ("1/8 BSP", 10, 22), ("1/4 BSP", 14, 30), ("3/8 BSP", 18, 38)):
        p = Part(f"Pneumatic silencer {th}", F, "Pneumatic accessories", f"Sintered bronze exhaust silencer {th}, Ø{D} × {Ls} mm. Thread down from z = 0.",
                 "typical", f"{th} exhaust port", "silencer muffler exhaust pneumatic sintered", pid=f"silencer-{th.split()[0].replace('/', '-')}")
        p.cyl(D * 0.6, 5, (0, 0, -5), "Z", "brass", "Thread")
        p.hexagon(D * 0.9, 3, (0, 0, 0), "brass", "Hex")
        p.cyl(D, Ls - 8, (0, 0, 3), "Z", "brass", "Element")
        out.append(p)
    for tube, th in ((4, "M5"), (6, "1/8"), (8, "1/4"), (10, "3/8")):
        p = Part(f"Flow control valve SL{tube}-{th}", F, "Pneumatic accessories", f"One-touch speed controller (meter-out) for {tube} mm tube on "
                 f"a {th} port: set a cylinder's speed at its port. Thread down from z = 0; elbow body turns 360°.", "typical", f"{th} cylinder port",
                 "flow control speed controller pneumatic meter out", pid=f"flowctrl-sl{tube}")
        p.cyl(tube * 1.3, 6, (0, 0, -6), "Z", "brass", "Thread")
        p.cyl(tube * 2, tube * 2.2, (0, 0, 0), "Z", "black", "Body")
        p.cyl(tube * 1.8, tube * 2.4, (0, 0, tube * 1.1), "X", "black", "Elbow")
        p.cyl(tube * 0.9, tube * 1.6, (0, 0, tube * 2.2), "Z", "metal", "Needle knob")
        out.append(p)
    return out


# ============================================================================== rigging
def rigging():
    out = []
    for th, Lc, Lo in (("M5", 55, 80), ("M6", 75, 110), ("M8", 90, 135), ("M10", 105, 160)):
        d = float(th[1:])
        p = Part(f"Turnbuckle {th} hook-eye", R, "Turnbuckles", f"Turnbuckle DIN 1480-style {th}, hook and eye, {Lc}–{Lo} mm between ends: "
                 "tensions a wire or cable. Along Z.", "typical", "", f"turnbuckle rigging tensioner wire rope {th.lower()}", pid=f"turnbuckle-{th.lower()}")
        body = Lc * 0.55
        p.box(d * 1.2, d * 2.6, body, (0, 0, Lc / 2), "metal", "Frame", center=True)
        p.cyl(d, Lc * 0.2, (0, 0, Lc / 2 + body / 2 - 1), "Z", "metal", "Eye bolt")
        ez = Lc / 2 + body / 2 + Lc * 0.2 + d * 1.2
        p.side_prism([(d * 1.4 * math.cos(math.radians(a)), Lc / 2 + body / 2 + Lc * 0.2 + d * 1.2 + d * 1.4 * math.sin(math.radians(a))) for a in range(0, 360, 20)], d, "metal", "Eye")
        p.hole(d * 1.4, d + 1, (0, -d / 2 - 0.5, ez), axis="Y")
        p.cyl(d, Lc * 0.2, (0, 0, Lc / 2 - body / 2 - Lc * 0.2 + 1), "Z", "metal", "Hook bolt")
        out.append(p)
    for D, rope, bearing in ((20, 2, "624ZZ"), (30, 3, "625ZZ"), (40, 4, "608ZZ"), (50, 5, "608ZZ"), (75, 6, "6201ZZ")):
        p = Part(f"Rope sheave Ø{D} for {rope} mm rope", R, "Sheaves", f"Nylon sheave with a {bearing} bearing, Ø{D} mm, groove for {rope} mm wire "
                 f"or synthetic rope (sheave Ø ≥ 20 × rope Ø for long wire life). Axis on Z.", "typical", f"axle for the {bearing}",
                 f"sheave pulley rope wire cable groove {D}mm", pid=f"sheave-{D}")
        w = rope * 2.4
        g = rope * 0.55
        prof = [(D * 0.15, 0), (D / 2, 0), (D / 2, w / 2 - g)] + \
               [(D / 2 - g * 1.1 * math.cos(math.radians(a)), w / 2 + g * math.sin(math.radians(a))) for a in range(-80, 81, 20)] + \
               [(D / 2, w / 2 + g), (D / 2, w), (D * 0.15, w)]
        p.revolve(prof, (0, 0, 0), "white", "Sheave")
        out.append(p)
    for d, Lr in ((2, 40), (3, 45), (4, 50), (5, 60)):
        p = Part(f"Wire rope clip {d} mm", R, "Turnbuckles", f"Wire rope clip (U-bolt clamp) for {d} mm rope; use three per eye, saddle on the "
                 "live end.", "typical", "", "wire rope clip u bolt clamp cable", pid=f"ropeclip-{d}")
        p.box(d * 4, d * 2.2, d * 1.5, (-d * 2, -d * 1.1, 0), "metal", "Saddle")
        p.cyl(d * 0.9, Lr * 0.4, (-d * 1.3, 0, 0), "Z", "metal", "Leg A")
        p.cyl(d * 0.9, Lr * 0.4, (d * 1.3, 0, 0), "Z", "metal", "Leg B")
        p.cyl(d * 0.9, d * 2.6 + d * 0.9, (-d * 1.75, 0, Lr * 0.4), "X", "metal", "Bow")
        out.append(p)
    return out
