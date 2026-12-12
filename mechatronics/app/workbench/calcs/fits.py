"""ISO 286 limits and fits (sizes up to 120 mm) and ISO 2768 general tolerances."""
from __future__ import annotations

from . import calc

# Size ranges: (over, up_to_including)
RANGES = [(0, 3), (3, 6), (6, 10), (10, 18), (18, 30), (30, 50), (50, 80), (80, 120)]
IT = {  # standard tolerance grades, micrometres
    5: [4, 5, 6, 8, 9, 11, 13, 15], 6: [6, 8, 9, 11, 13, 16, 19, 22], 7: [10, 12, 15, 18, 21, 25, 30, 35],
    8: [14, 18, 22, 27, 33, 39, 46, 54], 9: [25, 30, 36, 43, 52, 62, 74, 87],
    10: [40, 48, 58, 70, 84, 100, 120, 140], 11: [60, 75, 90, 110, 130, 160, 190, 220]}
# Shaft fundamental deviations (micrometres): upper deviation es for d..h, lower deviation ei for k..s
ES = {"d": [-20, -30, -40, -50, -65, -80, -100, -120], "e": [-14, -20, -25, -32, -40, -50, -60, -72],
      "f": [-6, -10, -13, -16, -20, -25, -30, -36], "g": [-2, -4, -5, -6, -7, -9, -10, -12], "h": [0] * 8}
EI = {"k": [0, 1, 1, 1, 2, 2, 2, 3], "m": [2, 4, 6, 7, 8, 9, 11, 13], "n": [4, 8, 10, 12, 15, 17, 20, 23],
      "p": [6, 12, 15, 18, 22, 26, 32, 37]}
# r and s split the ranges above 50 mm
EI_SPLIT = {"r": [(3, 10), (6, 15), (10, 19), (18, 23), (30, 28), (50, 34), (65, 41), (80, 43), (100, 51), (120, 54)],
            "s": [(3, 14), (6, 19), (10, 23), (18, 28), (30, 35), (50, 43), (65, 53), (80, 59), (100, 71), (120, 79)]}


def _idx(size):
    if not 0 < size <= 120:
        raise ValueError("this table covers nominal sizes 0 < d <= 120 mm")
    for i, (a, b) in enumerate(RANGES):
        if a < size <= b:
            return i


def _split(table, size):
    for upto, v in table:
        if size <= upto:
            return v
    raise ValueError("size out of range")


def _parse(code):
    letters = "".join(ch for ch in code if ch.isalpha())
    grade = int("".join(ch for ch in code if ch.isdigit()))
    return letters, grade


def shaft_limits(size, code):
    L, g = _parse(code)
    i, it = _idx(size), IT[g][_idx(size)]
    L = L.lower()
    if L == "js":
        return it / 2, -it / 2
    if L in ES:
        es = ES[L][i]
        return es, es - it
    if L == "k":
        ei = EI["k"][i] if 4 <= g <= 7 else 0
    elif L in EI:
        ei = EI[L][i]
    elif L in EI_SPLIT:
        ei = _split(EI_SPLIT[L], size)
    else:
        raise ValueError(f"shaft letter '{L}' not tabulated (have d e f g h js k m n p r s)")
    return ei + it, ei


def hole_limits(size, code):
    L, g = _parse(code)
    it = IT[g][_idx(size)]
    L = L.upper()
    if L == "H":
        return it, 0
    if L == "JS":
        return it / 2, -it / 2
    if L in ("D", "E", "F", "G"):
        EI_ = -ES[L.lower()][_idx(size)]
        return EI_ + it, EI_
    raise ValueError(f"hole letter '{L}' not tabulated (have D E F G H JS); use a hole-basis fit like H7/xx")


@calc("fits", "ISO 286 fit: hole and shaft limits, clearance/interference, fit type (sizes <= 120 mm).",
      size_mm="nominal size", hole="hole class, e.g. H7", shaft="shaft class, e.g. g6, h6, k6, p6, s6")
def iso_fit(size_mm: float, hole: str = "H7", shaft: str = "g6"):
    hu, hl = hole_limits(size_mm, hole)
    su, sl = shaft_limits(size_mm, shaft)
    cmax, cmin = hu - sl, hl - su
    kind = "clearance" if cmin >= 0 else ("interference" if cmax <= 0 else "transition")
    um = lambda v: round(v / 1000, 4)
    return {"hole_mm": [round(size_mm + um(hl), 4), round(size_mm + um(hu), 4)], "hole_dev_um": [hl, hu],
            "shaft_mm": [round(size_mm + um(sl), 4), round(size_mm + um(su), 4)], "shaft_dev_um": [sl, su],
            "max_clearance_um": cmax, "min_clearance_um": cmin, "fit": kind,
            "note": "negative clearance = interference. FDM prints cannot hold ISO grades; use for machined "
                    "parts, bearings and shafts. Printed fits use clr_slide / clr_press.",
            "formula": "ISO 286-1/-2 IT grades and fundamental deviations"}


ISO2768 = {  # (over, up_to): f, m, c, v  (+/- mm)
    (0.5, 3): (0.05, 0.1, 0.2, None), (3, 6): (0.05, 0.1, 0.3, 0.5), (6, 30): (0.1, 0.2, 0.5, 1.0),
    (30, 120): (0.15, 0.3, 0.8, 1.5), (120, 400): (0.2, 0.5, 1.2, 2.5), (400, 1000): (0.3, 0.8, 2.0, 4.0),
    (1000, 2000): (0.5, 1.2, 3.0, 6.0)}


@calc("fits", "ISO 2768-1 general tolerance for a linear dimension (classes f, m, c, v).",
      size_mm="nominal size", tol_class="f|m|c|v")
def iso2768(size_mm: float, tol_class: str = "m"):
    k = "fmcv".index(tol_class.lower())
    for (a, b), vals in ISO2768.items():
        if a < size_mm <= b or (a == 0.5 and size_mm == 0.5):
            if vals[k] is None:
                raise ValueError("no value for this class/size")
            return {"tolerance_pm_mm": vals[k], "class": tol_class, "formula": "ISO 2768-1 table 1"}
    raise ValueError("size outside 0.5-2000 mm")
