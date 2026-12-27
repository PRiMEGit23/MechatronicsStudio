"""The team's advice API, shared by the Studio chat (the chief's consult_team tool) and LM Studio
(MCP tools ask_team, ask_department, design_review).

  ask_team:        the leads triage the question (one short routing call), each chosen lead answers
                   (asking their specialists when needed), and the answers are combined.
  ask_department:  one department's lead answers.
  design_review:   all three leads review a spec and list findings.

Answers are short (`answer`); the department reports go in `summary` for whoever wants more.
Leads only advise here: they read the design and use the library, materials and calculation
tools, but write nothing. Every call has a deadline and a depth limit.
"""
from __future__ import annotations

import json
import os
import re
import time
import uuid
from pathlib import Path
from typing import Any

from workbench.common import clip

from ..config import ROOT, load_config
from ..llm import LLMError
from .blackboard import Blackboard
from .estimate import NOTE, is_estimate
from .roster import AgentDef, Roster
from .runtime import Cancelled, CadBridge, TeamRuntime, consult_def

DEPARTMENTS = ("mechanical", "electronics", "communication")

_KEYWORDS = {
    "mechanical": ("bracket", "mount", "frame", "housing", "enclosure", "gear", "shaft", "bearing", "arm", "link",
                   "joint", "torque", "stiff", "stress", "material", "print", "cad", "fastener", "screw", "weld",
                   "sheet", "cnc", "mechanism", "load", "deflection", "thermal", "heat"),
    "electronics": ("servo", "motor", "driver", "power", "battery", "voltage", "current", "pcb", "circuit",
                    "sensor", "wiring", "harness", "connector", "regulator", "esc", "relay", "led", "supply"),
    "communication": ("firmware", "code", "arduino", "esp32", "pico", "raspberry", "uart", "i2c", "spi", "can",
                      "wifi", "bluetooth", "ros", "control", "pid", "kinematic", "pwm", "protocol", "network"),
}


class _Quiet:
    """Events for a caller with no panel (MCP): nothing shown, stop at the deadline."""

    def __init__(self, deadline: float, inner: Any = None):
        self.deadline, self.inner = deadline, inner

    def __getattr__(self, name):
        if self.inner is not None:
            return getattr(self.inner, name)
        return lambda *a, **k: None

    def ask_permission(self, call_id, title):
        return self.inner.ask_permission(call_id, title) if self.inner is not None else "deny"

    def cancelled(self) -> bool:
        if time.monotonic() > self.deadline:
            return True
        return bool(self.inner is not None and self.inner.cancelled())


