"""Fasteners and hardware: screws, bolts, nuts, washers, inserts, pins, springs, magnets, aluminium
extrusion and its brackets, hinges, feet and cable glands.

Metric fastener heads, nuts and washers follow their ISO/DIN tables (nominal sizes; threads are not
modelled, the shank is the nominal diameter). Extrusion profiles are simplified: outer size, slot
openings and the centre bore are right, the inner pockets are not modelled.
Screws stand with the underside of the head at z = 0 and the shank going down (-Z), as they sit in
a part; nuts and washers lie on z = 0 centred on the origin.
"""
import math

from .build import Part

CAT = "Fasteners and hardware"

# d: (head diameter, head height, hex key)  ISO 4762
SHCS = {2: (3.8, 2, 1.5), 2.5: (4.5, 2.5, 2), 3: (5.5, 3, 2.5), 4: (7, 4, 3), 5: (8.5, 5, 4), 6: (10, 6, 5), 8: (13, 8, 6),
        10: (16, 10, 8), 12: (18, 12, 10)}
# ISO 7380 button head
BHCS = {3: (5.7, 1.65, 2), 4: (7.6, 2.2, 2.5), 5: (9.5, 2.75, 3), 6: (10.5, 3.3, 4), 8: (14, 4.4, 5), 10: (17.5, 5.5, 6)}
# ISO 10642 countersunk
CSK = {3: (6.72, 1.86, 2), 4: (8.96, 2.48, 2.5), 5: (11.2, 3.1, 3), 6: (13.44, 3.72, 4), 8: (17.92, 4.96, 5), 10: (22.4, 6.2, 6)}
# ISO 4017 hex bolt: across flats, head height
HEXB = {4: (7, 2.8), 5: (8, 3.5), 6: (10, 4), 8: (13, 5.3), 10: (16, 6.4), 12: (18, 7.5), 16: (24, 10)}
# ISO 4032 nut: across flats, height
NUT = {2: (4, 1.6), 2.5: (5, 2), 3: (5.5, 2.4), 4: (7, 3.2), 5: (8, 4.7), 6: (10, 5.2), 8: (13, 6.8), 10: (16, 8.4), 12: (18, 10.8),
       14: (21, 12.8), 16: (24, 14.8), 20: (30, 18), 24: (36, 21.5)}
NYLOCK_H = {3: 4, 4: 5, 5: 5, 6: 6, 8: 8, 10: 10, 12: 12, 16: 16}
# ISO 7089 washer: inner, outer, thickness
WASH = {2: (2.2, 5, 0.3), 2.5: (2.7, 6, 0.5), 3: (3.2, 7, 0.5), 4: (4.3, 9, 0.8), 5: (5.3, 10, 1), 6: (6.4, 12, 1.6), 8: (8.4, 16, 1.6),
        10: (10.5, 20, 2), 12: (13, 24, 2.5), 16: (17, 30, 3), 20: (21, 37, 3), 24: (25, 44, 4)}
FENDER = {3: (3.2, 9, 0.8), 4: (4.3, 12, 1), 5: (5.3, 15, 1.2), 6: (6.4, 18, 1.6), 8: (8.4, 24, 2), 10: (10.5, 30, 2.5)}
LENGTHS = [4, 5, 6, 8, 10, 12, 14, 16, 20, 25, 30, 35, 40, 45, 50, 60, 70, 80]


def _m(d):
    return f"M{d:g}"


def _lengths(d, lo=None, hi=None):
    lo = lo if lo is not None else max(3, 1.5 * d)
    hi = hi if hi is not None else min(80, 10 * d)
    return [L for L in LENGTHS if lo <= L <= hi]


def socket_head():
    out = []
    for d, (dk, k, s) in SHCS.items():
        for L in _lengths(d, hi=min(80, 12 * d)):
            p = Part(f"Socket head cap screw {_m(d)} × {L}", CAT, "Socket head cap screws (ISO 4762)",
                     f"{_m(d)} × {L} mm cap screw, {s:g} mm hex key; head Ø{dk:g} × {k:g} mm.", "standard",
                     f"for a Ø{d + 0.4:g} mm clearance hole, Ø{dk + 1:g} mm counterbore {k + 0.3:g} mm deep",
                     f"bolt screw shcs allen cap {_m(d).lower()} iso4762 din912", pid=f"shcs-m{d:g}x{L}")
            p.cyl(dk, k, (0, 0, 0), "Z", "black", "Head")
            p.hex_socket(s, k * 0.6, (0, 0, k))
            p.cyl(d, L, (0, 0, -L), "Z", "black", "Shank")
            out.append(p)
    return out


