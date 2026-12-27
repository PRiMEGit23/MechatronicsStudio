"""Systems-engineering and quality records: requirements, traceability, DFMEA, risk register, trade studies.

Data lives in <project>/.team/*.json; every change re-renders a human-readable Markdown file in the
project root (REQUIREMENTS.md, TRACEABILITY.md, FMEA.md, RISKS.md, trade_studies/*.md).
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

CATS = {"system": "SYS", "mechanical": "MECH", "electrical": "ELEC", "software": "SW", "safety": "SAFE",
        "manufacturing": "MFG", "interface": "ICD", "regulatory": "REG", "performance": "PERF", "environment": "ENV"}
VERIF = ("analysis", "test", "inspection", "demonstration")


def _load(root: Path, name: str, default):
    f = root / ".team" / f"{name}.json"
    return json.loads(f.read_text()) if f.exists() else default


def _save(root: Path, name: str, data):
    (root / ".team").mkdir(parents=True, exist_ok=True)
    (root / ".team" / f"{name}.json").write_text(json.dumps(data, indent=2), encoding="utf-8")


def _md_table(rows: list[dict], cols: list[str]) -> str:
    out = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for r in rows:
        out.append("| " + " | ".join(str(r.get(c, "")).replace("|", "/").replace("\n", " ") for c in cols) + " |")
    return "\n".join(out)


# ------------------------------------------------------------------ requirements
def req_add(root: Path, text: str, category: str = "system", verification: str = "analysis",
            priority: str = "must", source: str = "user", rationale: str = "", parent: str = "",
            target: str = "", author: str = "") -> dict:
    cat = category.lower()
    if cat not in CATS:
        return {"ok": False, "error": f"category must be one of {list(CATS)}"}
    if verification.lower() not in VERIF:
        return {"ok": False, "error": f"verification must be one of {VERIF}"}
    reqs = _load(root, "requirements", [])
    n = 1 + sum(1 for q in reqs if q["id"].startswith(CATS[cat] + "-"))
    rid = f"{CATS[cat]}-{n:03d}"
    reqs.append({"id": rid, "text": text, "category": cat, "verification": verification.lower(), "priority": priority,
                 "source": source, "rationale": rationale, "parent": parent, "target": target, "status": "open",
                 "by": author, "t": time.strftime("%Y-%m-%d")})
    _save(root, "requirements", reqs)
    _render_reqs(root, reqs)
    return {"ok": True, "id": rid, "total": len(reqs)}


def req_update(root: Path, req_id: str, **fields) -> dict:
    reqs = _load(root, "requirements", [])
    for q in reqs:
        if q["id"] == req_id:
            q.update({k: v for k, v in fields.items() if k in ("text", "priority", "status", "target", "rationale", "verification")})
            _save(root, "requirements", reqs)
            _render_reqs(root, reqs)
            return {"ok": True, "requirement": q}
    return {"ok": False, "error": f"no requirement {req_id}"}


def req_list(root: Path, category: str = "") -> dict:
    reqs = _load(root, "requirements", [])
    return {"ok": True, "requirements": [q for q in reqs if not category or q["category"] == category.lower()]}


def _render_reqs(root: Path, reqs):
    (root / "REQUIREMENTS.md").write_text(
        "# Requirements\n\nVerification methods: analysis · test · inspection · demonstration.\n\n"
        + _md_table(reqs, ["id", "text", "target", "verification", "priority", "source", "status", "parent"]) + "\n", encoding="utf-8")


# ------------------------------------------------------------------ traceability
def trace_link(root: Path, req_id: str, artifact: str, kind: str = "design", status: str = "planned",
               evidence: str = "") -> dict:
    """kind: design (where it is satisfied) | verification (how it is proven). status: planned|pass|fail|waived."""
    reqs = {q["id"] for q in _load(root, "requirements", [])}
    if req_id not in reqs:
        return {"ok": False, "error": f"unknown requirement {req_id}"}
    links = _load(root, "trace", [])
    links = [l for l in links if not (l["req"] == req_id and l["artifact"] == artifact and l["kind"] == kind)]
    links.append({"req": req_id, "artifact": artifact, "kind": kind, "status": status, "evidence": evidence})
    _save(root, "trace", links)
    return trace_matrix(root)


def trace_matrix(root: Path) -> dict:
    reqs = _load(root, "requirements", [])
    links = _load(root, "trace", [])
    rows, uncovered, unverified, failed = [], [], [], []
    for q in reqs:
        d = [l for l in links if l["req"] == q["id"] and l["kind"] == "design"]
        v = [l for l in links if l["req"] == q["id"] and l["kind"] == "verification"]
        vstat = "pass" if v and all(l["status"] in ("pass", "waived") for l in v) else \
            "FAIL" if any(l["status"] == "fail" for l in v) else ("planned" if v else "—")
        rows.append({"req": q["id"], "requirement": q["text"][:80], "design": "; ".join(l["artifact"] for l in d) or "—",
                     "verification": "; ".join(f"{l['artifact']} ({l['status']})" for l in v) or "—", "V&V": vstat})
        if not d:
            uncovered.append(q["id"])
        if vstat in ("—", "planned"):
            unverified.append(q["id"])
        if vstat == "FAIL":
            failed.append(q["id"])
    n = len(reqs) or 1
    stats = {"requirements": len(reqs), "design_coverage_pct": round(100 * (len(reqs) - len(uncovered)) / n),
             "verified_pct": round(100 * (len(reqs) - len(unverified) - len(failed)) / n),
             "no_design": uncovered, "not_verified": unverified, "failed": failed}
    (root / "TRACEABILITY.md").write_text(
        "# Requirements traceability & verification matrix\n\n"
        f"Design coverage **{stats['design_coverage_pct']} %** · verified **{stats['verified_pct']} %** · "
        f"failed {len(failed)}\n\n" + _md_table(rows, ["req", "requirement", "design", "verification", "V&V"]) + "\n", encoding="utf-8")
    return {"ok": True, **stats}


# ------------------------------------------------------------------ DFMEA
def _ap(s, o, d):
    """Simplified AIAG-VDA action priority."""
    if s >= 9 and (o >= 4 or d >= 7) or s >= 7 and o >= 6 or s >= 7 and o >= 4 and d >= 7:
        return "H"
    if s >= 5 and (o >= 4 or d >= 7) or s >= 9:
        return "M"
    return "L"


def fmea_add(root: Path, item: str, failure_mode: str, effect: str, severity: int, cause: str, occurrence: int,
             controls: str, detection: int, action: str = "", owner: str = "", function: str = "") -> dict:
    for v, nm in ((severity, "severity"), (occurrence, "occurrence"), (detection, "detection")):
        if not 1 <= int(v) <= 10:
            return {"ok": False, "error": f"{nm} must be 1-10"}
    rows = _load(root, "fmea", [])
    s, o, d = int(severity), int(occurrence), int(detection)
    rows.append({"id": f"FM-{len(rows) + 1:03d}", "item": item, "function": function, "failure_mode": failure_mode,
                 "effect": effect, "S": s, "cause": cause, "O": o, "controls": controls, "D": d, "RPN": s * o * d,
                 "AP": _ap(s, o, d), "action": action, "owner": owner})
    _save(root, "fmea", rows)
    return fmea_report(root)


def fmea_report(root: Path) -> dict:
    rows = sorted(_load(root, "fmea", []), key=lambda x: ({"H": 0, "M": 1, "L": 2}[x["AP"]], -x["RPN"]))
    (root / "FMEA.md").write_text(
        "# Design FMEA\n\nS = severity, O = occurrence, D = detection (1-10). AP = action priority "
        "(simplified AIAG-VDA: H must act, M should act, L could act).\n\n"
        + _md_table(rows, ["id", "item", "failure_mode", "effect", "S", "cause", "O", "controls", "D", "RPN", "AP", "action", "owner"]) + "\n", encoding="utf-8")
    high = [r["id"] for r in rows if r["AP"] == "H" and not r["action"]]
    return {"ok": True, "entries": len(rows), "high_priority": [r["id"] for r in rows if r["AP"] == "H"],
            "high_without_action": high, "top": rows[:5]}


# ------------------------------------------------------------------ risk register
def risk_add(root: Path, title: str, category: str, likelihood: int, impact: int, mitigation: str,
             owner: str = "", trigger: str = "") -> dict:
    rows = _load(root, "risks", [])
    score = int(likelihood) * int(impact)
    level = "HIGH" if score >= 15 else "MEDIUM" if score >= 8 else "LOW"
    rows.append({"id": f"RISK-{len(rows) + 1:02d}", "title": title, "category": category, "L": likelihood, "I": impact,
                 "score": score, "level": level, "mitigation": mitigation, "trigger": trigger, "owner": owner, "status": "open"})
    _save(root, "risks", rows)
    srt = sorted(rows, key=lambda r: -r["score"])
    (root / "RISKS.md").write_text("# Risk register\n\nL x I on 1-5 scales; >= 15 HIGH, >= 8 MEDIUM.\n\n"
                                   + _md_table(srt, ["id", "title", "category", "L", "I", "score", "level", "mitigation", "trigger", "owner", "status"]) + "\n", encoding="utf-8")
    return {"ok": True, "id": rows[-1]["id"], "level": level, "open_high": [r["id"] for r in rows if r["level"] == "HIGH"]}


# ------------------------------------------------------------------ trade study
def trade_study(root: Path, title: str, options: list[str], criteria: list[dict], scores: dict) -> dict:
    """criteria: [{"name": "cost", "weight": 3}, ...]; scores: {"option": [score per criterion 1-10]}."""
    W = [float(c["weight"]) for c in criteria]
    if any(len(scores.get(o, [])) != len(W) for o in options):
        return {"ok": False, "error": "each option needs one score per criterion"}

    def rank(weights):
        tot = sum(weights)
        return sorted(((sum(w * s for w, s in zip(weights, scores[o])) / tot, o) for o in options), reverse=True)

    base = rank(W)
    flips = []
    for i, c in enumerate(criteria):
        for f in (0.8, 1.2):
            w2 = W.copy()
            w2[i] *= f
            if rank(w2)[0][1] != base[0][1]:
                flips.append(f"{c['name']} x{f}")
    rows = [{"option": o, "weighted_score": round(sc, 2), **{c["name"]: scores[o][i] for i, c in enumerate(criteria)}}
            for sc, o in base]
    slug = re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")[:40]
    d = root / "trade_studies"
    d.mkdir(exist_ok=True)
    margin = round(base[0][0] - base[1][0], 2) if len(base) > 1 else None
    (d / f"{slug}.md").write_text(
        f"# Trade study: {title}\n\nWeights: " + ", ".join(f"{c['name']} {c['weight']}" for c in criteria)
        + "\n\n" + _md_table(rows, ["option", "weighted_score"] + [c["name"] for c in criteria])
        + f"\n\nWinner **{base[0][1]}** by {margin}. Robust to ±20 % weight changes: "
        + ("yes" if not flips else "NO — flips when " + ", ".join(flips)) + "\n", encoding="utf-8")
    return {"ok": True, "winner": base[0][1], "margin": margin, "ranking": rows, "robust": not flips,
            "sensitive_to": flips, "file": f"trade_studies/{slug}.md"}
