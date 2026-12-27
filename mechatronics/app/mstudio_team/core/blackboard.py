"""Shared project state ("blackboard") every agent can read: spec, lock status, decisions, open issues.

Lives in <workspace>/<project>/ as DESIGN_SPEC.md + .team/state.json + DECISIONS.md, so the team's
work survives restarts and stays readable by humans.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

CONFIRM = re.compile(r"\b(lock|locked|confirm(ed)?|approved?|go ahead|looks good|lgtm|proceed)\b", re.I)
_REFUSE = re.compile(r"\b(not|never|no|cannot|without|unlock|before|until|unless|once|if|when|after)\b|n['\u2019]t\b", re.I)
_CHANGE = re.compile(r"^\W*(but|except|only|however|first|wait|hold on|change)\b|\bfirst\W*$", re.I)


def confirms(message: str) -> bool:
    """The user's message confirms the spec: "LOCK" does; "don't lock yet", "is it locked?" and
    "looks good, but make it 300 mm" do not. In doubt it is no: the user can always reply LOCK."""
    yes = False
    for clause in re.findall(r"[^.!?;,\n]+[.!?;,\n]?", message or ""):
        if _CHANGE.search(clause):
            return False
        if CONFIRM.search(clause):
            if _REFUSE.search(clause) or clause.rstrip().endswith("?"):
                return False
            yes = True
    return yes


def read_text(path: Path) -> str:
    """A project file's text: UTF-8, or the Windows code page that versions up to 0.1.0-beta.2 wrote."""
    data = path.read_bytes()
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        text = data.decode("cp1252", errors="replace")
    return text.replace("\r\n", "\n")


