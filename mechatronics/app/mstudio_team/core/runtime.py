"""Team runtime: the Chief Engineer, department leads and specialists, each a tool-using LLM loop.

  user ⇄ Chief Engineer ──delegate_to_lead──▶ Lead ──delegate_to_member──▶ Specialist
                                                 └──consult_lead──▶ other Lead (answers only)

All agents share one model endpoint by default (sequential turns suit a single 16 GB GPU); any agent
may name its own `model`. Every tool call and delegation is reported to the UI as a tool card, so
the Mechatronics Studio Assistant panel shows who is doing what.
"""
from __future__ import annotations

import json
import os
import re
import threading
import uuid
from pathlib import Path
from typing import Any, Callable, Protocol

from workbench.common import ToolSpec, clip, obj, resolve_in
from workbench.registry import build_workbench_tools

from .plain_math import plain_math
from .blackboard import Blackboard, confirms
from ..llm import LLM, LLMError, assistant_message, from_config, list_models
from .roster import AgentDef, Roster

CAD_READ = {"inspect_design", "measure", "screenshot", "body_topology", "find_commands",
            "skill_reference", "pending", "list_commands", "describe_command", "check_parameters"}
CAD_LOOK = {"inspect_design", "measure", "screenshot", "body_topology", "pending"}   # for those who do not model
CAD_EXPORT = {"export"}
# What an agent may use when it only advises (ask_team, ask_department, design_review): reading
# the design, the parts library, materials and calculations; nothing that writes.
CONSULT_GROUPS = ("cad_read", "library", "materials", "calc")


def consult_def(a: AgentDef) -> AgentDef:
    return AgentDef(**{**a.__dict__, "tools": [t for t in a.tools if t in CONSULT_GROUPS]})


class Cancelled(Exception):
    pass


class Events(Protocol):
    def tool_start(self, call_id: str, title: str, kind: str, raw: dict | None = None) -> None: ...
    def tool_end(self, call_id: str, ok: bool, text: str) -> None: ...
    def message(self, text: str) -> None: ...
    def thought(self, text: str) -> None: ...
    def plan(self, entries: list[dict]) -> None: ...
    def ask_permission(self, call_id: str, title: str) -> str: ...   # "allow" | "always" | "deny"
    def cancelled(self) -> bool: ...


class CadBridge:
    """Mechatronics Studio tools from the MCP server the panel handed us (or one we started)."""

    def __init__(self, client):
        self.client = client
        self.folder: Callable[[], Path | None] | None = None      # the open project's folder, set by the runtime
        self.tools = {t["name"]: t for t in client.tools}
        # Tools callable by name but not listed in the core listing.
        for extra, desc, schema in (
            ("export", "Export the design: path (.step .3mf .stl .urdf .mjcf …), format?, bodies?, quality?",
             obj({"path": {"type": "string"}, "format": {"type": "string"},
                  "bodies": {"type": "array", "items": {"type": "string"}}, "quality": {"type": "string"}}, ["path"])),
            ("open", "Open/import a file (STEP, KiCad .kicad_pcb, .mstudio …) into Mechatronics Studio.",
             obj({"path": {"type": "string"}, "new_tab": {"type": "boolean"}}, ["path"])),
            ("execute", "Run one Mechatronics Studio command: {command, params}.",
             obj({"command": {"type": "string"}, "params": {"type": "object"}}, ["command"])),
            ("save", "Save the design: path?", obj({"path": {"type": "string"}})),
        ):
            self.tools.setdefault(extra, {"name": extra, "description": desc, "inputSchema": schema})

    def specs(self, names: set[str] | None) -> list[ToolSpec]:
        out = []
        for name, t in self.tools.items():
            if names is not None and name not in names:
                continue
            ro = name in CAD_READ
            out.append(ToolSpec(
                name=f"cad_{name}", description=clip(t.get("description", ""), 900),
                parameters=t.get("inputSchema") or obj({}),
                fn=(lambda _n=name, **kw: self.call(_n, kw)), group="cad",
                kind="read" if ro else ("other" if name == "export" else "edit")))
        return out

    def _in_project(self, path: str) -> str:
        """A relative path, or one made up for another system ("/tmp/plate.step"), goes into the project folder."""
        root = self.folder() if self.folder else None
        p = Path(path).expanduser()
        if root is None or (p.is_absolute() and p.drive) or (os.name != "nt" and p.is_absolute()):
            return path
        if p.root or ".." in p.parts:
            p = Path("exports") / p.name
        return str((root / p).resolve())

    def call(self, name: str, args: dict) -> Any:
        # Local models at times quote a word twice: '"names"' instead of 'names'.
        args = {k: v[1:-1] if isinstance(v, str) and len(v) > 2 and v[0] == v[-1] == '"' and '"' not in v[1:-1] else v
                for k, v in args.items()}
        if name in ("export", "save") and isinstance(args.get("path"), str) and args["path"]:
            args["path"] = self._in_project(args["path"])
            try:  # Mechatronics Studio refuses to write into a folder that does not exist yet
                Path(args["path"]).expanduser().parent.mkdir(parents=True, exist_ok=True)
            except OSError:
                pass
        text, is_error, images = self.client.call_tool(name, args)
        return {"ok": not is_error, "result": text, "_images": images}