class Team:
    def __init__(self, cfg: dict | None = None, *, llm: Any = None, cad: CadBridge | None = None,
                 events: Any = None, roster: Roster | None = None):
        self.cfg = cfg or load_config()
        self.llm = llm
        self.cad = cad
        self.events = events
        self.roster = roster or Roster(ROOT / self.cfg.get("agents_dir", "agents"))
        rules = ROOT / "config" / "shared_rules.md"
        self.rules = rules.read_text(encoding="utf-8") if rules.exists() else ""
        self.timeout = float(self.cfg.get("team", {}).get("timeout_s", 600))
        self.max_chars = int(self.cfg.get("team", {}).get("max_answer_chars", 4000))

    # ------------------------------------------------------------------ plumbing
    def _runtime(self, deadline: float) -> TeamRuntime:
        ws = Path(os.path.expanduser(self.cfg["workspace"]))
        return TeamRuntime(self.roster, Blackboard(ws), self.cfg, _Quiet(deadline, self.events), self.cad,
                           self.rules, llm=self.llm, consult_mode=True)

    def lead(self, dept: str) -> AgentDef | None:
        return next((l for l in self.roster.leads() if l.department == dept), None)

    def _ask_lead(self, rt: TeamRuntime, dept: str, question: str, context: str) -> str:
        lead = self.lead(dept)
        if lead is None:
            return f"(no {dept} lead in the team)"
        brief = question if not context else f"{question}\n\nContext:\n{context}"
        # A card in the Studio chat: who is answering (a rated answer names the department from it).
        cid = f"lead-{uuid.uuid4().hex[:8]}"
        rt.ev.tool_start(cid, f"{self.roster.label(lead)} answers: {clip(question, 90)}", "think", {"question": question})
        try:
            report = rt._loop(consult_def(lead), [{"role": "user", "content": brief}], depth=1)
        except Cancelled:
            rt.ev.tool_end(cid, False, "Stopped")
            return f"({dept} lead ran out of time)"
        except LLMError:
            rt.ev.tool_end(cid, False, "Model error")
            raise
        rt.ev.tool_end(cid, True, report)
        return report

    def _marked(self, rt: TeamRuntime, text: str) -> dict:
        """The answer cut to length, with the estimate note when its numbers have nothing behind them."""
        guess = is_estimate(text, rt.tool_results)
        answer = text
        if len(text) > self.max_chars:            # the end goes, at a line, and not the middle
            kept = text[:self.max_chars]
            answer = kept[:max(kept.rfind("\n"), self.max_chars // 2)].rstrip() + "\n\n(Shortened. Ask for the rest.)"
        return {"answer": f"{answer}\n\n{NOTE}" if guess else answer, "estimate": guess}

    def _chat(self, rt: TeamRuntime, system: str, user: str) -> str:
        resp = rt._llm(self.roster.chief).chat([{"role": "system", "content": system},
                                                {"role": "user", "content": user}], None)
        return (resp.get("content") or "").strip()

    # ------------------------------------------------------------------ routing
    def route(self, rt: TeamRuntime, question: str, context: str = "") -> list[str]:
        leads = "\n".join(f"- {d}: {self.lead(d).summary if self.lead(d) else ''}" for d in DEPARTMENTS)
        system = ("You are the department leads of a mechatronics team deciding who answers a question. "
                  f"Departments:\n{leads}\nReply with JSON only: {{\"departments\": [...]}} naming one to three "
                  "departments, most relevant first. Name only the ones the question really needs.")
        try:
            text = self._chat(rt, system, question + (f"\n\nContext: {clip(context, 600)}" if context else ""))
            picked = parse_departments(text)
            if picked:
                return picked
        except LLMError:
            raise
        except Exception:
            pass
        return keyword_route(question + " " + context)

    # ------------------------------------------------------------------ public API
    def ask_team(self, question: str, context: str = "") -> dict:
        deadline = time.monotonic() + self.timeout
        rt = self._runtime(deadline)
        depts = self.route(rt, question, context)
        reports: dict[str, str] = {}
        for d in depts:
            if time.monotonic() > deadline:
                reports[d] = "(skipped: out of time)"
                continue
            reports[d] = self._ask_lead(rt, d, question, context)
        if len(reports) == 1:
            answer = next(iter(reports.values()))
        else:
            joined = "\n\n".join(f"## {d.capitalize()} lead\n{clip(r, 2500)}" for d, r in reports.items())
            try:
                answer = self._chat(rt, self.roster.chief.prompt[:1500] + "\n\nCombine the department answers "
                                    "below into one practical answer for the engineer: the design in a few "
                                    "steps, key numbers with units, parts, and the main risks. Under 250 words, "
                                    "plain words, no preamble.",
                                    f"Question: {question}\n\n{joined}") or joined
            except LLMError:
                answer = joined
        return {**self._marked(rt, answer), "departments": list(reports),
                "summary": summarize(reports)}

    def ask_department(self, dept: str, question: str, context: str = "") -> dict:
        dept = (dept or "").strip().lower()
        if dept not in DEPARTMENTS:
            return {"error": f"unknown department '{dept}'; use one of: {', '.join(DEPARTMENTS)}"}
        rt = self._runtime(time.monotonic() + self.timeout)
        report = self._ask_lead(rt, dept, question, context)
        return {"department": dept, **self._marked(rt, report), "summary": clip(report, 6000)}

    def design_review(self, spec: str) -> dict:
        deadline = time.monotonic() + self.timeout
        rt = self._runtime(deadline)
        ask = ("Review this design spec from your department's point of view. Reply with a JSON list only: "
               "[{\"severity\": \"critical|major|minor\", \"finding\": \"...\", \"action\": \"...\"}], "
               "at most five findings, most serious first. critical: built as specified it will hurt someone, break "
               "or not work, and you can show it with a number or a rule; major: a requirement or margin is missed; "
               "minor: an improvement. Judge the design for the use the spec states, not a harsher one. A detail the "
               "spec leaves open is at most minor. Standard modules contain what they are sold with (a dev board has "
               "its regulator and USB protection). A sound design has few findings or none: then reply [].\n\nSPEC:\n"
               + clip(spec, 12000))
        findings, reports = [], {}
        for d in DEPARTMENTS:
            if time.monotonic() > deadline:
                reports[d] = "(skipped: out of time)"
                continue
            text = self._ask_lead(rt, d, ask, "")
            reports[d] = text
            for f in parse_findings(text):
                findings.append({"department": d, **f})
        findings = self._confirm(rt, spec, findings)
        findings.sort(key=lambda f: ("critical", "major", "minor").index(f["severity"]))
        sev = {f.get("severity") for f in findings}
        verdict = "fail" if "critical" in sev else ("pass_with_actions" if findings else "pass")
        guess = is_estimate("\n".join(f"{f['finding']} {f['action']}" for f in findings), rt.tool_results)
        out = {"verdict": verdict, "findings": findings[:15], "estimate": guess, "summary": summarize(reports)}
        return {**out, "note": NOTE} if guess else out


    def _confirm(self, rt: TeamRuntime, spec: str, findings: list[dict]) -> list[dict]:
        """A second look at every critical finding, since one alone fails the design: those the spec does not
        bear out become major, with the reason. No clear answer about a finding leaves it critical."""
        critical = [f for f in findings if f["severity"] == "critical"]
        if not critical:
            return findings
        listed = "\n".join(f"{i}. {f['finding']}" for i, f in enumerate(critical, 1))
        try:
            reply = self._chat(rt, "You check review findings against a design spec. A finding is confirmed when the spec as "
                               "written leads to injury, damage or a design that does not work. It is not confirmed when it "
                               "rests on something the spec does not say, on a harsher use than stated, or on a fault that a "
                               "standard module does not have (a dev board has its own 3.3 V regulator and runs from USB "
                               "500 mA). When in doubt, confirm.\n" + self.rules[self.rules.find("### Facts"):][:2500] +
                               "\nReply with a JSON list only: [{\"n\": 1, \"confirmed\": true, \"why\": \"...\"}]",
                               f"SPEC:\n{clip(spec, 12000)}\n\nFINDINGS:\n{listed}")
            for row in json.loads(re.search(r"\[.*\]", reply, re.S).group(0), strict=False):
                n = row.get("n")
                if row.get("confirmed") is False and isinstance(n, int) and 0 < n <= len(critical):
                    critical[n - 1].update(severity="major", checked=clip(str(row.get("why", "")), 200))
        except (LLMError, ValueError, AttributeError, TypeError):
            pass
        return findings


# ---------------------------------------------------------------------------- parsing helpers
def parse_departments(text: str) -> list[str]:
    m = re.search(r"\{.*\}", text or "", re.S)
    names: list[str] = []
    if m:
        try:
            v = json.loads(m.group(0)).get("departments", [])
            names = [str(x).lower().strip() for x in v] if isinstance(v, list) else []
        except (ValueError, AttributeError):
            names = []
    if not names:
        names = [d for d in DEPARTMENTS if d in (text or "").lower()]
    out = []
    for n in names:
        for d in DEPARTMENTS:
            if n.startswith(d[:4]) and d not in out:
                out.append(d)
    return out[:3]


def keyword_route(text: str) -> list[str]:
    t = text.lower()
    scores = {d: sum(1 for k in ks if k in t) for d, ks in _KEYWORDS.items()}
    picked = [d for d, s in sorted(scores.items(), key=lambda x: -x[1]) if s > 0]
    return picked or list(DEPARTMENTS)


def parse_findings(text: str) -> list[dict]:
    """The findings in a department's reply. One broken entry (local models drop a quote now and then) costs
    nothing but that entry's own punctuation."""
    text = (text or "").strip()
    found = re.search(r"\[.*\]", text, re.S)
    if not found:
        return [{"severity": "minor", "finding": clip(text, 400), "action": ""}] if text else []
    try:
        rows = json.loads(found.group(0), strict=False)
    except ValueError:
        rows = []
        for item in re.findall(r"\{[^{}]*\}", found.group(0)):
            try:
                rows.append(json.loads(item, strict=False))
            except ValueError:
                row = dict(re.findall(r'"(finding|action)"\s*:\s*"((?:[^"\\]|\\.)*)"', item))
                level = re.search(r'"severity"[^a-z]*(critical|major|minor)', item, re.I)
                rows.append({**row, "severity": level.group(1) if level else "minor"})
        if not any(isinstance(f, dict) and f.get("finding") for f in rows):
            return [{"severity": "minor", "finding": clip(text, 400), "action": ""}]
    out, seen = [], set()
    for f in rows if isinstance(rows, list) else []:
        if isinstance(f, dict) and f.get("finding") and f["finding"] not in seen:
            seen.add(f["finding"])
            s = str(f.get("severity", "minor")).lower()
            out.append({"severity": s if s in ("critical", "major", "minor") else "minor",
                        "finding": clip(str(f["finding"]), 400), "action": clip(str(f.get("action", "")), 300)})
    return out


def summarize(reports: dict[str, str]) -> str:
    return "\n\n".join(f"{d.capitalize()}: {clip(r, 1500)}" for d, r in reports.items())