def button_and_csk():
    out = []
    for d, (dk, k, s) in BHCS.items():
        for L in _lengths(d, hi=min(50, 8 * d)):
            p = Part(f"Button head screw {_m(d)} × {L}", CAT, "Button head screws (ISO 7380)",
                     f"{_m(d)} × {L} mm button head, {s:g} mm hex key.", "standard", f"head Ø{dk:g} × {k:g} mm",
                     f"bolt screw bhcs button {_m(d).lower()} iso7380", pid=f"bhcs-m{d:g}x{L}")
            prof = [(0, 0)] + [(dk / 2 * math.cos(math.radians(a)), k * math.sin(math.radians(a))) for a in range(0, 91, 15)]
            p.revolve(prof, (0, 0, 0), "black", "Head")
            p.hex_socket(s, k * 0.6, (0, 0, k))
            p.cyl(d, L, (0, 0, -L), "Z", "black", "Shank")
            out.append(p)
    for d, (dk, k, s) in CSK.items():
        for L in _lengths(d, lo=max(6, 2 * d), hi=min(60, 8 * d)):
            p = Part(f"Countersunk screw {_m(d)} × {L}", CAT, "Countersunk screws (ISO 10642)",
                     f"{_m(d)} × {L} mm flat head (90°), {s:g} mm hex key; overall length {L} mm including the head.", "standard",
                     f"countersink Ø{dk + 0.5:g} mm × 90°", f"bolt screw csk flat countersunk {_m(d).lower()} iso10642 din7991",
                     pid=f"csk-m{d:g}x{L}")
            p.cone(d, dk, k, (0, 0, -k), "black", "Head")
            p.hex_socket(s, k * 0.7, (0, 0, 0))
            p.cyl(d, L - k, (0, 0, -L), "Z", "black", "Shank")
            out.append(p)
    return out


def hex_bolts_and_set():
    out = []
    for d, (s, k) in HEXB.items():
        for L in _lengths(d, lo=max(10, 2 * d), hi=min(80, 8 * d)):
            p = Part(f"Hex bolt {_m(d)} × {L}", CAT, "Hex bolts (ISO 4017)", f"{_m(d)} × {L} mm hex head, {s:g} mm spanner.", "standard",
                     f"spanner {s:g} mm", f"bolt hex screw {_m(d).lower()} iso4017 din933", pid=f"hexbolt-m{d:g}x{L}")
            p.hexagon(s, k, (0, 0, 0), "steel", "Head")
            p.cyl(d, L, (0, 0, -L), "Z", "steel", "Shank")
            out.append(p)
    for d, key in ((3, 1.5), (4, 2), (5, 2.5), (6, 3), (8, 4)):
        for L in (3, 4, 5, 6, 8, 10, 12, 16):
            if L < d * 0.8 or L > 3 * d + 2:
                continue
            p = Part(f"Set screw {_m(d)} × {L} cup point", CAT, "Set screws (ISO 4029)", f"{_m(d)} × {L} mm grub screw, {key:g} mm key.",
                     "standard", "", f"grub set screw {_m(d).lower()} iso4029 din916", pid=f"set-m{d}x{L}")
            p.cyl(d, L, (0, 0, -L), "Z", "black", "Body")
            p.hex_socket(key, min(L * 0.6, d), (0, 0, 0))
            out.append(p)
    return out