class Blackboard:
    def __init__(self, workspace: Path):
        self.workspace = workspace
        self.workspace.mkdir(parents=True, exist_ok=True)
        self.name: str | None = None
        self.state: dict = {}

    # ---------------------------------------------------------------- project
    @property
    def root(self) -> Path:
        if not self.name:
            raise RuntimeError("no project open: the Chief Engineer must call open_project first")
        return self.workspace / self.name

    def open(self, name: str) -> dict:
        slug = re.sub(r"[^a-z0-9_-]+", "_", name.lower()).strip("_") or "project"
        self.name = slug
        for sub in (".team", "exports/urdf", "pcb", "firmware", "analysis", "sim", "docs"):
            (self.root / sub).mkdir(parents=True, exist_ok=True)
        sf = self.root / ".team" / "state.json"
        self.state = json.loads(read_text(sf)) if sf.exists() else {
            "project": slug, "created": time.strftime("%Y-%m-%d %H:%M"), "spec_locked": False,
            "spec_version": "v0.1", "mode": "auto", "stage": "DISCOVERY", "decisions": [], "issues": [],
            "gates": {}}
        self.state.setdefault("gates", {})
        self._save()
        return {"project": slug, "folder": str(self.root), "stage": self.state["stage"],
                "spec_locked": self.state["spec_locked"], "existing_files": self.files()}

    def _save(self):
        (self.root / ".team" / "state.json").write_text(json.dumps(self.state, indent=2), encoding="utf-8")

    def files(self) -> list[str]:
        if not self.name:
            return []
        return sorted(str(p.relative_to(self.root)) for p in self.root.rglob("*")
                      if p.is_file() and ".team" not in p.parts)[:300]

    # ---------------------------------------------------------------- spec gate
    def write_spec(self, markdown: str) -> dict:
        if self.state.get("spec_locked"):
            v = self.state["spec_version"]
            major, minor = v.lstrip("v").split(".")
            self.state["spec_version"] = f"v{major}.{int(minor) + 1}"
            self.state["spec_locked"] = False
            self.state["stage"] = "DISCOVERY"
        (self.root / "DESIGN_SPEC.md").write_text(markdown, encoding="utf-8")
        self._save()
        return {"ok": True, "spec_version": self.state["spec_version"], "status": "DRAFT — ask the user to reply LOCK"}

    def lock_spec(self, last_user_message: str) -> dict:
        if not (self.root / "DESIGN_SPEC.md").exists():
            return {"ok": False, "error": "write_spec first"}
        if not confirms(last_user_message):
            return {"ok": False, "error": "The user has not confirmed the spec in their latest message. "
                                          "Show the spec summary and ask them to reply LOCK."}
        v = self.state["spec_version"]
        if v.startswith("v0."):
            self.state["spec_version"] = "v1.0"
        self.state["spec_locked"] = True
        self.state["stage"] = "SPEC_LOCKED"
        self.state["gates"]["SRR"] = {"verdict": "pass", "findings": [], "note": "spec locked by user",
                                      "t": time.strftime("%Y-%m-%d %H:%M"), "spec": self.state["spec_version"]}
        self._save()
        return {"ok": True, "spec_version": self.state["spec_version"], "stage": "SPEC_LOCKED"}

    @property
    def locked(self) -> bool:
        return bool(self.name and self.state.get("spec_locked"))

    def spec_text(self, limit: int = 6000) -> str:
        if not self.name or not (self.root / "DESIGN_SPEC.md").exists():
            return "(no DESIGN_SPEC yet)"
        t = read_text(self.root / "DESIGN_SPEC.md")
        return t if len(t) <= limit else t[:limit] + "\n…(truncated; read DESIGN_SPEC.md for all)"

    # ---------------------------------------------------------------- log
    GATE_FOR_STAGE = {"STAGE_2": "PDR", "STAGE_4": "PDR", "STAGE_5": "PDR", "STAGE_6": "PDR", "STAGE_7": "CDR", "COMPLETE": "PRR"}

    def set_stage(self, stage: str) -> dict:
        for prefix, gate in self.GATE_FOR_STAGE.items():
            if stage.upper().startswith(prefix):
                g = self.state["gates"].get(gate)
                if not g or g["verdict"] not in ("pass", "pass_with_actions"):
                    return {"ok": False, "error": f"{stage} needs the {gate} design review passed first "
                                                  f"(current: {g['verdict'] if g else 'not held'}). Run design_review(gate='{gate}')."}
        self.state["stage"] = stage
        self._save()
        return {"ok": True, "stage": stage}

    def log_decision(self, author: str, decision: str, rationale: str = "", affects: str = "") -> dict:
        self.root                               # says so when no project is open
        entry = {"t": time.strftime("%Y-%m-%d %H:%M"), "by": author, "decision": decision,
                 "why": rationale, "affects": affects}
        self.state["decisions"].append(entry)
        self._save()
        with (self.root / "DECISIONS.md").open("a", encoding="utf-8") as f:
            f.write(f"- **{entry['t']} · {author}** — {decision}"
                    + (f"  \n  _why:_ {rationale}" if rationale else "")
                    + (f"  \n  _affects:_ {affects}" if affects else "") + "\n")
        return {"ok": True, "decisions": len(self.state["decisions"])}

    def raise_issue(self, author: str, issue: str, owner: str = "") -> dict:
        self.root                               # says so when no project is open
        self.state["issues"].append({"by": author, "issue": issue, "owner": owner, "open": True})
        self._save()
        return {"ok": True, "open_issues": sum(1 for i in self.state["issues"] if i["open"])}

    def record_review(self, gate: str, verdict: str, findings: list[dict], reviewer: str, summary: str = "") -> dict:
        gate = gate.upper()
        if gate not in ("SRR", "PDR", "CDR", "PRR"):
            return {"ok": False, "error": "gate must be SRR, PDR, CDR or PRR"}
        if verdict not in ("pass", "pass_with_actions", "fail"):
            return {"ok": False, "error": "verdict must be pass | pass_with_actions | fail"}
        crit = [f for f in findings if str(f.get("severity", "")).lower() == "critical"]
        if verdict != "fail" and crit:
            verdict = "fail"
        self.state["gates"][gate] = {"verdict": verdict, "findings": findings, "reviewer": reviewer, "summary": summary,
                                     "t": time.strftime("%Y-%m-%d %H:%M"), "spec": self.state["spec_version"]}
        self._save()
        lines = ["# Design reviews", "", "Gates: SRR (requirements) → PDR (concept/preliminary) → CDR (detailed design) → PRR (production readiness).", ""]
        for g in ("SRR", "PDR", "CDR", "PRR"):
            r = self.state["gates"].get(g)
            if not r:
                continue
            lines += [f"## {g} — {r['verdict'].upper()} ({r['t']}, spec {r['spec']})", "", r.get("summary") or r.get("note", ""), ""]
            if r.get("findings"):
                lines += ["| # | severity | finding | owner | action |", "|---|---|---|---|---|"]
                for i, f in enumerate(r["findings"], 1):
                    lines.append(f"| {i} | {f.get('severity', '')} | {f.get('finding', '')} | {f.get('owner', '')} | {f.get('action', '')} |")
                lines.append("")
        (self.root / "REVIEWS.md").write_text("\n".join(lines), encoding="utf-8")
        return {"ok": True, "gate": gate, "verdict": verdict, "critical": len(crit), "findings": len(findings)}

    def summary(self) -> str:
        if not self.name:
            return "No project open."
        d = self.state["decisions"][-12:]
        iss = [i for i in self.state["issues"] if i["open"]][-8:]
        out = [f"Project: {self.name} | stage {self.state['stage']} | spec {self.state['spec_version']} "
               f"{'LOCKED' if self.state['spec_locked'] else 'not locked'} | mode {self.state.get('mode', 'auto')}"]
        if d:
            out.append("Recent decisions:\n" + "\n".join(f"- [{x['by']}] {x['decision']}" for x in d))
        gates = self.state.get("gates", {})
        if gates:
            out.append("Design reviews: " + ", ".join(f"{g} {v['verdict']}" for g, v in gates.items()))
        if iss:
            out.append("Open issues:\n" + "\n".join(f"- [{x['by']}→{x['owner'] or '?'}] {x['issue']}" for x in iss))
        return "\n".join(out)
