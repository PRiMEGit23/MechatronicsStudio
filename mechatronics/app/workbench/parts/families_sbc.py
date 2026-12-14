"""Single-board computers on the market: Raspberry Pi, Orange Pi, Radxa, Banana Pi, Libre Computer,
ODROID, Khadas, ASUS Tinker, BeagleBoard, NVIDIA Jetson, Pine64, RISC-V boards (StarFive, Milk-V,
Sipeed), x86 boards (LattePanda, UP, Radxa X4), Arduino UNO Q, Particle Tachyon and more.

Each board is built from a table row: outline and mounting holes (from the maker's drawing where
"datasheet", else the published size with holes at the usual 3.5 mm inset), the SoC or its
heatsink, the ports on their edges, the 40-pin header where the board has one (pin names: the
Raspberry Pi layout where the maker keeps it, else power pins named and GPIOs by pin number), and
its indicator LEDs (indicators.py). Board lower-left corner at the origin, component side up.
"""
from .build import Part
from .pinouts import GENERIC40, JETSON40, P, PI40, pi_header

CAT = "Single-board computers"

# port envelopes: (length along the edge, depth into the board, height, colour)
PORT = {
    "usb2x2": (13.3, 17.5, 15.6, "metal"), "usb3x2": (13.3, 17.5, 15.6, "blue"), "usb1": (13.3, 14.0, 7.0, "metal"),
    "usb3": (13.3, 14.0, 7.0, "blue"), "usbc": (9.0, 7.5, 3.2, "metal"), "microusb": (8.0, 5.6, 2.8, "metal"),
    "rj45": (16.0, 21.0, 13.5, "metal"), "rj45x2": (16.0, 21.0, 13.5, "metal"), "hdmi": (15.0, 11.5, 6.0, "metal"),
    "minihdmi": (11.2, 7.6, 3.3, "metal"), "microhdmi": (6.5, 7.5, 3.0, "metal"), "dc": (9.0, 13.7, 11.0, "black"),
    "audio": (6.0, 12.0, 5.0, "black"), "dp": (16.0, 9.0, 5.5, "metal"), "sd": (14.0, 15.0, 1.8, "metal"),
}


def _sbc(name, L, W, holes, color="pcb", t=1.6, hole_d=2.75, source="typical", soc=(14, 14), heatsink=0.0, ports=(),
         header=None, names=GENERIC40, header_kind="male_up", desc="", tags="", fan=False, extra=()):
    """A board from its table row. `ports`: (kind, edge L|R|T|B, offset of the port's start along the edge).
    `header`: (x of pin 1, y of the odd row) or None; the even row is one pitch towards the edge."""
    hole_txt = f"{len(holes)} × Ø{hole_d:g} mm (M{2.5 if hole_d < 3 else 3:g})" if holes else "no holes"
    p = Part(name, CAT, "boards", desc or f"{name}, {L:g} × {W:g} mm.", source, hole_txt, tags)
    p.board = (L, W, t)
    p.box(L, W, t, (0, 0, 0), color, "PCB")
    for x, y in holes:
        p.hole(hole_d, t + 0.2, (x, y, -0.1))
    sx, sy = soc
    cx, cy = L * 0.42, W * 0.45
    if heatsink:
        p.box(sx + 8, sy + 8, heatsink, (cx - (sx + 8) / 2, cy - (sy + 8) / 2, t), "dark", "Heatsink")
        if fan:
            p.cyl(min(sx, sy) + 4, 6, (cx, cy, t + heatsink), "Z", "black", "Fan")
    else:
        p.box(sx, sy, 1.2, (cx - sx / 2, cy - sy / 2, t), "metal", "SoC")
    p._jacks = []
    for kind, edge, off in ports:
        a, d, h, col = PORT[kind]
        if kind.startswith("rj45"):
            p._jacks.append((kind, edge, off, t + h))
        over = 2.0 if kind not in ("sd",) else 2.5
        z = t if kind != "sd" else -1.8
        if edge == "R":
            p.box(d, a, h, (L - d + over, off, z), col, kind.upper())
        elif edge == "L":
            p.box(d, a, h, (-over, off, z), col, kind.upper())
        elif edge == "B":
            p.box(a, d, h, (off, -over, z), col, kind.upper())
        else:
            p.box(a, d, h, (off, W - d + over, z), col, kind.upper())
    for args in extra:
        p.box(*args)
    if header:
        x1, y_odd = header
        pi_header(p, x1, y_odd, y_odd + P, names=names, kind=header_kind)
        p.pin_source = "maker pinout (Raspberry Pi layout)" if names is PI40 else \
            ("maker pinout" if names is JETSON40 else "power pins from the maker's drawing; GPIO numbers by pin, check the maker's table")
    return p


def _pi_holes(L=85.0, W=56.0):
    return [(3.5, 3.5), (61.5, 3.5), (3.5, W - 3.5), (61.5, W - 3.5)]


def _corners(L, W, e=3.5):
    return [(e, e), (L - e, e), (e, W - e), (L - e, W - e)]


PI_HDR = (32.5 - 9.5 * P, 52.5 - P / 2)          # pin 1 of the B-format 40-pin header