def nuts_and_washers():
    out = []
    for d, (s, m) in NUT.items():
        p = Part(f"Hex nut {_m(d)}", CAT, "Nuts", f"{_m(d)} hex nut, {s:g} mm across flats, {m:g} mm high.", "standard",
                 f"nut trap {s + 0.3:g} mm across flats", f"nut hex {_m(d).lower()} iso4032 din934", pid=f"nut-m{d:g}")
        p.hexagon(s, m, (0, 0, 0), "steel", "Nut", hole=d)
        out.append(p)
    for d, h in NYLOCK_H.items():
        s = NUT[d][0]
        p = Part(f"Nyloc nut {_m(d)}", CAT, "Nuts", f"{_m(d)} self-locking nut with a nylon insert.", "standard", "",
                 f"nut nylock nyloc locknut {_m(d).lower()} iso10511 din985", pid=f"nyloc-m{d:g}")
        p.hexagon(s, h * 0.7, (0, 0, 0), "steel", "Nut", hole=d)
        p.ring(s * 0.95, d, h * 0.3, (0, 0, h * 0.7), "white", "Insert")
        out.append(p)
    for d in (3, 4, 5, 6, 8, 10):
        s, m = NUT[d]
        p = Part(f"Flange nut {_m(d)}", CAT, "Nuts", f"{_m(d)} serrated flange nut.", "standard", "", f"nut flange {_m(d).lower()} din6923",
                 pid=f"flangenut-m{d}")
        p.ring(s * 1.45, d, m * 0.25, (0, 0, 0), "steel", "Flange")
        p.hexagon(s, m, (0, 0, m * 0.25), "steel", "Nut", hole=d)
        out.append(p)
        p = Part(f"Square nut {_m(d)}", CAT, "Nuts", f"{_m(d)} thin square nut (DIN 562).", "standard", f"slot {s + 0.3:g} mm wide",
                 f"nut square {_m(d).lower()} din562", pid=f"sqnut-m{d}")
        p.prism([(-s / 2, -s / 2), (s / 2, -s / 2), (s / 2, s / 2), (-s / 2, s / 2)], 0.33 * d + 0.6, 0, "steel", "Nut", holes=[(0, 0, d)])
        out.append(p)
    for d in (3, 4, 5, 6, 8):
        s, _ = NUT[d]
        p = Part(f"Wing nut {_m(d)}", CAT, "Nuts", f"{_m(d)} wing nut.", "typical", "", f"nut wing butterfly {_m(d).lower()}", pid=f"wingnut-m{d}")
        p.ring(s * 1.2, d, d * 1.4, (0, 0, 0), "steel", "Hub")
        p.box(d * 5, d * 0.6, d * 1.8, (0, 0, d * 0.9 + 0.2), "steel", "Wings", center=True)
        out.append(p)
    for d, (d1, d2, h) in WASH.items():
        p = Part(f"Washer {_m(d)}", CAT, "Washers", f"Flat washer for {_m(d)}: Ø{d1:g}/{d2:g} × {h:g} mm.", "standard", "",
                 f"washer flat {_m(d).lower()} iso7089 din125", pid=f"washer-m{d:g}")
        p.ring(d2, d1, h, (0, 0, 0), "steel", "Washer")
        out.append(p)
    for d, (d1, d2, h) in FENDER.items():
        p = Part(f"Fender washer {_m(d)}", CAT, "Washers", f"Large (fender) washer for {_m(d)}: Ø{d1:g}/{d2:g} × {h:g} mm.", "standard", "",
                 f"washer fender penny large {_m(d).lower()} iso7093 din9021", pid=f"fender-m{d:g}")
        p.ring(d2, d1, h, (0, 0, 0), "steel", "Washer")
        out.append(p)
    for d in (3, 4, 5, 6, 8, 10, 12):
        p = Part(f"Spring washer {_m(d)}", CAT, "Washers", f"Split lock washer for {_m(d)} (DIN 127).", "standard", "",
                 f"washer spring split lock {_m(d).lower()} din127", pid=f"springwasher-m{d}")
        p.ring(d * 1.85, d + 0.1, d * 0.25, (0, 0, 0), "steel", "Washer")
        p.cut(d, d * 0.15, d, (d * 0.7, 0, 0), center=True)
        out.append(p)
    return out


