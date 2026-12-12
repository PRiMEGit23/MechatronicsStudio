"""Materials database for the Materials Engineer (and FEA)."""
from __future__ import annotations

import json
from pathlib import Path

_DB = json.loads((Path(__file__).parent / "data" / "materials.json").read_text())
_ALIASES = {k.lower(): k for k in _DB}
for k, v in _DB.items():
    for a in v.get("aliases", []):
        _ALIASES[a.lower()] = k


def get_material(name: str) -> dict | None:
    key = _ALIASES.get((name or "").strip().lower())
    return {"id": key, **_DB[key]} if key else None


def material_get(name: str) -> dict:
    m = get_material(name)
    return m or {"ok": False, "error": f"unknown material '{name}'", "available": sorted(_DB)}


def material_list(category: str = "", printable_only: bool = False) -> dict:
    rows = []
    for k, v in _DB.items():
        if category and v["category"] != category:
            continue
        if printable_only and not v.get("printable"):
            continue
        rows.append({"id": k, "name": v["name"], "category": v["category"], "E_MPa": v["E_MPa"],
                     "yield_MPa": v["yield_MPa"], "density_g_cm3": v["density_g_cm3"],
                     "max_service_C": v.get("max_service_C"),
                     "specific_stiffness": round(v["E_MPa"] / v["density_g_cm3"], 0)})
    return {"ok": True, "materials": rows,
            "note": "Printed values are XY-plane, 100 % infill estimates; verify with vendor TDS."}


def material_compare(names: list[str], criterion: str = "specific_stiffness") -> dict:
    rows = []
    for n in names:
        m = get_material(n)
        if not m:
            rows.append({"id": n, "error": "unknown"})
            continue
        rows.append({"id": m["id"], "E_MPa": m["E_MPa"], "yield_MPa": m["yield_MPa"],
                     "density": m["density_g_cm3"], "max_service_C": m.get("max_service_C"),
                     "specific_stiffness": m["E_MPa"] / m["density_g_cm3"],
                     "specific_strength": m["yield_MPa"] / m["density_g_cm3"],
                     "cost_rel": m.get("cost_rel")})
    valid = [r for r in rows if "error" not in r and r.get(criterion) is not None]
    valid.sort(key=lambda r: r[criterion], reverse=criterion != "cost_rel")
    return {"ok": True, "criterion": criterion, "ranking": valid,
            "unknown": [r["id"] for r in rows if "error" in r]}
