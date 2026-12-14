"""Hardware that isn't a fastener: springs, magnets, aluminium extrusion and its brackets, hinges, feet
and cable glands. Extrusion profiles are simplified: outer size, slot openings and the centre bore
are right, the inner pockets are not modelled.

Screws, bolts, nuts, lock nuts, washers, inserts, standoffs, pins, clips, rivets and T-nuts are in
the Fasteners section (workbench.fasteners), not the parts library.
"""
from .build import Part

CAT = "Hardware"


def _m(d):
    return f"M{d:g}"


def springs():
    out = []
    # heat-set inserts and dowel pins live in the Fasteners section (workbench.fasteners)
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
        t = 3 if u == 20 else 4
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
    # thumb nuts and blind rivets live in the Fasteners section
    return out