def inserts_pins_springs():
    out = []
    for d, od, lengths in ((2, 3.6, (3, 4)), (2.5, 4.0, (4, 5)), (3, 4.6, (3, 4, 5, 5.7, 6)), (4, 5.6, (4, 6, 8)), (5, 6.4, (6, 8, 10)),
                           (6, 8.0, (8, 10, 12))):
        for L in lengths:
            p = Part(f"Heat-set insert {_m(d)} × {L:g}", CAT, "Threaded inserts", f"Brass knurled insert {_m(d)}, Ø{od:g} × {L:g} mm.",
                     "typical", f"hole Ø{od - 0.6:.1f} mm in plastic", f"insert heat set threaded brass knurl {_m(d).lower()} 3d print",
                     pid=f"insert-m{d:g}x{L:g}")
            p.ring(od, d, L, (0, 0, -L), "brass", "Insert")
            out.append(p)
    for d in (2, 3, 4, 5, 6, 8, 10):
        for L in (6, 8, 10, 12, 16, 20, 25, 30, 40):
            if L < 2 * d or L > 6 * d + 6:
                continue
            p = Part(f"Dowel pin Ø{d} × {L}", CAT, "Dowel pins", f"Hardened dowel pin Ø{d} m6 × {L} mm (ISO 8734).", "standard",
                     f"press fit hole Ø{d} H7", f"pin dowel locating iso8734 din6325", pid=f"dowel-{d}x{L}")
            p.cyl(d, L, (0, 0, 0), "Z", "steel", "Pin")
            out.append(p)
    for od, wire, L in ((4, 0.4, 10), (5, 0.5, 15), (6, 0.6, 20), (8, 0.8, 20), (8, 0.8, 30), (10, 1.0, 25), (10, 1.0, 40), (12, 1.2, 30),
                        (12, 1.2, 50), (15, 1.5, 40), (16, 1.6, 60), (20, 2.0, 50)):
        D = od - wire
        pitch = wire * 3.2
        p = Part(f"Compression spring Ø{od} × {L} (wire {wire:g})", CAT, "Springs", f"Steel compression spring, OD {od} mm, free length {L} mm.",
                 "typical", "", "spring compression coil", pid=f"spring-{od}x{L}-{wire:g}")
        p.coil(D, wire, pitch, round((L - wire) / pitch, 2), (0, 0, wire / 2), "steel", "Spring")
        out.append(p)
    return out


def magnets():
    out = []
    for d, h in ((3, 1), (3, 2), (4, 2), (5, 2), (5, 3), (6, 2), (6, 3), (8, 2), (8, 3), (10, 2), (10, 3), (10, 5), (12, 3), (12, 5),
                 (15, 3), (15, 5), (20, 3), (20, 5), (25, 5)):
        p = Part(f"Neodymium disc magnet Ø{d} × {h}", CAT, "Magnets", f"N52 disc magnet Ø{d} × {h} mm, nickel plated.", "typical",
                 f"pocket Ø{d + 0.2:g} mm", "magnet neodymium ndfeb disc", pid=f"magnet-disc-{d}x{h}")
        p.cyl(d, h, (0, 0, 0), "Z", "metal", "Magnet")
        out.append(p)
    for L, W, H in ((10, 5, 2), (10, 10, 3), (20, 10, 2), (20, 10, 5), (30, 10, 5), (40, 20, 10)):
        p = Part(f"Neodymium block magnet {L} × {W} × {H}", CAT, "Magnets", f"N52 block magnet {L} × {W} × {H} mm.", "typical", "",
                 "magnet neodymium ndfeb block bar", pid=f"magnet-block-{L}x{W}x{H}")
        p.box(L, W, H, (0, 0, H / 2), "metal", "Magnet", center=True)
        out.append(p)
    for d, h, hole in ((10, 3, 3), (12, 4, 3.5), (15, 4, 3.5), (20, 5, 4.5), (25, 5, 5.5)):
        p = Part(f"Countersunk ring magnet Ø{d} × {h}", CAT, "Magnets", f"N52 ring magnet with a countersunk M{hole - 0.5:g} hole.", "typical",
                 "", "magnet neodymium countersunk ring", pid=f"magnet-csk-{d}x{h}")
        p.ring(d, hole, h, (0, 0, 0), "metal", "Magnet")
        out.append(p)
    return out


