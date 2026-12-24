"""Compile the project's Markdown records into one self-contained HTML design package."""
from __future__ import annotations

import html
import re
import time
from pathlib import Path

ORDER = ["DESIGN_SPEC.md", "REQUIREMENTS.md", "TRACEABILITY.md", "01_*.md", "02_*.md", "03_*.md", "04_*.md",
         "05_*.md", "06_*.md", "07_*.md", "REVIEWS.md", "FMEA.md", "RISKS.md", "BOM_COST.md", "trade_studies/*.md",
         "DECISIONS.md", "docs/*.md"]

CSS = """body{font:15px/1.55 system-ui,Segoe UI,Roboto,sans-serif;max-width:1100px;margin:auto;padding:24px 32px;color:#1c1f23}
h1{border-bottom:2px solid #333;padding-bottom:6px}h2{margin-top:2em;border-bottom:1px solid #ccc}
table{border-collapse:collapse;margin:12px 0;font-size:13px}td,th{border:1px solid #ccc;padding:4px 8px;vertical-align:top}
th{background:#f2f4f7}code,pre{background:#f5f5f5;border-radius:4px}pre{padding:10px;overflow:auto}
nav{background:#f7f8fa;padding:12px 18px;border-radius:8px}section{page-break-before:always}
.meta{color:#666}@media print{nav{display:none}body{max-width:none}}"""


def _inline(t: str) -> str:
    t = html.escape(t)
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
    t = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", t)
    t = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<i>\1</i>", t)
    t = re.sub(r"_([^_]+)_", r"<i>\1</i>", t)
    return t


def md_to_html(md: str) -> str:
    out, lines, i = [], md.splitlines(), 0
    while i < len(lines):
        ln = lines[i]
        if ln.startswith("```"):
            j = i + 1
            while j < len(lines) and not lines[j].startswith("```"):
                j += 1
            out.append("<pre><code>" + html.escape("\n".join(lines[i + 1:j])) + "</code></pre>")
            i = j + 1
            continue
        if ln.startswith("|") and i + 1 < len(lines) and re.match(r"^\|?\s*:?-{2,}", lines[i + 1]):
            hdr = [c.strip() for c in ln.strip("|").split("|")]
            rows = []
            i += 2
            while i < len(lines) and lines[i].startswith("|"):
                rows.append([c.strip() for c in lines[i].strip("|").split("|")])
                i += 1
            out.append("<table><tr>" + "".join(f"<th>{_inline(h)}</th>" for h in hdr) + "</tr>"
                       + "".join("<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in r) + "</tr>" for r in rows) + "</table>")
            continue
        m = re.match(r"^(#{1,6})\s+(.*)", ln)
        if m:
            lvl = min(len(m.group(1)) + 1, 6)
            out.append(f"<h{lvl}>{_inline(m.group(2))}</h{lvl}>")
        elif re.match(r"^\s*([-*]|\d+\.)\s+", ln):
            tag = "ol" if re.match(r"^\s*\d+\.", ln) else "ul"
            items = []
            while i < len(lines) and re.match(r"^\s*([-*]|\d+\.)\s+", lines[i]):
                items.append(re.sub(r"^\s*([-*]|\d+\.)\s+", "", lines[i]))
                i += 1
            out.append(f"<{tag}>" + "".join(f"<li>{_inline(x)}</li>" for x in items) + f"</{tag}>")
            continue
        elif ln.strip():
            out.append(f"<p>{_inline(ln)}</p>")
        i += 1
    return "\n".join(out)


def design_package(root: Path, title: str = "") -> dict:
    files, seen = [], set()
    for pat in ORDER:
        for f in sorted(root.glob(pat)):
            if f.is_file() and f not in seen:
                seen.add(f)
                files.append(f)
    if not files:
        return {"ok": False, "error": "no Markdown records in the project yet"}
    name = title or root.name.replace("_", " ").title()
    toc, body = [], []
    for n, f in enumerate(files, 1):
        rel = f.relative_to(root).as_posix()
        toc.append(f'<li><a href="#s{n}">{html.escape(rel)}</a></li>')
        body.append(f'<section id="s{n}"><p class="meta">{html.escape(rel)}</p>{md_to_html(f.read_text(encoding="utf-8"))}</section>')
    doc = (f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>{html.escape(name)} — Design Package</title>"
           f"<style>{CSS}</style></head><body><h1>{html.escape(name)} — Design Package</h1>"
           f"<p class='meta'>Generated {time.strftime('%Y-%m-%d %H:%M')} by mstudio-agent · {len(files)} records</p>"
           f"<nav><b>Contents</b><ol>{''.join(toc)}</ol></nav>{''.join(body)}</body></html>")
    out = root / "docs" / "Design_Package.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(doc, encoding="utf-8")
    return {"ok": True, "file": "docs/Design_Package.html", "sections": [f.relative_to(root).as_posix() for f in files],
            "note": "Open in a browser; Print → Save as PDF for a PDF."}