class TeamRuntime:
    def __init__(self, roster: Roster, board: Blackboard, config: dict, events: Events,
                 cad: CadBridge | None, shared_rules: str = "", llm: Any = None, consult_mode: bool = False):
        self.roster = roster
        self.board = board
        self.cfg = config
        self.ev = events
        self.cad = cad
        if cad:
            cad.folder = lambda: board.root if board.name else None
        self.shared_rules = shared_rules
        self.history: list[dict] = []          # the Chief's conversation with the user
        self.last_user_text = ""
        self.always_allowed: set[str] = set()
        self.plan: list[dict] = []
        self._llms: dict[str, LLM] = {}
        self._window: int | None = None        # the model's loaded context, once known
        self._llm_override = llm               # tests: a fake with .chat(messages, tools)
        self.consult_mode = consult_mode       # advice only: no blackboard, no project files, no lock gate
        self.max_depth = int(config.get("team", {}).get("max_depth", 2))
        self.consult_fn: Callable[..., dict] | None = None   # the chief's consult_team tool
        self._wb = {t.name: t for t in build_workbench_tools(lambda: self.board.root)}
        self._lock = threading.Lock()
        self.cad_changes = 0                   # successful CAD calls that can change the design
        self.tool_results = 0                  # successful calculation, library, material and CAD calls

    # ================================================================ public
    def user_turn(self, text: str, images: list[dict] | None = None) -> str:
        self.last_user_text = text
        content: Any = text
        if images and self.cfg.get("vision"):
            content = [{"type": "text", "text": text}] + [
                {"type": "image_url", "image_url": {"url": f"data:{i['mimeType']};base64,{i['data']}"}}
                for i in images]
        self.history.append({"role": "user", "content": content})
        note = self._lock_note(text)
        if note:
            self.history.append({"role": "user", "content": note, "_nudge": True})
        chief = self.roster.chief
        try:
            reply = self._loop(chief, self.history, depth=0, persistent=True)
        except Exception:
            _answer_open_calls(self.history)      # stopped or failed half-way: the next turn still works
            raise
        self._compact_history()
        return reply

    def _lock_note(self, text: str) -> str:
        """What LOCK asks of the chief now. Local models show a spec as chat text without saving it."""
        if self.board.locked or not confirms(text):
            return ""
        saved = self.board.name and (self.board.root / "DESIGN_SPEC.md").exists()
        if saved and re.search(r"\block(?:ed)?\b", text, re.I) and self.board.lock_spec(text).get("ok"):
            return "(System: the spec is now locked. Do what else the message asks, if anything; modelling goes through delegate_to_lead.)"
        return ("(System: the user has confirmed the spec. " + ("" if saved else "It is not saved yet: call open_project, then "
                "write_spec with exactly the spec you showed above. ") + "Call lock_spec first. If this chat holds no spec, say so.)")

    def _doubt(self, a: AgentDef, text: str, changes: int) -> str:
        """What to say to an agent whose answer does not fit what the tools did, or ""."""
        if self.consult_mode:
            return ""
        if (a.role == "chief" and re.search(r"\bLOCK\b", text) and not self.last_user_text.rstrip().endswith("?")
                and not (self.board.name and (self.board.root / "DESIGN_SPEC.md").exists())):
            return NOT_SAVED
        if a.role == "chief" and not self.board.locked and re.search(r"\bspec\w*\b[^.\n]{0,30}\b(?:is|has been) (?:now |successfully )*locked\b", text, re.I):
            return NOT_LOCKED
        if self.cad and changes == self.cad_changes and _MODELLED.search(text):
            return NOT_MODELLED
        return ""

    # ================================================================ agent loop
    def _llm(self, a: AgentDef) -> LLM:
        if self._llm_override is not None:
            return self._llm_override
        model = a.model or self.cfg["llm"].get("model", "")
        if model not in self._llms:
            self._llms[model] = from_config(self.cfg, model)
        return self._llms[model]

    def _system(self, a: AgentDef) -> str:
        r = self.roster
        parts = [a.prompt, "\n## Who you are in the team",
                 f"You are **{a.name}** ({r.label(a)})."]
        if a.role in ("chief", "lead"):
            parts.append("Organisation:\n" + r.org_chart())
        else:
            boss = r.agents.get(a.reports_to)
            parts.append(f"You report to {boss.name if boss else a.reports_to}. Your final message is your report to them.")
        if not self.consult_mode:
            parts += ["\n## Project blackboard", self.board.summary()]
        if a.role != "chief" and self.board.name and not self.consult_mode:
            parts += ["\n## DESIGN_SPEC", self.board.spec_text()]
        if self.shared_rules:
            parts += ["\n## Shared engineering rules", self.shared_rules]
        if self.cad and "cad_full" not in a.tools and "cad_read" in a.tools:
            parts.append("\n## The open design\nYour cad_ tools look at the design in Mechatronics Studio; they cannot change it. "
                         + ("" if self.consult_mode else "Modelling is done by the design_engineer: the chief hands it to "
                            "mechanical_lead (delegate_to_lead), the mechanical lead to design_engineer (delegate_to_member)."))
        elif self.cad and any(g.startswith("cad") for g in a.tools) and self.cad.client.instructions:
            parts += ["\n## Mechatronics Studio (from its MCP server)", clip(self.cad.client.instructions, 3500)]
        if a.role == "chief" and self.consult_fn is not None:
            parts.append("\n## Questions and design guidance\nAnswer a question yourself (yes or no, a value, a check, "
                         "an explanation), with your own tools. Call consult_team, once, only for design guidance "
                         "that needs a department's work (for example 'how would you design a 2-DOF servo arm'), then "
                         "offer to start a project. Start the project pipeline only when the user asks to build it.")
        if self.consult_mode:
            parts.append("\n## Consultation\nYou are advising, not building: answer the question directly with "
                         "the key choices, numbers with units, suggested parts and "
                         "risks. Get the numbers first: when eng_calc or another tool covers one, run it before you answer, "
                         "and use its result, not your memory. Plain words, under 250 words. Do not start project work.")
        elif a.role != "chief":
            parts.append("\n## Report format\nEnd with a concise report: what you did, key numbers (with the "
                         "tool that produced each), files written (project-relative), decisions logged, "
                         "open risks/questions. No invented numbers.")
        return "\n".join(parts)

    def _tools_for(self, a: AgentDef, depth: int = 0) -> dict[str, ToolSpec]:
        groups = set(a.tools) | (set() if self.consult_mode else {"blackboard"})
        tools: dict[str, ToolSpec] = {}
        if self.cad:
            if "cad_full" in groups:
                for t in self.cad.specs(None):
                    tools[t.name] = t
            else:
                names = set()
                if "cad_read" in groups:
                    names |= CAD_LOOK
                if "cad_export" in groups:
                    names |= CAD_EXPORT
                for t in self.cad.specs(names):
                    tools[t.name] = t
        for t in self._wb.values():
            if t.group in groups:
                tools[t.name] = t
        for t in self._team_tools(a, groups, depth):
            tools[t.name] = t
        return tools

    def _loop(self, a: AgentDef, messages: list[dict], depth: int, persistent: bool = False) -> str:
        tools = self._tools_for(a, depth)
        schemas = [t.schema() for t in tools.values()]
        system = {"role": "system", "content": self._system(a)}
        llm = self._llm(a)
        label = self.roster.label(a)
        max_steps = a.max_steps if a.role != "chief" else self.cfg.get("chief_max_steps", 40)
        fixed = len(system["content"]) + len(json.dumps(schemas))
        nudges, partial, seen = 0, "", {}
        again, stuck, doubted, changes = False, 0, False, self.cad_changes
        for step in range(max_steps + 1):
            if self.ev.cancelled():
                raise Cancelled()
            # out of steps or going in circles: no more tools, report what there is
            last = step == max_steps or stuck > 2
            if last:
                messages.append({"role": "user", "content": OUT_OF_STEPS + (
                    NO_CHANGE if self.cad and changes == self.cad_changes else ""), "_nudge": True})
            _fit(messages, self._room(llm) - fixed)
            try:
                resp = self._chat(llm, system, messages, None if last else schemas or None, again=again)
            except LLMError as e:
                if _too_long(str(e)):
                    _fit(messages, (fixed + _size(messages)) // 2 - fixed)
                elif _images_refused(str(e)):
                    # a text-only model (gpt-oss, most small local models): pictures go as notes from now on
                    self.cfg["vision"] = False
                    for ms in (messages, self.history):
                        _strip_images(ms)
                else:
                    raise
                resp = self._chat(llm, system, messages, None if last else schemas or None)
            again = False
            if a.role == "chief" and hasattr(self.ev, "usage"):
                self.ev.usage(resp.get("usage") or {})
            if resp["reasoning"] and self.cfg.get("show_thoughts", True):
                self.ev.thought(f"[{label}] {clip(resp['reasoning'], 1200)}\n")
            if last:
                resp["tool_calls"] = []
            if not resp["tool_calls"]:
                # Local models at times think until the length limit, or stop without a word.
                cut = resp.get("finish_reason") == "length"
                if (cut or not resp["content"].strip()) and nudges < 2 and not last:
                    nudges += 1
                    again = True
                    if resp["content"].strip():
                        partial += resp["content"]
                        messages.append({"role": "assistant", "content": resp["content"], "_nudge": True})
                    messages.append({"role": "user", "content": GO_ON if resp["content"].strip() else NO_ANSWER,
                                     "_nudge": True})
                    continue
                text = (partial + resp["content"]).strip()
                if not text:
                    text = NOTHING
                elif cut:
                    text += CUT
                text = plain_math(text)
                doubt = self._doubt(a, text, changes)
                if doubt and not doubted and not last:
                    doubted, partial = True, ""
                    messages += [{"role": "assistant", "content": text, "_nudge": True},
                                 {"role": "user", "content": doubt, "_nudge": True}]
                    continue
                if doubt == NOT_MODELLED and not self.cad_changes:
                    text += UNCHANGED
                messages[:] = [m for m in messages if not m.get("_nudge")]
                messages.append({"role": "assistant", "content": text})
                if a.role == "chief":
                    self.ev.message(text)
                return text
            messages.append(assistant_message(resp))
            for call in resp["tool_calls"]:
                if self.ev.cancelled():
                    raise Cancelled()
                key = call["name"] + json.dumps(call["arguments"], sort_keys=True, default=str)
                if seen.get("last") == key:
                    seen["times"] += 1
                else:
                    seen = {"last": key, "times": 1}
                if seen["times"] > 3:
                    stuck += 1
                    result = {"text": json.dumps({"ok": False, "error": "you made this same call three times already and "
                                                  "its result does not change; use that result or do something else"})}
                else:
                    result = self._execute(a, tools, call, depth)
                messages.append({"role": "tool", "tool_call_id": call["id"], "content": result["text"]})
                for img in result.get("images", [])[:1]:
                    if self.cfg.get("vision"):
                        messages.append({"role": "user", "content": [
                            {"type": "text", "text": f"(image returned by {call['name']})"},
                            {"type": "image_url", "image_url": {"url": f"data:{img['mimeType']};base64,{img['data']}"}}]})
        return NOTHING

    def _chat(self, llm, system: dict, messages: list[dict], schemas, again: bool = False) -> dict:
        clean = []
        for m in messages:
            m = {k: v for k, v in m.items() if k != "_nudge"}
            before = clean[-1] if clean else {}
            if m["role"] == before.get("role") == "user" and isinstance(m["content"], str) and isinstance(before["content"], str):
                before["content"] += "\n\n" + m["content"]      # some chat templates refuse two in a row
            else:
                clean.append(m)
        return llm.chat([system, *clean], schemas, **({"again": True} if again and isinstance(llm, LLM) else {}))

    def _room(self, llm) -> int:
        """Characters a request may hold: the model's loaded context less its answer, at about 3 a token."""
        if self._window is None:
            window = self.cfg["llm"].get("context_window")
            if not window and isinstance(llm, LLM):
                window = next((m.get("context") for m in list_models(llm.base_url, llm.api_key)
                               if m["id"] == llm.model and m.get("loaded")), None)
            self._window = int(window or 0)
        answer = int(self.cfg["llm"].get("max_tokens", 4096))
        return max(self._window - answer, self._window // 2) * 3 if self._window else 10 ** 9

    def _execute(self, a: AgentDef, tools: dict[str, ToolSpec], call: dict, depth: int) -> dict:
        name, args = call["name"], call["arguments"]
        cid = f"{a.id}-{uuid.uuid4().hex[:8]}"
        label = self.roster.label(a)
        spec = tools.get(name)
        if not spec:
            return {"text": json.dumps({"ok": False, "error": f"tool '{name}' is not available to {a.name}. "
                                        f"Available: {sorted(tools)}"})}
        if "_raw" in args:
            return {"text": json.dumps({"ok": False, "error": "arguments were not valid JSON; resend the call"})}
        is_team = spec.group == "team"
        title = args.get("_title") if is_team else None
        if not title:
            brief = ", ".join(f"{k}={str(v)[:40]}" for k, v in list(args.items())[:3])
            title = f"{label} · {name}" + (f" ({brief})" if brief else "")
        if not is_team:
            self.ev.tool_start(cid, title, spec.kind, args)
        if spec.needs_approval and self.cfg.get("approvals", "ask") == "ask" and name not in self.always_allowed:
            ans = self.ev.ask_permission(cid, f"{label} wants to run {name}: {json.dumps(args)[:300]}")
            if ans == "always":
                self.always_allowed.add(name)
            elif ans != "allow":
                self.ev.tool_end(cid, False, "Declined by user")
                return {"text": json.dumps({"ok": False, "error": "the user declined this action; choose another approach or report"})}
        try:
            args = {k: v for k, v in args.items() if k != "_title"}
            out = spec.fn(depth=depth, **args) if is_team else spec.fn(**args)
        except Cancelled:
            raise
        except TypeError as e:
            out = {"ok": False, "error": f"bad arguments for {name}: {e}"}
        except Exception as e:  # tool failures go back to the model, not the user
            out = {"ok": False, "error": f"{type(e).__name__}: {e}"}
        images = out.pop("_images", []) if isinstance(out, dict) else []
        text = out if isinstance(out, str) else json.dumps(out, default=str)
        text = clip(text, self.cfg.get("max_tool_chars", 6000))
        ok = not (isinstance(out, dict) and out.get("ok") is False)
        if not is_team:
            self.tool_results += ok
            self.cad_changes += ok and spec.group == "cad" and spec.kind == "edit"
            self.ev.tool_end(cid, ok, text)
        return {"text": text, "images": images}

    # ================================================================ team tools
    def _team_tools(self, a: AgentDef, groups: set[str], depth: int) -> list[ToolSpec]:
        S = {"type": "string"}
        r, bb = self.roster, self.board
        T: list[ToolSpec] = []

        def team(name, desc, params, fn, kind="think"):
            T.append(ToolSpec(name, desc, params, fn, "team", kind=kind))

        # --- advice only: a lead may ask one specialist one question (more took a local model many minutes)
        if self.consult_mode:
            if a.role == "lead":
                members = {m.id: m for m in r.members_of(a.id)}
                asked: list[str] = []

                def ask_member(depth, member, task, deliverables=""):
                    if asked:
                        return {"ok": False, "error": "one specialist question per answer: answer now with what you have"}
                    asked.append(member)
                    return self._delegate(a, member, task, "", depth, kind="member")
                if members and depth + 1 <= self.max_depth:
                    team("delegate_to_member", "Ask one of your specialists one focused question, only when you and your tools "
                         "cannot answer it: " + "; ".join(f"{m.id} ({m.summary})" for m in members.values()),
                         obj({"member": {"type": "string", "enum": list(members)}, "task": S}, ["member", "task"]), ask_member)
            return T

        # --- blackboard (everyone)
        team("read_spec", "Read the current DESIGN_SPEC.md and project status.", obj({}),
             lambda depth: {"status": bb.summary(), "spec": bb.spec_text(20000)}, "read")
        team("log_decision", "Record an engineering decision on the shared blackboard (DECISIONS.md).",
             obj({"decision": S, "rationale": S, "affects": S}, ["decision"]),
             lambda depth, decision, rationale="", affects="": bb.log_decision(a.name, decision, rationale, affects), "edit")
        team("raise_issue", "Flag a problem for another person/department (owner = agent id).",
             obj({"issue": S, "owner": S}, ["issue"]),
             lambda depth, issue, owner="": bb.raise_issue(a.name, issue, owner), "edit")

        # --- project files (agents with 'project')
        if "project" in groups:
            team("project_files", "List files in the project folder.", obj({}), lambda depth: {"files": bb.files()}, "read")
            team("project_read", "Read a project file (relative path).", obj({"path": S}, ["path"]),
                 lambda depth, path: {"text": clip(resolve_in(bb.root, path).read_text(encoding="utf-8", errors="replace"), 20000)}, "read")
            team("project_write", "Write/overwrite a project file (relative path), e.g. 01_calculations.md, "
                 "firmware/src/main.cpp, pcb/netlist.csv.", obj({"path": S, "content": S}, ["path", "content"]),
                 self._write_file(a), "edit")

        # --- chief
        if a.role == "chief":
            team("open_project", "Open or create the project folder (do this first for any new system).",
                 obj({"name": S}, ["name"]), lambda depth, name: bb.open(name), "edit")
            team("write_spec", "Write the DESIGN_SPEC.md draft (markdown, from templates/DESIGN_SPEC). "
                 "Writing after a lock re-opens it as a new version.", obj({"markdown": S}, ["markdown"]),
                 lambda depth, markdown: bb.write_spec(markdown), "edit")
            team("lock_spec", "Lock the spec. Only works when the user's latest message confirms it (LOCK).",
                 obj({}), lambda depth: bb.lock_spec(self.last_user_text), "edit")
            team("set_stage", "Record the current pipeline stage, e.g. 'STAGE_2_CAD'.", obj({"stage": S}, ["stage"]),
                 lambda depth, stage: bb.set_stage(stage), "edit")
            leads = {l.id: l for l in r.leads()}
            if self.consult_fn is not None:
                team("consult_team", "Ask the department leads for advice (no project needed): they pick who "
                     "answers and you get one combined answer. Use it for questions and "
                     "design guidance before a project exists.", obj({"question": S, "context": S}, ["question"]),
                     lambda depth, question, context="": self.consult_fn(question, context))
            if r.reviewers():
                team("design_review", "Convene the independent Design Review Board for a gate: PDR (after stages 1 and 3: "
                     "concept, calculations, architecture), CDR (after stages 2, 4, 5, 6: detailed design), PRR (after "
                     "stage 7: production/bring-up readiness). Returns verdict and findings; route criticals to leads, "
                     "then review again.", obj({"gate": {"type": "string", "enum": ["PDR", "CDR", "PRR"]}, "focus": S}, ["gate"]),
                     lambda depth, gate, focus="": self._review(a, gate, focus, depth))
            team("delegate_to_lead", "Assign work to a department lead. They plan, delegate to specialists and "
                 f"report back. leads: {', '.join(leads)}. Requires a LOCKED spec.",
                 obj({"lead": {"type": "string", "enum": list(leads)}, "task": S,
                      "deliverables": S}, ["lead", "task"]),
                 lambda depth, lead, task, deliverables="": self._delegate(a, lead, task, deliverables, depth, kind="lead"))

        # --- reviewer
        if a.role == "reviewer":
            team("record_review", "Record your gate verdict. findings: [{severity: critical|major|minor, finding, owner "
                 "(lead id), action}]. Any critical finding means fail.",
                 obj({"gate": S, "verdict": {"type": "string", "enum": ["pass", "pass_with_actions", "fail"]},
                      "findings": {"type": "array", "items": {"type": "object"}}, "summary": S}, ["gate", "verdict", "findings"]),
                 lambda depth, gate, verdict, findings, summary="": bb.record_review(gate, verdict, findings, a.name, summary), "edit")

        # --- leads
        if a.role == "lead":
            members = {m.id: m for m in r.members_of(a.id)}
            if members:
                team("delegate_to_member", "Assign a focused task to one of your specialists: "
                     + "; ".join(f"{m.id} ({m.summary})" for m in members.values()),
                     obj({"member": {"type": "string", "enum": list(members)}, "task": S, "deliverables": S},
                         ["member", "task"]),
                     lambda depth, member, task, deliverables="": self._delegate(a, member, task, deliverables, depth, kind="member"))
            others = [l.id for l in r.leads() if l.id != a.id]
            if others and depth < 2:
                team("consult_lead", "Ask another department lead a question (interfaces: mounting, connectors, "
                     "pinouts, power, protocols). They answer from the spec and their knowledge.",
                     obj({"lead": {"type": "string", "enum": others}, "question": S}, ["lead", "question"]),
                     lambda depth, lead, question: self._delegate(a, lead, question, "", depth, kind="consult"))
        return T

    def _review(self, chief: AgentDef, gate: str, focus: str, depth: int) -> dict:
        if not self.board.locked:
            return {"ok": False, "error": "spec not locked (SRR not passed)"}
        rv = self.roster.reviewers()[0]
        cid = f"review-{uuid.uuid4().hex[:8]}"
        self.plan.append({"content": f"{gate} design review", "priority": "high", "status": "in_progress"})
        entry = self.plan[-1]
        self.ev.plan(self.plan)
        self.ev.tool_start(cid, f"{rv.name}: {gate} review" + (f" — {focus[:80]}" if focus else ""), "think", {"gate": gate})
        before = json.dumps(self.board.state["gates"].get(gate))
        task = (f"Hold the {gate} design review of project '{self.board.name}'. "
                + (f"Focus: {focus}. " if focus else "")
                + "Read the spec, REQUIREMENTS/TRACEABILITY, stage files, DECISIONS, FMEA and RISKS; spot-check the key "
                  "numbers yourself with the calculation tools; then call record_review exactly once.")
        try:
            report = self._loop(rv, [{"role": "user", "content": task}], depth + 1)
        finally:
            entry["status"] = "completed"
            self.ev.plan(self.plan)
        g = self.board.state["gates"].get(gate)
        if json.dumps(g) == before:  # reviewer never recorded a verdict
            self.board.record_review(gate, "fail", [{"severity": "major", "finding": "review incomplete: no verdict recorded",
                                                     "owner": "chief_engineer", "action": "re-run the review"}], rv.name, report[:500])
            g = self.board.state["gates"][gate]
        self.ev.tool_end(cid, g["verdict"] != "fail", f"{gate}: {g['verdict'].upper()}\n" + clip(report, 3000))
        return {"ok": True, "gate": gate, "verdict": g["verdict"], "findings": g["findings"], "report": clip(report, 3000)}

    def _write_file(self, a: AgentDef) -> Callable:
        def w(depth, path, content):
            p = resolve_in(self.board.root, path)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8")
            return {"ok": True, "path": str(p.relative_to(self.board.root)), "bytes": len(content.encode())}
        return w

    def _delegate(self, boss: AgentDef, target_id: str, task: str, deliverables: str, depth: int, kind: str) -> dict:
        r = self.roster
        target = r.agents.get(target_id)
        if not target:
            return {"ok": False, "error": f"unknown agent '{target_id}'"}
        if depth + 1 > self.max_depth:
            return {"ok": False, "error": f"too deep: work is handed down at most {self.max_depth} levels; answer yourself"}
        if kind in ("lead", "member") and not self.board.locked and not self.consult_mode:
            return {"ok": False, "error": "Phase 0 gate: the DESIGN_SPEC is not LOCKED. Finish discovery, "
                                          "write_spec, and get the user's LOCK first."}
        if kind == "member" and target.reports_to != boss.id:
            return {"ok": False, "error": f"{target.name} does not report to {boss.name}"}
        cid = f"deleg-{uuid.uuid4().hex[:8]}"
        verb = {"lead": "→", "member": "→", "consult": "asks"}[kind]
        title = f"{r.label(boss)} {verb} {r.label(target)}: {task[:90]}"
        entry = None
        if boss.role == "chief":
            entry = {"content": f"{target.name}: {task[:120]}", "priority": "high", "status": "in_progress"}
            self.plan.append(entry)
            self.ev.plan(self.plan)
        self.ev.tool_start(cid, title, "think", {"task": task, "deliverables": deliverables})
        brief = (f"Task from {boss.name}:\n{task}\n\n"
                 + (f"Deliverables:\n{deliverables}\n\n" if deliverables else "")
                 + ("This is a consultation: answer the question concisely; do not start new work."
                    if kind == "consult" or self.consult_mode else
                    "Work in your area only. Use your tools; write deliverables into the project folder."))
        try:
            if self.consult_mode:
                report = self._loop(consult_def(target), [{"role": "user", "content": brief}], depth + 1)
            elif kind == "consult":
                as_consult = AgentDef(**{**target.__dict__, "tools": [t for t in target.tools
                                                                       if t in ("cad_read", "library", "materials", "calc", "project")]})
                as_consult.role = "member"
                as_consult.reports_to = boss.id
                report = self._loop(as_consult, [{"role": "user", "content": brief}], depth + 1)
            else:
                report = self._loop(target, [{"role": "user", "content": brief}], depth + 1)
        except Cancelled:
            self.ev.tool_end(cid, False, "Stopped")
            if entry:
                entry["status"] = "completed"
                self.ev.plan(self.plan)
            raise
        except LLMError as e:
            report = f"LLM error while {target.name} worked: {e}"
        report = clip(report, self.cfg.get("max_report_chars", 5000))
        self.ev.tool_end(cid, True, report)
        if entry:
            entry["status"] = "completed"
            self.ev.plan(self.plan)
        return {"ok": True, "from": target.name, "report": report}

    # ================================================================ housekeeping
    def _compact_history(self):
        keep = self.cfg.get("chief_history_messages", 60)
        for m in self.history[:-12]:
            if m.get("role") == "tool" and isinstance(m.get("content"), str) and len(m["content"]) > 1500:
                m["content"] = m["content"][:1500] + "…(trimmed)"
        if len(self.history) > keep:
            cut = len(self.history) - keep
            while cut < len(self.history) and self.history[cut].get("role") != "user":
                cut += 1
            self.history[:] = self.history[cut:]


NO_ANSWER = ("(System: your last reply was empty or used up its length while thinking. Answer now, in plain text and "
             "briefly, from what you already have; call a tool only if you really need it.)")
GO_ON = "(System: your reply was cut off at the length limit. Continue exactly where it stopped, without repeating anything.)"
OUT_OF_STEPS = ("(System: no more tool calls are possible. Report now, in plain text: what is done, with the results you "
                "have, and what is not done.)")
NO_CHANGE = " No tool has changed the design in this task: do not say that anything was modelled."
NOT_SAVED = ("(System: you ask for LOCK, but no spec is saved, so there is nothing to lock. Call open_project and write_spec "
             "with this spec now, then show the short summary and ask for LOCK again.)")
NOT_LOCKED = ("(System: the spec is not locked. Call lock_spec if the user has confirmed it, or answer again and say that it is "
              "not locked.)")
NOT_MODELLED = ("(System: you say something was modelled, but no tool changed the design in this task. Have it done now with "
                "the tools you have, or by handing it on. If that is not possible or not wanted, answer again and say plainly "
                "what is not done. If you only described earlier work, repeat your answer.)")
UNCHANGED = "\n\n(Note: no tool has changed the open design in this chat, so nothing has been modelled yet.)"
_MODELLED = re.compile(r"\b(?:(?:has|have) been|is now|are now|was|were|I(?:'ve| have)?|we(?:'ve| have)?|successfully) (?:now |successfully |just )*"
                       r"(?:modell?ed|built|created|drawn|extruded|added)\b[^.\n]{0,80}\b(?:design|model|CAD|Mechatronics Studio|plate|part|body|bodies|"
                       r"bracket|window)\b|\b(?:design|model|CAD|plate|part|body|bodies|bracket|enclosure)\b[^.\n]{0,40}\b(?:(?:has|have) been|is now|are "
                       r"now|was|were) (?:now |successfully )*(?:modell?ed|built|created|drawn)\b", re.I)
NOTHING = ("The model gave no answer. Ask again, or ask for less at once. If it keeps happening, load the model again in "
           "LM Studio with a larger context length, or use another model.")
CUT = "\n\n(This answer was cut off at the model's length limit. Ask me to continue.)"
_TRIMMED = "\u2026(shortened to fit the model's context; call the tool again if you need all of it)"


def _size(messages: list[dict]) -> int:
    return sum(len(m["content"]) if isinstance(m.get("content"), str) else 0 for m in messages) + \
        sum(len(json.dumps(m["tool_calls"])) for m in messages if m.get("tool_calls"))


def _fit(messages: list[dict], room: int) -> None:
    """Shorten the oldest tool results until the conversation fits; the newest ones and all that people
    and agents wrote stay whole."""
    over = _size(messages) - room
    for m in messages[:-3]:
        if over <= 0:
            return
        c = m.get("content")
        if m.get("role") == "tool" and isinstance(c, str) and len(c) > 400:
            m["content"] = c[:300] + _TRIMMED
            over -= len(c) - len(m["content"])


def _too_long(err: str) -> bool:
    e = err.lower()
    return "context" in e and any(k in e for k in ("length", "size", "window", "exceed", "overflow", "too long", "too many"))


def _answer_open_calls(messages: list[dict]) -> None:
    """Give every tool call without a result one: model servers refuse a conversation with open calls."""
    messages[:] = [m for m in messages if not m.get("_nudge")]
    done = {m.get("tool_call_id") for m in messages if m.get("role") == "tool"}
    for i in range(len(messages) - 1, -1, -1):
        for c in messages[i].get("tool_calls") or []:
            if c["id"] not in done:
                messages.append({"role": "tool", "tool_call_id": c["id"], "content": '{"ok": false, "error": "stopped"}'})


def _images_refused(err: str) -> bool:
    e = err.lower()
    return ("image" in e or "vision" in e) and any(k in e for k in ("not support", "unsupported", "text-only", "text only", "image input"))


def _strip_images(messages: list) -> None:
    for m in messages:
        c = m.get("content")
        if isinstance(c, list):
            m["content"] = [p if p.get("type") != "image_url" else
                            {"type": "text", "text": "[a picture of the view; this model takes text only]"} for p in c]