def _slot_outline(nx, ny, u, opening, lip, inner, depth):
    """Outline of an nx × ny-unit slotted profile (unit u), a T-slot in the middle of each outer cell side."""
    W, H = nx * u, ny * u
    notch = [(-opening / 2, 0), (-opening / 2, lip), (-inner / 2, lip), (-inner / 2 + 1.0, depth), (inner / 2 - 1.0, depth),
             (inner / 2, lip), (opening / 2, lip), (opening / 2, 0)]
    pts = []

    def edge(origin, along, inward, n):
        ox, oy = origin
        for i in range(n):
            c = (i + 0.5) * u
            for t, d in notch:
                pts.append((ox + along[0] * (c + t) + inward[0] * d, oy + along[1] * (c + t) + inward[1] * d))

    pts.append((0, 0))
    edge((0, 0), (1, 0), (0, 1), nx)
    pts.append((W, 0))
    edge((W, 0), (0, 1), (-1, 0), ny)
    pts.append((W, H))
    edge((W, H), (-1, 0), (0, -1), nx)
    pts.append((0, H))
    edge((0, H), (0, -1), (1, 0), ny)
    return pts


PROFILES = {"2020": (1, 1, 20, 6.2, 1.8, 11, 6.1, 4.2), "2040": (1, 2, 20, 6.2, 1.8, 11, 6.1, 4.2), "2060": (1, 3, 20, 6.2, 1.8, 11, 6.1, 4.2),
            "2080": (1, 4, 20, 6.2, 1.8, 11, 6.1, 4.2), "3030": (1, 1, 30, 8.2, 2.2, 16.5, 9, 6.8), "3060": (1, 2, 30, 8.2, 2.2, 16.5, 9, 6.8),
            "4040": (1, 1, 40, 8.2, 4.3, 20, 12.3, 8.5), "4080": (1, 2, 40, 8.2, 4.3, 20, 12.3, 8.5)}


def extrusion():
    out = []
    for name, (nx, ny, u, opening, lip, inner, depth, bore) in PROFILES.items():
        outline = _slot_outline(nx, ny, u, opening, lip, inner, depth)
        holes = [((i + 0.5) * u, (j + 0.5) * u, bore) for i in range(nx) for j in range(ny)]
        for L in (100, 150, 200, 250, 300, 400, 500, 600, 800, 1000):
            p = Part(f"Aluminium extrusion {name} × {L}", CAT, f"Aluminium extrusion {name}",
                     f"{name} T-slot profile ({nx * u} × {ny * u} mm, slot {opening:g} mm), {L} mm long; stands along Z.", "typical",
                     f"slot {opening:g} mm, centre bore Ø{bore:g} (tap M{int(bore + 0.9)})", f"extrusion profile aluminium tslot vslot {name} frame",
                     pid=f"extrusion-{name}-{L}")
            p.prism(outline, L, 0, "alu", "Profile", holes=holes)
            out.append(p)
    for name, u, slot, ms in (("2020", 20, 6, (3, 4, 5)), ("3030", 30, 8, (4, 5, 6)), ("4040", 40, 8, (5, 6, 8))):
        for m in ms:
            s = NUT[m][0]
            p = Part(f"T-nut {name} {_m(m)}", CAT, "Extrusion hardware", f"Drop-in (hammer) T-nut for {name} slot {slot} mm, {_m(m)} thread.",
                     "typical", "", f"tnut t-nut hammer nut slot extrusion {name} {_m(m).lower()}", pid=f"tnut-{name}-m{m}")
            p.box(slot * 1.7, s + 4, slot * 0.45, (0, 0, -slot * 0.75), "steel", "Body", center=True)
            p.box(slot - 0.4, s + 4, slot * 0.35, (0, 0, -slot * 0.35), "steel", "Neck", center=True)
            p.hole(m, slot * 2, (0, 0, -slot * 1.2))
            out.append(p)
        leg, t = u, 3 if u == 20 else 4
        for kind in ("Corner bracket", "L bracket 2-hole", "Flat T-plate"):
            p = Part(f"{kind} {name}", CAT, "Extrusion hardware", f"{kind} for {name} profile.", "typical", f"M{ms[0]} screws",
                     f"bracket corner angle plate extrusion {name}", pid=f"{kind.lower().replace(' ', '-')}-{name}")
            if kind == "Flat T-plate":
                p.prism([(0, 0), (3 * u, 0), (3 * u, u), (2 * u, u), (2 * u, 2 * u), (u, 2 * u), (u, u), (0, u)], t, 0, "alu", "Plate",
                        holes=[(u / 2, u / 2, ms[1] + 0.4), (2.5 * u, u / 2, ms[1] + 0.4), (1.5 * u, 1.5 * u, ms[1] + 0.4), (1.5 * u, u / 2, ms[1] + 0.4)])
            else:
                n = 2 if "2-hole" in kind else 1
                p.box(n * u, u, t, (0, 0, 0), "alu", "Leg A")
                p.box(t, u, n * u, (0, 0, 0), "alu", "Leg B")
                if kind == "Corner bracket":
                    p.prism([(t, 0), (u * 0.9, 0), (t, u * 0.9 - t)], 2, 0, "alu", "Gusset")
                for i in range(n):
                    p.hole(ms[1] + 0.5, t + 1, ((i + 0.5) * u + t / 2, u / 2, -0.5))
            out.append(p)
    return out