def sbcs():
    out = []
    S = _sbc
    # ------------------------------------------------------------------ Raspberry Pi (official drawings)
    out.append(S("Raspberry Pi 3 Model B", 85, 56, _pi_holes(), t=1.4, source="datasheet", header=PI_HDR, names=PI40,
                 ports=[("usb2x2", "R", 2.0), ("usb2x2", "R", 20.0), ("rj45", "R", 38.0), ("microusb", "B", 6.5), ("hdmi", "B", 24.5),
                        ("audio", "B", 50.5), ("sd", "L", 22.0)], tags="raspberry pi 3 bcm2837 sbc"))
    out.append(S("Raspberry Pi 3 Model A+", 65, 56, _pi_holes(65), t=1.4, source="datasheet", header=PI_HDR, names=PI40,
                 ports=[("usb1", "R", 24.0), ("microusb", "B", 6.5), ("hdmi", "B", 24.5), ("audio", "B", 50.5), ("sd", "L", 22.0)],
                 tags="raspberry pi 3a+ sbc"))
    out.append(S("Raspberry Pi 2 Model B", 85, 56, _pi_holes(), t=1.4, source="datasheet", header=PI_HDR, names=PI40,
                 ports=[("usb2x2", "R", 2.0), ("usb2x2", "R", 20.0), ("rj45", "R", 38.0), ("microusb", "B", 6.5), ("hdmi", "B", 24.5),
                        ("audio", "B", 50.5)], tags="raspberry pi 2 sbc"))
    out.append(S("Raspberry Pi Compute Module 5", 55, 40, [(3.5, 3.5), (51.5, 3.5), (3.5, 36.5), (51.5, 36.5)], t=1.2, source="datasheet",
                 soc=(15, 15), desc="Raspberry Pi CM5 (BCM2712), 55 × 40 mm, two 100-pin board-to-board connectors underneath.",
                 tags="raspberry pi cm5 compute module"))
    out.append(S("Raspberry Pi Compute Module 4", 55, 40, [(3.5, 3.5), (51.5, 3.5), (3.5, 36.5), (51.5, 36.5)], t=1.2, source="datasheet",
                 soc=(14, 14), desc="Raspberry Pi CM4 (BCM2711), 55 × 40 mm, two 100-pin board-to-board connectors underneath.",
                 tags="raspberry pi cm4 compute module"))
    out.append(S("Raspberry Pi Compute Module 5 IO Board", 160, 90, [(3.5, 3.5), (156.5, 3.5), (3.5, 86.5), (156.5, 86.5)], source="datasheet",
                 soc=(55, 40), header=(30.0, 90 - 3.5 - P), names=PI40,
                 ports=[("usb3x2", "T", 60.0), ("rj45", "T", 80.0), ("hdmi", "T", 100.0), ("hdmi", "T", 120.0), ("usbc", "L", 10.0)],
                 tags="raspberry pi cm5 io board"))
    # ------------------------------------------------------------------ Orange Pi
    out.append(S("Orange Pi 5 Plus", 100, 75, _corners(100, 75), soc=(17, 17), heatsink=0, header=(18.0, 75 - 3.5 - P),
                 ports=[("rj45", "R", 4.0), ("rj45", "R", 22.0), ("usb3x2", "R", 42.0), ("hdmi", "B", 20.0), ("hdmi", "B", 38.0),
                        ("usbc", "B", 6.0), ("usbc", "B", 56.0)], tags="orange pi 5 plus rk3588 sbc"))
    out.append(S("Orange Pi 5 Pro", 89, 56, _corners(89, 56), soc=(17, 17), header=(20.0, 56 - 3.5 - P),
                 ports=[("usb3x2", "R", 2.0), ("usb2x2", "R", 20.0), ("rj45", "R", 38.0), ("usbc", "B", 6.0), ("hdmi", "B", 22.0)],
                 tags="orange pi 5 pro rk3588s sbc"))
    out.append(S("Orange Pi 5 Max", 89, 57, _corners(89, 57), soc=(17, 17), header=(20.0, 57 - 3.5 - P),
                 ports=[("usb3x2", "R", 2.0), ("usb2x2", "R", 20.0), ("rj45", "R", 38.0), ("usbc", "B", 6.0), ("hdmi", "B", 22.0), ("hdmi", "B", 42.0)],
                 tags="orange pi 5 max rk3588 sbc"))
    out.append(S("Orange Pi 5B", 100, 62, _corners(100, 62), soc=(17, 17), header=(18.0, 62 - 3.5 - P),
                 ports=[("usb3", "R", 4.0), ("usb2x2", "R", 20.0), ("rj45", "R", 40.0), ("usbc", "B", 6.0), ("hdmi", "B", 24.0)],
                 tags="orange pi 5b rk3588s sbc"))
    out.append(S("Orange Pi 6 Plus", 115, 100, _corners(115, 100), soc=(25, 25), heatsink=12, fan=True, header=(25.0, 100 - 3.5 - P),
                 ports=[("rj45", "R", 6.0), ("rj45", "R", 24.0), ("usb3x2", "R", 44.0), ("usb3x2", "R", 62.0), ("hdmi", "B", 20.0), ("dp", "B", 40.0),
                        ("usbc", "B", 62.0), ("usbc", "B", 76.0)], desc="Orange Pi 6 Plus (CIX P1, 12 cores, up to 64 GB), 115 × 100 mm.",
                 tags="orange pi 6 plus cix p1 sbc"))
    out.append(S("Orange Pi 3B", 85, 56, _pi_holes(), header=PI_HDR,
                 ports=[("usb3", "R", 2.0), ("usb2x2", "R", 20.0), ("rj45", "R", 38.0), ("usbc", "B", 6.5), ("hdmi", "B", 22.0)],
                 tags="orange pi 3b rk3566 sbc"))
    out.append(S("Orange Pi 4A", 85, 56, _pi_holes(), header=PI_HDR,
                 ports=[("usb3", "R", 2.0), ("usb2x2", "R", 20.0), ("rj45", "R", 38.0), ("usbc", "B", 6.5), ("hdmi", "B", 22.0)],
                 tags="orange pi 4a allwinner t527 sbc"))
    out.append(S("Orange Pi RV2", 89, 56, _corners(89, 56), header=(20.0, 56 - 3.5 - P),
                 ports=[("usb3x2", "R", 2.0), ("usb2x2", "R", 20.0), ("rj45", "R", 38.0), ("usbc", "B", 6.0), ("hdmi", "B", 22.0)],
                 desc="Orange Pi RV2 (Ky X1, 8-core RISC-V), 89 × 56 mm.", tags="orange pi rv2 risc-v sbc"))
    out.append(S("Orange Pi Zero 3", 50, 55, [(3.0, 3.0), (47.0, 3.0), (3.0, 52.0), (47.0, 52.0)], soc=(12, 12), header=(5.0, 2.0),
                 names=GENERIC40[:26], ports=[("rj45", "T", 17.0), ("usb1", "R", 4.0), ("usbc", "L", 20.0), ("minihdmi", "L", 33.0)],
                 tags="orange pi zero 3 h618 sbc"))
    out.append(S("Orange Pi Zero 2W", 65, 30, [(3.5, 3.5), (61.5, 3.5), (3.5, 26.5), (61.5, 26.5)], t=1.4, soc=(12, 12),
                 header=(32.5 - 9.5 * P, 26.5 - P / 2), header_kind="pad", ports=[("minihdmi", "B", 8.0), ("usbc", "B", 37.0), ("usbc", "B", 49.5)],
                 tags="orange pi zero 2w h618 sbc"))
    out.append(S("Orange Pi PC", 85, 55, _corners(85, 55), header=(10.0, 55 - 3.5 - P),
                 ports=[("usb1", "R", 4.0), ("usb1", "R", 20.0), ("rj45", "R", 36.0), ("hdmi", "B", 30.0), ("dc", "B", 6.0)],
                 tags="orange pi pc h3 sbc"))
    # ------------------------------------------------------------------ Radxa
    for name, tags in (("Radxa ROCK 5B+", "rock 5b plus rk3588"), ):
        out.append(S(name, 100, 72, _corners(100, 72), soc=(17, 17), header=(18.0, 72 - 3.5 - P),
                     ports=[("usb3x2", "R", 2.0), ("usb2x2", "R", 20.0), ("rj45", "R", 40.0), ("hdmi", "B", 22.0), ("hdmi", "B", 40.0), ("usbc", "B", 6.0)],
                     tags=f"radxa {tags} sbc"))
    out.append(S("Radxa ROCK 5C", 85, 56, _pi_holes(), header=PI_HDR,
                 ports=[("usb3x2", "R", 2.0), ("usb2x2", "R", 20.0), ("rj45", "R", 38.0), ("usbc", "B", 6.5), ("hdmi", "B", 22.0)],
                 tags="radxa rock 5c rk3588s sbc"))
    out.append(S("Radxa ROCK 5A", 85, 56, _pi_holes(), header=PI_HDR,
                 ports=[("usb3x2", "R", 2.0), ("usb2x2", "R", 20.0), ("rj45", "R", 38.0), ("usbc", "B", 6.5), ("microhdmi", "B", 22.0), ("microhdmi", "B", 35.5)],
                 tags="radxa rock 5a rk3588s sbc"))
    out.append(S("Radxa ROCK 5T", 110, 80, _corners(110, 80), soc=(17, 17), header=(25.0, 80 - 3.5 - P),
                 ports=[("rj45", "R", 4.0), ("rj45", "R", 22.0), ("usb3x2", "R", 42.0), ("usb2x2", "R", 60.0), ("hdmi", "B", 24.0), ("hdmi", "B", 42.0),
                        ("usbc", "B", 8.0)], desc="Radxa ROCK 5T (RK3588), 110 × 80 mm, dual 2.5 GbE.", tags="radxa rock 5t rk3588 sbc"))
    out.append(S("Radxa ROCK 4SE", 85, 54, _corners(85, 54), header=(32.5 - 9.5 * P, 54 - 3.5 - P / 2),
                 ports=[("usb3", "R", 2.0), ("usb2x2", "R", 18.0), ("rj45", "R", 36.0), ("usbc", "B", 6.5), ("hdmi", "B", 22.0)],
                 tags="radxa rock 4se rk3399 sbc"))
    out.append(S("Radxa ROCK 3C", 85, 56, _pi_holes(), header=PI_HDR,
                 ports=[("usb3", "R", 2.0), ("usb2x2", "R", 20.0), ("rj45", "R", 38.0), ("usbc", "B", 6.5), ("hdmi", "B", 22.0)],
                 tags="radxa rock 3c rk3566 sbc"))
    out.append(S("Radxa ZERO 3W", 65, 30, [(3.5, 3.5), (61.5, 3.5), (3.5, 26.5), (61.5, 26.5)], t=1.4, soc=(12, 12),
                 header=(32.5 - 9.5 * P, 26.5 - P / 2), header_kind="pad", ports=[("microhdmi", "B", 8.0), ("usbc", "B", 37.0), ("usbc", "B", 49.5)],
                 tags="radxa zero 3w rk3566 sbc"))
    out.append(S("Radxa ZERO 3E", 65, 30, [(3.5, 3.5), (61.5, 3.5), (3.5, 26.5), (61.5, 26.5)], t=1.4, soc=(12, 12),
                 header=(32.5 - 9.5 * P, 26.5 - P / 2), header_kind="pad", ports=[("rj45", "R", 7.0), ("microhdmi", "B", 8.0), ("usbc", "B", 30.0)],
                 tags="radxa zero 3e rk3566 sbc"))
    out.append(S("Radxa X4", 85, 56, _pi_holes(), header=PI_HDR, soc=(20, 20), heatsink=0,
                 ports=[("usb3x2", "R", 2.0), ("usb3x2", "R", 20.0), ("rj45", "R", 38.0), ("usbc", "B", 6.5), ("microhdmi", "B", 22.0), ("microhdmi", "B", 35.5)],
                 desc="Radxa X4 (Intel N100 with an RP2040 driving the 40-pin header), 85 × 56 mm.", tags="radxa x4 intel n100 x86 sbc"))
    out.append(S("Radxa Dragon Q6A", 85, 56, _pi_holes(), header=PI_HDR, soc=(16, 16),
                 ports=[("usb3", "R", 2.0), ("usb2x2", "R", 20.0), ("rj45", "R", 38.0), ("usbc", "B", 6.5), ("hdmi", "B", 22.0)],
                 desc="Radxa Dragon Q6A (Qualcomm QCS6490), 85 × 56 mm.", tags="radxa dragon q6a qualcomm qcs6490 sbc"))
    out.append(S("Radxa ROCK Pi S", 38, 38, [(3.0, 3.0), (35.0, 3.0), (3.0, 35.0), (35.0, 35.0)], soc=(9, 9), header=None,
                 ports=[("rj45", "T", 11.0), ("usb1", "R", 12.0), ("usbc", "L", 14.0)], tags="radxa rock pi s rk3308 sbc"))
    # ------------------------------------------------------------------ Banana Pi
    out.append(S("Banana Pi BPI-M5", 92, 60, _corners(92, 60), header=(20.0, 60 - 3.5 - P),
                 ports=[("usb3x2", "R", 2.0), ("usb3x2", "R", 20.0), ("rj45", "R", 38.0), ("usbc", "B", 6.0), ("hdmi", "B", 22.0)],
                 tags="banana pi bpi m5 s905x3 sbc"))
    out.append(S("Banana Pi BPI-M7", 92, 62, _corners(92, 62), soc=(17, 17), header=(20.0, 62 - 3.5 - P),
                 ports=[("rj45", "R", 2.0), ("rj45", "R", 20.0), ("usb3x2", "R", 40.0), ("hdmi", "B", 22.0), ("usbc", "B", 6.0), ("usbc", "B", 40.0)],
                 tags="banana pi bpi m7 rk3588 sbc"))
    out.append(S("Banana Pi BPI-F3", 100, 72, _corners(100, 72), header=(18.0, 72 - 3.5 - P),
                 ports=[("rj45", "R", 2.0), ("rj45", "R", 20.0), ("usb3x2", "R", 40.0), ("hdmi", "B", 22.0), ("usbc", "B", 6.0)],
                 desc="Banana Pi BPI-F3 (SpacemiT K1, 8-core RISC-V).", tags="banana pi bpi f3 risc-v sbc"))
    out.append(S("Banana Pi BPI-M4 Zero", 65, 30, [(3.5, 3.5), (61.5, 3.5), (3.5, 26.5), (61.5, 26.5)], t=1.4, soc=(12, 12),
                 header=(32.5 - 9.5 * P, 26.5 - P / 2), header_kind="pad", ports=[("minihdmi", "B", 8.0), ("usbc", "B", 37.0), ("usbc", "B", 49.5)],
                 tags="banana pi m4 zero h618 sbc"))
    # ------------------------------------------------------------------ Libre Computer (Raspberry Pi 3 form factor)
    for name, soc_name in (("Libre Computer Le Potato (AML-S905X-CC)", "Amlogic S905X"), ("Libre Computer Renegade (ROC-RK3328-CC)", "Rockchip RK3328"),
                           ("Libre Computer Sweet Potato (AML-S905X-CC-V2)", "Amlogic S905X"), ("Libre Computer Alta (AML-A311D-CC)", "Amlogic A311D"),
                           ("Libre Computer Tritium (ALL-H3-CC)", "Allwinner H3/H5")):
        out.append(S(name, 85, 56, _pi_holes(), header=PI_HDR, names=PI40,
                     ports=[("usb2x2", "R", 2.0), ("usb2x2", "R", 20.0), ("rj45", "R", 38.0), ("microusb", "B", 6.5), ("hdmi", "B", 24.5), ("audio", "B", 50.5)],
                     desc=f"{name}: {soc_name}, Raspberry Pi 3 Model B layout and header.", tags="libre computer potato sbc"))
    # ------------------------------------------------------------------ Hardkernel ODROID
    out.append(S("ODROID-N2+", 90, 90, [(3.5, 3.5), (86.5, 3.5), (3.5, 86.5), (86.5, 86.5)], soc=(20, 20), heatsink=18,
                 header=(20.0, 90 - 3.5 - P), ports=[("usb3x2", "R", 4.0), ("usb3x2", "R", 22.0), ("rj45", "R", 40.0), ("hdmi", "B", 20.0), ("dc", "B", 4.0)],
                 tags="odroid n2+ hardkernel s922x sbc"))
    out.append(S("ODROID-C4", 85, 56, _pi_holes(), header=PI_HDR, soc=(14, 14), heatsink=10,
                 ports=[("usb3x2", "R", 2.0), ("usb3x2", "R", 20.0), ("rj45", "R", 38.0), ("dc", "B", 4.0), ("hdmi", "B", 22.0)],
                 tags="odroid c4 hardkernel s905x3 sbc"))
    out.append(S("ODROID-M1S", 90, 65, _corners(90, 65), header=(20.0, 65 - 3.5 - P),
                 ports=[("usb3", "R", 4.0), ("usb1", "R", 20.0), ("rj45", "R", 38.0), ("usbc", "B", 6.0), ("hdmi", "B", 22.0)],
                 tags="odroid m1s hardkernel rk3566 sbc"))
    out.append(S("ODROID-M2", 90, 122, [(3.5, 3.5), (86.5, 3.5), (3.5, 118.5), (86.5, 118.5)], soc=(17, 17), heatsink=16,
                 header=(20.0, 122 - 3.5 - P), ports=[("usb3x2", "R", 4.0), ("rj45", "R", 24.0), ("hdmi", "B", 20.0), ("dc", "B", 4.0)],
                 tags="odroid m2 hardkernel rk3588s sbc"))
    out.append(S("ODROID-H4", 110, 110, [(4, 4), (106, 4), (4, 106), (106, 106)], soc=(24, 24), heatsink=25,
                 ports=[("rj45", "R", 6.0), ("usb3x2", "R", 26.0), ("usb3x2", "R", 44.0), ("hdmi", "B", 20.0), ("dp", "B", 40.0), ("dc", "B", 4.0)],
                 desc="ODROID-H4 (Intel N97 / i3-N305), 110 × 110 mm, passive heatsink.", tags="odroid h4 x86 intel n97 sbc"))
    out.append(S("ODROID-XU4", 83, 58, [(3.5, 3.5), (79.5, 3.5), (3.5, 54.5), (79.5, 54.5)], soc=(15, 15), heatsink=14, fan=True,
                 header=(10.0, 58 - 3.5 - P), names=GENERIC40[:30],
                 ports=[("usb3x2", "R", 4.0), ("rj45", "R", 24.0), ("hdmi", "B", 26.0), ("dc", "B", 4.0)], tags="odroid xu4 exynos 5422 sbc"))
    # ------------------------------------------------------------------ Khadas
    for name, desc in (("Khadas VIM3", "Amlogic A311D"), ("Khadas VIM4", "Amlogic A311D2"), ("Khadas VIM1S", "Amlogic S905Y4")):
        out.append(S(name, 82, 58, [(3.5, 3.5), (78.5, 3.5), (3.5, 54.5), (78.5, 54.5)], soc=(14, 14), header=(10.0, 58 - 3.5 - P),
                     ports=[("usb3", "R", 6.0), ("usb1", "R", 22.0), ("rj45", "R", 36.0), ("usbc", "B", 6.0), ("hdmi", "B", 24.0)],
                     desc=f"{name} ({desc}), 82 × 58 mm.", tags=f"khadas {name.split()[-1].lower()} sbc"))
    out.append(S("Khadas Edge2", 82, 58, [(3.5, 3.5), (78.5, 3.5), (3.5, 54.5), (78.5, 54.5)], soc=(17, 17), heatsink=0,
                 ports=[("usbc", "B", 6.0), ("usbc", "B", 20.0), ("usb3", "R", 22.0), ("hdmi", "B", 34.0)], tags="khadas edge2 rk3588s sbc"))
    # ------------------------------------------------------------------ ASUS Tinker Board
    for name, socn in (("ASUS Tinker Board 2S", "RK3399"), ("ASUS Tinker Board R2.0", "RK3288"), ("ASUS Tinker Board 3", "RK3568")):
        out.append(S(name, 85, 56, _pi_holes(), header=PI_HDR, soc=(14, 14), heatsink=8,
                     ports=[("usb3x2", "R", 2.0), ("usb2x2", "R", 20.0), ("rj45", "R", 38.0), ("dc", "B", 4.0), ("hdmi", "B", 22.0)],
                     desc=f"{name} (Rockchip {socn}), Raspberry Pi B layout.", tags=f"asus tinker board {socn.lower()} sbc"))
    out.append(S("ASUS Tinker Board 3N", 100, 100, _corners(100, 100, 4), soc=(17, 17), heatsink=14,
                 ports=[("rj45", "R", 6.0), ("rj45", "R", 24.0), ("usb3x2", "R", 44.0), ("hdmi", "B", 20.0), ("dc", "B", 4.0)],
                 desc="ASUS Tinker Board 3N (RK3568), 100 × 100 mm (NUC size), industrial I/O.", tags="asus tinker board 3n rk3568 sbc"))
    # ------------------------------------------------------------------ BeagleBoard
    for name, socn in (("BeagleBone AI-64", "TI TDA4VM"), ):
        out.append(S(name, 102.5, 80, [(4, 4), (98.5, 4), (4, 76), (98.5, 76)], color="pcb_black", soc=(20, 20), heatsink=22,
                     ports=[("rj45", "L", 20.0), ("usb3x2", "L", 40.0), ("dp", "B", 30.0), ("usbc", "B", 10.0)],
                     desc=f"{name} ({socn}), 102.5 × 80 mm, P8/P9 cape headers.", tags="beaglebone ai-64 tda4vm sbc"))
    out.append(S("BeaglePlay", 80, 80, _corners(80, 80, 4), color="pcb_black", soc=(14, 14),
                 ports=[("rj45", "L", 30.0), ("usb1", "L", 50.0), ("hdmi", "B", 30.0), ("usbc", "B", 10.0)],
                 desc="BeaglePlay (TI AM6254), 80 × 80 mm, mikroBUS, Grove and Qwiic, sub-GHz radio.", tags="beagleplay am625 sbc"))
    for name, socn in (("BeagleV-Fire", "Microchip PolarFire SoC (RISC-V + FPGA)"), ("BeagleV-Ahead", "T-Head TH1520 (RISC-V)"),
                       ("BeagleBone Green Gateway", "TI AM3358")):
        out.append(S(name, 86.36, 54.61, [(14.61, 3.18), (14.61, 51.44), (80.01, 6.35), (80.01, 48.26)], color="pcb_black", hole_d=3.2,
                     ports=[("rj45", "L", 18.0), ("usb1", "R", 18.0)], desc=f"{name} ({socn}), BeagleBone Black outline and cape headers.",
                     tags="beagle risc-v cape sbc"))
    out.append(S("BeagleY-AI", 85, 56, _pi_holes(), color="pcb_black", header=PI_HDR, names=GENERIC40,
                 ports=[("usb3x2", "R", 2.0), ("usb2x2", "R", 20.0), ("rj45", "R", 38.0), ("usbc", "B", 6.5), ("microhdmi", "B", 22.0)],
                 desc="BeagleY-AI (TI AM67A), Raspberry Pi B layout.", tags="beagley ai am67a sbc"))
    out.append(S("PocketBeagle 2", 56, 35, [], color="pcb_black", soc=(14, 14), ports=[("usbc", "L", 13.0)],
                 desc="PocketBeagle 2 (TI AM6254 SiP), 56 × 35 mm, 2 × 36 expansion pads.", tags="pocketbeagle am625 sbc"))
    # ------------------------------------------------------------------ NVIDIA Jetson
    out.append(S("NVIDIA Jetson Nano Developer Kit (B01)", 100, 80, [(4, 4), (96, 4), (4, 76), (96, 76)], color="pcb_black", soc=(45, 30),
                 heatsink=28, header=(20.0, 80 - 3.5 - P), names=JETSON40,
                 ports=[("usb3x2", "T", 40.0), ("usb3x2", "T", 58.0), ("rj45", "T", 78.0), ("hdmi", "T", 18.0), ("dp", "T", 0.5), ("dc", "L", 50.0),
                        ("microusb", "L", 30.0)], tags="jetson nano nvidia ai"))
    out.append(S("NVIDIA Jetson Xavier NX Developer Kit", 103, 90.5, [(4, 4), (99, 4), (4, 86.5), (99, 86.5)], color="pcb_black", soc=(70, 45),
                 heatsink=30, fan=True, header=(20.0, 90.5 - 3.5 - P), names=JETSON40,
                 ports=[("usb3x2", "T", 40.0), ("usb3x2", "T", 58.0), ("rj45", "T", 78.0), ("hdmi", "T", 18.0), ("dp", "T", 0.5), ("dc", "L", 50.0)],
                 tags="jetson xavier nx nvidia ai"))
    out.append(S("NVIDIA Jetson AGX Orin Developer Kit", 110, 110, [], color="dark", soc=(90, 90), heatsink=60, fan=True,
                 ports=[("usb3x2", "T", 20.0), ("rj45", "T", 45.0), ("dp", "T", 70.0), ("usbc", "L", 30.0), ("dc", "R", 50.0)],
                 desc="Jetson AGX Orin developer kit, 110 × 110 × 71.65 mm in its enclosure.", tags="jetson agx orin nvidia ai"))
    # ------------------------------------------------------------------ Pine64
    out.append(S("Pine64 ROCK64", 85, 56, _pi_holes(), header=PI_HDR,
                 ports=[("usb3", "R", 2.0), ("usb2x2", "R", 20.0), ("rj45", "R", 38.0), ("dc", "B", 4.0), ("hdmi", "B", 22.0)],
                 tags="pine64 rock64 rk3328 sbc"))
    out.append(S("Pine64 ROCKPro64", 133, 80, _corners(133, 80, 4), soc=(17, 17), heatsink=14, header=(20.0, 80 - 3.5 - P),
                 ports=[("usb3", "R", 4.0), ("usb2x2", "R", 22.0), ("rj45", "R", 42.0), ("dc", "B", 4.0), ("hdmi", "B", 22.0), ("usbc", "B", 40.0)],
                 tags="pine64 rockpro64 rk3399 sbc"))
    out.append(S("Pine64 Quartz64 Model A", 133, 80, _corners(133, 80, 4), soc=(14, 14), header=(20.0, 80 - 3.5 - P),
                 ports=[("usb3", "R", 4.0), ("usb2x2", "R", 22.0), ("rj45", "R", 42.0), ("dc", "B", 4.0), ("hdmi", "B", 22.0)],
                 tags="pine64 quartz64 rk3566 sbc"))
    out.append(S("Pine64 Star64", 133, 80, _corners(133, 80, 4), soc=(14, 14), header=(20.0, 80 - 3.5 - P),
                 ports=[("usb3", "R", 4.0), ("usb2x2", "R", 22.0), ("rj45", "R", 42.0), ("dc", "B", 4.0), ("hdmi", "B", 22.0)],
                 desc="Pine64 Star64 (StarFive JH7110 RISC-V).", tags="pine64 star64 jh7110 risc-v sbc"))
    # ------------------------------------------------------------------ RISC-V
    out.append(S("StarFive VisionFive 2", 100, 72, _corners(100, 72), header=(18.0, 72 - 3.5 - P), names=GENERIC40,
                 ports=[("usb3x2", "R", 2.0), ("usb3x2", "R", 20.0), ("rj45", "R", 38.0), ("rj45", "R", 54.0), ("usbc", "B", 6.0), ("hdmi", "B", 22.0)],
                 tags="starfive visionfive 2 jh7110 risc-v sbc"))
    out.append(S("Milk-V Mars", 85, 56, _pi_holes(), header=PI_HDR,
                 ports=[("usb3x2", "R", 2.0), ("usb2x2", "R", 20.0), ("rj45", "R", 38.0), ("usbc", "B", 6.5), ("hdmi", "B", 22.0)],
                 desc="Milk-V Mars (StarFive JH7110 RISC-V), Raspberry Pi layout.", tags="milk-v mars jh7110 risc-v sbc"))
    out.append(S("Milk-V Duo", 51, 21, [(2.0, 4.8), (2.0, 16.2), (49.0, 4.8), (49.0, 16.2)], t=1.0, hole_d=2.1, soc=(7, 7),
                 ports=[("usbc", "L", 6.0)], desc="Milk-V Duo (SG2000/CV1800B RISC-V), Raspberry Pi Pico footprint.", tags="milk-v duo risc-v"))
    out.append(S("Milk-V Duo S", 43, 43, [(3.0, 3.0), (40.0, 3.0), (3.0, 40.0), (40.0, 40.0)], soc=(9, 9),
                 ports=[("rj45", "R", 13.0), ("usb1", "T", 15.0), ("usbc", "L", 17.0)], tags="milk-v duo s sg2000 risc-v"))
    out.append(S("Sipeed LicheePi 4A", 85, 56, _pi_holes(), header=PI_HDR, soc=(30, 30), heatsink=10,
                 ports=[("usb3x2", "R", 2.0), ("usb3x2", "R", 20.0), ("rj45", "R", 38.0), ("usbc", "B", 6.5), ("hdmi", "B", 22.0)],
                 desc="Sipeed LicheePi 4A (T-Head TH1520 RISC-V) on its carrier.", tags="sipeed licheepi 4a th1520 risc-v sbc"))
    out.append(S("Luckfox Pico Max", 51, 21, [(2.0, 4.8), (2.0, 16.2), (49.0, 4.8), (49.0, 16.2)], t=1.0, hole_d=2.1, soc=(8, 8),
                 ports=[("usbc", "L", 6.0)], desc="Luckfox Pico Max (Rockchip RV1106 Linux), Pico footprint.", tags="luckfox pico rv1106 linux"))
    # ------------------------------------------------------------------ x86
    out.append(S("LattePanda 3 Delta", 125, 78, _corners(125, 78, 4), soc=(25, 25), heatsink=14, fan=True,
                 ports=[("usb3x2", "R", 4.0), ("usb3", "R", 22.0), ("rj45", "R", 40.0), ("hdmi", "B", 20.0), ("dp", "B", 40.0), ("usbc", "B", 60.0)],
                 desc="LattePanda 3 Delta (Intel N5105 with an ATmega32U4 co-processor), 125 × 78 mm.", tags="lattepanda delta x86 intel"))
    out.append(S("LattePanda Sigma", 146, 102, _corners(146, 102, 4), soc=(30, 30), heatsink=30, fan=True,
                 ports=[("usb3x2", "R", 4.0), ("rj45", "R", 24.0), ("rj45", "R", 42.0), ("hdmi", "B", 20.0), ("usbc", "B", 44.0), ("dc", "B", 4.0)],
                 desc="LattePanda Sigma (Intel i5-1340P), 146 × 102 mm.", tags="lattepanda sigma x86 intel"))
    out.append(S("LattePanda IOTA", 88, 70, _corners(88, 70, 4), soc=(20, 20), heatsink=10,
                 ports=[("usb3x2", "R", 4.0), ("rj45", "R", 24.0), ("hdmi", "B", 24.0), ("usbc", "B", 6.0)],
                 desc="LattePanda IOTA (Intel N150 with an RP2040 for GPIO and power), 88 × 70 mm.", tags="lattepanda iota n150 x86"))
    out.append(S("UP Board", 85.6, 56.5, _pi_holes(85.6, 56.5), header=PI_HDR, names=PI40, soc=(20, 20), heatsink=8,
                 ports=[("usb3", "R", 2.0), ("usb2x2", "R", 18.0), ("rj45", "R", 38.0), ("dc", "B", 4.0), ("hdmi", "B", 22.0)],
                 desc="AAEON UP Board (Intel Atom x5), Raspberry Pi B layout.", tags="aaeon up board x86"))
    out.append(S("UP Squared", 85.6, 90, _corners(85.6, 90, 4), header=(10.0, 90 - 3.5 - P), names=PI40, soc=(25, 25), heatsink=14,
                 ports=[("usb3x2", "R", 4.0), ("rj45", "R", 22.0), ("rj45", "R", 40.0), ("hdmi", "B", 20.0), ("dp", "B", 40.0), ("dc", "B", 4.0)],
                 desc="AAEON UP Squared (Intel Celeron/Pentium), 85.6 × 90 mm.", tags="aaeon up squared x86"))
    out.append(S("UP 7000", 85.6, 56.5, _pi_holes(85.6, 56.5), header=PI_HDR, names=PI40, soc=(20, 20), heatsink=10,
                 ports=[("usb3x2", "R", 2.0), ("usb3", "R", 20.0), ("rj45", "R", 38.0), ("usbc", "B", 6.0), ("hdmi", "B", 22.0)],
                 desc="AAEON UP 7000 (Intel N100), Raspberry Pi B layout.", tags="aaeon up 7000 n100 x86"))
    out.append(S("Seeed ODYSSEY X86J4125", 110, 110, _corners(110, 110, 4), soc=(25, 25), heatsink=20, fan=True,
                 header=(20.0, 110 - 3.5 - P), names=PI40,
                 ports=[("rj45", "R", 6.0), ("rj45", "R", 24.0), ("usb3x2", "R", 44.0), ("hdmi", "B", 20.0), ("dc", "B", 4.0)],
                 desc="Seeed ODYSSEY X86J4125 (Celeron J4125 with an ATSAMD21 co-processor), 110 × 110 mm.", tags="seeed odyssey x86"))
    # ------------------------------------------------------------------ others
    out.append(S("Arduino UNO Q", 68.58, 53.34, [(13.97, 2.54), (15.24, 50.8), (66.04, 7.62), (66.04, 35.56)], color="pcb_teal", t=1.6,
                 hole_d=3.2, soc=(12, 12), ports=[("usbc", "L", 22.0)], source="datasheet",
                 desc="Arduino UNO Q: Qualcomm QRB2210 running Linux plus an STM32U585 MCU, UNO shield headers, an 8 × 13 blue LED matrix.",
                 tags="arduino uno q qualcomm linux sbc"))
    out.append(S("Particle Tachyon", 85, 56, _pi_holes(), header=PI_HDR, names=PI40, soc=(16, 16),
                 ports=[("usbc", "B", 6.5), ("usbc", "B", 22.0)],
                 desc="Particle Tachyon (Qualcomm QCM6490, 5G), Raspberry Pi form factor and HAT header.", tags="particle tachyon 5g qualcomm sbc"))
    out.append(S("Google Coral Dev Board", 88, 60, _corners(88, 60), header=(10.0, 60 - 3.5 - P), names=GENERIC40, soc=(40, 48), heatsink=14,
                 fan=True, ports=[("usb3", "R", 4.0), ("rj45", "R", 22.0), ("hdmi", "B", 26.0), ("usbc", "B", 6.0)],
                 tags="google coral dev board tpu edge ai"))
    out.append(S("Google Coral Dev Board Mini", 64, 48, _corners(64, 48), header=(5.0, 48 - 3.5 - P), names=GENERIC40, soc=(14, 14),
                 ports=[("usbc", "B", 6.0), ("usbc", "B", 20.0), ("microhdmi", "B", 34.0)], tags="google coral mini tpu"))
    out.append(S("FriendlyElec NanoPi R6S", 90, 62, _corners(90, 62), soc=(17, 17), heatsink=0,
                 ports=[("rj45", "R", 4.0), ("rj45", "R", 22.0), ("rj45", "R", 40.0), ("usb3", "B", 30.0), ("hdmi", "B", 50.0), ("usbc", "B", 6.0)],
                 desc="NanoPi R6S router board (RK3588S), three Ethernet ports.", tags="nanopi r6s rk3588s router"))
    out.append(S("FriendlyElec NanoPi M6", 90, 62, _corners(90, 62), soc=(17, 17), header=(18.0, 62 - 3.5 - P),
                 ports=[("usb3x2", "R", 4.0), ("rj45", "R", 24.0), ("hdmi", "B", 22.0), ("usbc", "B", 6.0)], tags="nanopi m6 rk3588s sbc"))
    out.append(S("FriendlyElec NanoPi NEO3", 48, 48, _corners(48, 48, 3), soc=(10, 10),
                 ports=[("rj45", "T", 16.0), ("usb1", "R", 16.0), ("usbc", "L", 18.0)], tags="nanopi neo3 rk3328 router"))
    out.append(S("Mango Pi MQ-Pro", 65, 30, [(3.5, 3.5), (61.5, 3.5), (3.5, 26.5), (61.5, 26.5)], t=1.4, soc=(10, 10),
                 header=(32.5 - 9.5 * P, 26.5 - P / 2), header_kind="pad", ports=[("minihdmi", "B", 8.0), ("usbc", "B", 37.0), ("usbc", "B", 49.5)],
                 desc="Mango Pi MQ-Pro (Allwinner D1 RISC-V), Pi Zero size.", tags="mango pi mq pro d1 risc-v"))
    return out
