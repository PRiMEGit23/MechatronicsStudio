"""BOM cost roll-up (INR/USD), by category, top cost drivers, quantity scaling."""
from __future__ import annotations

import csv
import io
from pathlib import Path


def bom_rollup(root: Path, bom_csv: str = "", path: str = "", build_qty: int = 1, usd_inr: float = 85.0,
               qty_discount_pct_at_10: float = 10.0) -> dict:
    """CSV columns: ref,description,part_number,qty,unit_cost,currency(INR|USD),supplier,category[,make_buy].
    usd_inr is an ASSUMED exchange rate unless the user gives one."""
    text = bom_csv or (root / path).read_text(encoding="utf-8")
    rows = list(csv.DictReader(io.StringIO(text.strip())))
    need = {"description", "qty", "unit_cost"}
    if not rows or not need <= set(rows[0]):
        return {"ok": False, "error": f"CSV needs at least columns {sorted(need)} (+ currency, category, supplier)"}
    total, by_cat, items, missing = 0.0, {}, [], []
    for r in rows:
        try:
            q, c = float(r["qty"] or 0), float(r["unit_cost"] or 0)
        except ValueError:
            missing.append(r.get("ref") or r["description"])
            continue
        if not c:
            missing.append(r.get("ref") or r["description"])
        inr = c * (usd_inr if (r.get("currency") or "INR").upper() == "USD" else 1.0)
        ext = q * inr
        total += ext
        cat = r.get("category") or "other"
        by_cat[cat] = by_cat.get(cat, 0) + ext
        items.append({"item": r.get("ref") or r["description"], "description": r["description"], "ext_inr": round(ext)})
    items.sort(key=lambda x: -x["ext_inr"])
    disc = (1 - qty_discount_pct_at_10 / 100) if build_qty >= 10 else 1.0
    md = ["# BOM cost roll-up", "", f"Exchange rate {usd_inr} INR/USD (ASSUMED unless stated). Build qty {build_qty}.", "",
          "| Category | INR per unit | share |", "|---|---|---|"]
    for k, v in sorted(by_cat.items(), key=lambda x: -x[1]):
        md.append(f"| {k} | {v:,.0f} | {100 * v / total:.0f}% |" if total else f"| {k} | 0 | - |")
    md += ["", f"**Unit total: ₹{total:,.0f} (≈ ${total / usd_inr:,.0f})**",
           f"Build of {build_qty}: ₹{total * build_qty * disc:,.0f}", "", "Top cost drivers:"]
    md += [f"{i + 1}. {x['item']} — ₹{x['ext_inr']:,}" for i, x in enumerate(items[:5])]
    if missing:
        md += ["", "Missing prices: " + ", ".join(missing)]
    (root / "BOM_COST.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    return {"ok": True, "unit_total_inr": round(total), "unit_total_usd": round(total / usd_inr, 2),
            "build_total_inr": round(total * build_qty * disc), "by_category_inr": {k: round(v) for k, v in by_cat.items()},
            "top_drivers": items[:5], "missing_prices": missing, "file": "BOM_COST.md"}