def misc_hardware():
    out = []
    for L, W, t, pin in ((25, 25, 1.0, 3), (38, 28, 1.2, 3.5), (50, 36, 1.5, 4), (75, 50, 2.0, 5)):
        p = Part(f"Butt hinge {L} mm", CAT, "Hinges", f"Steel butt hinge {L} × {W} mm open.", "typical", "4 countersunk holes",
                 "hinge butt door lid", pid=f"hinge-{L}")
        p.box(L, W / 2 - pin / 2, t, (0, 0, 0), "steel", "Leaf A")
        p.box(L, W / 2 - pin / 2, t, (0, W / 2 + pin / 2, 0), "steel", "Leaf B")
        p.cyl(pin, L, (0, W / 2, t / 2), "X", "steel", "Knuckle")
        for x in (L * 0.25, L * 0.75):
            for y in (W * 0.2, W * 0.8):
                p.hole(pin * 0.8, t + 1, (x, y, -0.5))
        out.append(p)
    for d, h in ((8, 2.5), (10, 3), (12, 4), (16, 5), (20, 6), (25, 8)):
        p = Part(f"Rubber foot Ø{d} × {h}", CAT, "Feet and bumpers", f"Self-adhesive rubber bumper Ø{d} × {h} mm.", "typical", "adhesive",
                 "foot rubber bumper pad", pid=f"foot-{d}x{h}")
        p.cone(d, d * 0.75, h, (0, 0, 0), "black", "Foot")
        out.append(p)
    for name, thread, s, cable in (("PG7", 12.5, 15, "3–6.5"), ("PG9", 15.2, 19, "4–8"), ("PG11", 18.6, 22, "5–10"), ("PG13.5", 20.4, 24, "6–12"),
                                   ("M12", 12, 15, "3–6.5"), ("M16", 16, 19, "4–8"), ("M20", 20, 24, "6–12"), ("M25", 25, 29, "9–16")):
        p = Part(f"Cable gland {name}", CAT, "Cable glands", f"Nylon cable gland {name}, cable Ø{cable} mm.", "typical",
                 f"panel hole Ø{thread + 0.3:g} mm", "gland cable seal ip68 strain relief", pid=f"gland-{name.lower()}")
        p.cyl(thread, 8, (0, 0, -8), "Z", "black", "Thread")
        p.hexagon(s, 4, (0, 0, 0), "black", "Body")
        p.cone(s * 0.95, thread * 0.75, s * 0.6, (0, 0, 4), "black", "Dome")
        out.append(p)
    for name, d, h in (("Knurled thumb nut M3", 10, 4), ("Knurled thumb nut M4", 12, 5), ("Knurled thumb nut M5", 16, 6),
                       ("Knurled thumb nut M6", 20, 7)):
        p = Part(name, CAT, "Nuts", f"{name}, Ø{d} mm.", "typical", "", "nut thumb knurled hand", pid=name.lower().replace(" ", "-"))
        p.ring(d, float(name.split("M")[-1]), h, (0, 0, 0), "steel", "Nut")
        out.append(p)
    for d, L in ((3, 6), (3, 10), (4, 8), (4, 12), (5, 10), (5, 16)):
        p = Part(f"Pop rivet Ø{d} × {L}", CAT, "Rivets", f"Aluminium blind rivet Ø{d} × {L} mm.", "typical", f"hole Ø{d + 0.1:g} mm",
                 "rivet pop blind", pid=f"rivet-{d}x{L}")
        p.cyl(d * 2, d * 0.35, (0, 0, 0), "Z", "alu", "Head")
        p.cyl(d, L, (0, 0, -L), "Z", "alu", "Body")
        out.append(p)
    return out
