"""Team runtime: the Chief Engineer, department leads and specialists, each a tool-using LLM loop.

A request gets a level first (router.py: fast, normal, deep). Above fast the chief makes a short plan, then works
with tools; the answer and every CAD edit are checked in code (verify.py), and what fails goes back with only that
error, twice at most. Then the answer says plainly what is still wrong.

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
from workbench import calcs
from workbench.registry import build_workbench_tools, ratings

from .plain_math import plain_math
from .blackboard import Blackboard, confirms
from ..llm import LLM, LLMError, assistant_message, from_config, list_models
from . import router, verify
from .roster import AgentDef, Roster

CAD_READ = {"inspect_design", "measure", "screenshot", "body_topology", "find_commands",
            "skill_reference", "pending", "list_commands", "describe_command", "check_parameters"}
CAD_LOOK = {"inspect_design", "measure", "screenshot", "body_topology", "pending"}   # for those who do not model
CAD_EXPORT = {"export"}
# What an agent may use when it only advises (ask_team, ask_department, design_review): reading
# the design, the parts library, materials and calculations; nothing that writes.
CONSULT_GROUPS = ("cad_read", "library", "materials", "calc")
# The order of the tools in a request: those most agents have come first, so that the model server can reuse more of
# what it has already read when another agent takes over.
_GROUP_ORDER = ("calc", "materials", "library", "cad")
ANSWER_TOKENS = {"fast": 900, "normal": 1500, "deep": 2500}      # the longest answer outside a project
FIX_ROUNDS = 2
TOOL_ROUNDS = {"fast": 5, "normal": 10, "deep": 14}      # outside a project
FAILS = 3                                               # a tool that failed this often in a row is not tried again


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
        steps = args.get("commands") if name == "batch" and isinstance(args.get("commands"), list) else [args]
        for s in steps:
            p = s.get("params") if isinstance(s, dict) and (s.get("command") or s.get("id")) == "material.assign" else None
            if isinstance(p, dict) and isinstance(p.get("material"), str):
                p["material"] = verify.cad_material(p["material"])
        if name in ("export", "save") and isinstance(args.get("path"), str) and args["path"]:
            args["path"] = self._in_project(args["path"])
            try:  # Mechatronics Studio refuses to write into a folder that does not exist yet
                Path(args["path"]).expanduser().parent.mkdir(parents=True, exist_ok=True)
            except OSError:
                pass
        text, is_error, images = self.client.call_tool(name, args)
        if not is_error and name == "export" and args.get("path"):
            f = Path(args["path"]).expanduser()
            if f.is_absolute() and not (f.exists() and (f.is_dir() or f.stat().st_size)):
                return {"ok": False, "error": f"the export reported success, but {f} is not there or is empty"}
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
        self.facts: list[dict] = []            # this turn's tool calls: {tool, args, ok, out}
        self.check_answers = True              # off where the answer is a list of findings, not a design
        self.level = "normal"                  # how much work this request gets (router.py)
        self.level_set = ""                    # the level the user set for the whole chat
        self._told = board.summary()           # the project state the chief was last given

    def use_team(self, team) -> None:
        """Let the chief ask the departments (consult_team). It writes the answer itself from their reports."""
        self.consult_fn = lambda question, context="": team.ask_team(question, context, level=self.level, combine=False)

    # ================================================================ public
    def user_turn(self, text: str, images: list[dict] | None = None) -> str:
        only, rest = router.chosen_level(text)
        if only and not rest:                  # "/deep" alone: for the whole chat
            self.level_set = "" if only == "auto" else only
            reply = "I choose the level for each message again." if only == "auto" else f"Level for this chat: {only}. Send /auto to let me choose."
            self.ev.message(reply)
            return reply
        self.last_user_text = text = rest or text
        self.facts = []
        if self._small() and router.needs_process(text):
            self.board.state["small"] = False
        self.route = self._route(text, "" if only == "auto" else only)
        content: Any = text
        if images and self.cfg.get("vision"):
            content = [{"type": "text", "text": text}] + [
                {"type": "image_url", "image_url": {"url": f"data:{i['mimeType']};base64,{i['data']}"}}
                for i in images]
        self.history.append({"role": "user", "content": content})
        state = self.board.summary()
        if state != self._told:                # after the fixed prompt, so that this stays the same and is read once
            self._told = state
            self.history.append({"role": "user", "content": f"(System: project blackboard)\n{state}"})
        note = self._lock_note(text)
        if note:
            self.history.append({"role": "user", "content": note, "_nudge": True})
        elif self.route.build:                 # the spec is the plan; without a project nothing is checked or kept
            self.history.append({"role": "user", "content": BUILD, "_nudge": True})
        elif self.level != "fast":
            self._make_plan(self.roster.chief)
        elif self._real(self._llm(self.roster.chief)):
            self.history.append({"role": "user", "content": QUICK, "_nudge": True})
        chief = self.roster.chief
        try:
            reply = self._loop(chief, self.history, depth=0, persistent=True)
        except Exception:
            _answer_open_calls(self.history)      # stopped or failed half-way: the next turn still works
            raise
        self._compact_history()
        return reply

    # ---------------------------------------------------------------- level and plan
    def _route(self, text: str, said: str = "", quiet: bool = False) -> router.Route:
        """The level and departments of a request: the user's word, then rules, then one short call to the model."""
        route = router.by_rules(text, project=bool(self.board.name) and not self.consult_mode)
        said = said or self.level_set
        if said:
            route = router.Route(said, route.departments[:router.MAX_DEPARTMENTS[said]], "you chose it", build=route.build)
        elif not route.sure and self._real(self._llm(self.roster.chief)):
            leads = "\n".join(f"- {d}: {l.summary}" for d in router.DEPARTMENTS for l in self.roster.leads() if l.department == d)
            try:
                reply = self._llm(self.roster.chief).chat([{"role": "system", "content": router.ask_model(leads)},
                                                           {"role": "user", "content": clip(text, 1500)}], None, think=0, max_tokens=80)
                route = router.read_reply(reply["content"], route)
            except LLMError:
                pass
        self.level = route.level
        if not quiet:
            self.ev.thought(f"Level: {route.level}" + (f" ({route.why})" if route.why else "")
                            + (f", {' and '.join(route.departments)}" if route.departments and route.level != "fast" else "") + "\n")
        return route

    def _real(self, llm) -> bool:
        return isinstance(llm, LLM)            # the tests' stand-ins know neither levels nor plans

    def _plan_and_calculate(self, a: AgentDef) -> bool:
        """The plan together with the calculations it needs, in a fixed form; they are run here, before the answer is
        written. (A model asked to call tools often writes the numbers itself, and LM Studio takes tool_choice
        "required" without following it.) False: this server or model gave no such plan."""
        said = [str(m["content"]) for m in self.history if m["role"] in ("user", "assistant") and not m.get("_nudge")
                and isinstance(m.get("content"), str) and m["content"] and not m["content"].startswith("(System")]
        before = f"Earlier in this chat:\n{clip(said[-3], 600)}\n{clip(said[-2], 1200)}\n\n" if len(said) > 2 else ""
        try:
            r = self._chat(self._llm(a), {"role": "system", "content": CALCULATE + calcs.guide()},
                           [{"role": "user", "content": f"{before}The request:\n{self.last_user_text}"}], None, think=0, max_tokens=900,
                           label=self.roster.label(a), form=PLAN_FORM)
        except LLMError:
            return False
        plan = read_plan(r["content"])
        if not plan:
            return False
        self._show_plan(plan)
        tools, done = {"eng_calc": self._wb["eng_calc"]}, []
        for c in json.loads(r["content"][r["content"].index("{"):r["content"].rindex("}") + 1], strict=False).get("calls") or []:
            inputs = c.get("inputs") if isinstance(c.get("inputs"), dict) else {}
            if c.get("name") == "convert_units" and str(inputs.get("value")) not in self.last_user_text:
                continue                       # a value from memory
            out = self._execute(a, tools, {"name": "eng_calc", "arguments": {"name": c.get("name", ""), "inputs": inputs}}, 0)["text"]
            done.append(f"{clip(str(c.get('finds', '')), 100)}: {c.get('name')}({json.dumps(inputs)}) = {out}")
        known = ratings(self.last_user_text)
        if known:
            done.append("From the hardware sheets: " + json.dumps(known, ensure_ascii=False))
            self.facts.append({"tool": "parts_search", "args": {}, "ok": True, "out": {"ratings": known}})
        if done:
            self.history.append({"role": "user", "content": DONE.format("\n".join(done)), "_nudge": True})
        return True

    def _make_plan(self, a: AgentDef) -> None:
        """A short plan before the work, from the same fixed prompt and tools as the work itself."""
        llm = self._llm(a)
        if not self._real(llm):
            return
        if not self.board.name and self._plan_and_calculate(a):
            return
        tools = self._tools_for(a)
        think = min(self._thinking(a, 0), 800)
        ask = {"role": "user", "content": PLAN, "_nudge": True}
        r = self._chat(llm, {"role": "system", "content": self._system(a)}, [*self.history, ask],
                       [t.schema() for t in tools.values()] or None, think=think, max_tokens=500, label=self.roster.label(a))
        plan = read_plan(r["content"])
        if not plan:
            return                             # it called a tool or wrote something else: straight to work
        self._show_plan(plan)

    def _show_plan(self, plan: dict) -> None:
        steps = "\n".join(f"{i}. {s}" for i, s in enumerate(plan["steps"], 1))
        cid = f"plan-{uuid.uuid4().hex[:8]}"
        lines = [f"Goal: {plan['goal']}", *(f"{k.capitalize()}: {'; '.join(plan[k])}" for k in ("constraints", "unknowns", "assume") if plan[k]), steps]
        self.ev.tool_start(cid, f"Plan: {clip(plan['goal'], 90)}", "think", None)
        self.ev.tool_end(cid, True, "\n".join(lines))
        self.history.append({"role": "user", "content": "(System: your plan)\n" + "\n".join(lines) + "\n" + WORK, "_nudge": True})

    def _thinking(self, a: AgentDef, used: int) -> int | None:
        """Tokens this agent may think for in its next reply: only the chief, leads and reviewers, only for deep work."""
        team = self.cfg.get("team", {})
        if self.level != "deep" or a.role == "member":
            return 0
        left = int(team.get("think_total", 2000)) - used
        return min(int(team.get("think_tokens", 1000)), left) if left >= 200 else 0

    def _lock_note(self, text: str) -> str:
        """What LOCK asks of the chief now. Local models show a spec as chat text without saving it."""
        if self.board.locked or not confirms(text):
            return ""
        one = " This is one small job: hand it once, with every value, to the one lead it belongs to; then report." if self._small() else ""
        saved = self.board.name and (self.board.root / "DESIGN_SPEC.md").exists()
        if saved and re.search(r"\block(?:ed)?\b", text, re.I) and self.board.lock_spec(text).get("ok"):
            return "(System: the spec is now locked. Do what else the message asks, if anything; modelling goes through delegate_to_lead." + one + ")"
        return ("(System: the user has confirmed the spec. " + ("" if saved else "It is not saved yet: call open_project, then "
                "write_spec with exactly the spec you showed above. ") + "Call lock_spec first." + one + " If this chat holds no spec, say so.)")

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
        # Nothing here changes during a chat (the project's state goes into the messages): the model server then
        # reads it once and reuses it.
        project = not self.consult_mode and bool(self.board.name or a.role != "chief")
        prompt = a.prompt
        if a.role == "chief" and not project:    # the project process appears once a project is open
            prompt = prompt.split("\n## Phase 0")[0]
        parts = [self._rules(a, project), prompt, "\n## Who you are in the team",
                 f"You are **{a.name}** ({r.label(a)})."]
        if a.role in ("chief", "lead") and project:
            parts.append("Organisation:\n" + r.org_chart())
        elif a.role not in ("chief", "lead"):
            boss = r.agents.get(a.reports_to)
            parts.append(f"You report to {boss.name if boss else a.reports_to}. Your final message is your report to them.")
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
                         "offer to start a project. Only when the user asks to build, model or change something: open_project "
                         "(the process, the spec tools and the departments appear then).")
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

    def _rules(self, a: AgentDef, project: bool) -> str:
        """The shared rules, without the sections that are of no use to this agent."""
        keep = []
        for part in re.split(r"(?m)^(?=### )", self.shared_rules):
            head = part.split("\n", 1)[0]
            if ("Units and records" in head and not project or "Standards" in head and not project
                    or "modelling" in head and "cad_full" not in a.tools
                    or "DFM" in head and a.department in ("electronics", "communication")):
                continue
            keep.append(part)
        return "".join(keep).strip()

    def _small(self) -> bool:
        return bool(self.board.name and self.board.state.get("small"))

    def _open(self, name: str) -> dict:
        out = self.board.open(name)
        if not out["existing_files"] and self.last_user_text:
            self.board.state.setdefault("small", router.small_job(self.last_user_text))
            self.board._save()
        return out

    def _tools_for(self, a: AgentDef, depth: int = 0) -> dict[str, ToolSpec]:
        groups = set(a.tools) | (set() if self.consult_mode else {"blackboard"})
        if a.role == "chief" and not self.board.name:      # no project: what answers a question, and the way into one
            groups &= {"cad_read", "calc", "materials", "library"}
        if self._small():                      # one part: no requirements, risks, costs or document set
            groups -= {"quality", "cost", "docs"}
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
        if not self.cfg.get("vision"):
            tools.pop("cad_screenshot", None)  # a picture says nothing to a model that reads text only
        tools = dict(sorted(tools.items(), key=lambda x: _GROUP_ORDER.index(x[1].group) if x[1].group in _GROUP_ORDER else 9))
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
        if not self.board.name and self._real(llm):
            max_steps = min(max_steps, TOOL_ROUNDS[self.level])
        failed: dict[str, int] = {}
        fixed = len(system["content"]) + len(json.dumps(schemas))
        nudges, partial, seen = 0, "", {}
        again, stuck, fixes, changes = False, 0, 0, self.cad_changes
        thought, first_fact, had_project = 0, len(self.facts) if depth else 0, bool(self.board.name)
        room = 0 if self.board.name and not self.consult_mode else ANSWER_TOKENS[self.level]
        for step in range(max_steps + 1):
            if self.ev.cancelled():
                raise Cancelled()
            if a.role == "chief" and not had_project and self.board.name:      # a project was opened: all its tools
                had_project, room = True, 0
                max_steps = self.cfg.get("chief_max_steps", 40)
                tools = self._tools_for(a, depth)
                schemas = [t.schema() for t in tools.values()]
                system = {"role": "system", "content": self._system(a)}
                fixed = len(system["content"]) + len(json.dumps(schemas))
            # out of steps or going in circles: no more tools, report what there is
            last = step == max_steps or stuck > 2
            if last:
                messages.append({"role": "user", "content": OUT_OF_STEPS + (
                    NO_CHANGE if self.cad and changes == self.cad_changes else ""), "_nudge": True})
            _fit(messages, self._room(llm) - fixed)
            how = {"think": self._thinking(a, thought), "max_tokens": room, "label": label}
            try:
                resp = self._chat(llm, system, messages, None if last else schemas or None, again=again, **how)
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
                resp = self._chat(llm, system, messages, None if last else schemas or None, **how)
            again = False
            if resp.get("finish_reason") == "stopped":
                raise Cancelled()
            thought += ((resp.get("usage") or {}).get("completion_tokens_details") or {}).get("reasoning_tokens") or 0
            if a.role == "chief" and hasattr(self.ev, "usage"):
                self.ev.usage(resp.get("usage") or {})
            if resp["reasoning"] and self.cfg.get("show_thoughts", True) and not self._real(llm):     # else shown as it came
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
                wrong = "" if doubt else self._check(a, text, self.facts[first_fact:], changes)
                if not doubt and not wrong and not fixes and not last and not self.board.name and self.check_answers:
                    doubt = verify.first_number(text, self.facts[first_fact:], self.last_user_text)
                    doubt = doubt and FIX.format(doubt)
                # what the agent says it did is asked once; what a check finds wrong, twice
                if not last and (doubt and not fixes or wrong and fixes < FIX_ROUNDS):
                    fixes, partial = fixes + 1, ""
                    self.ev.thought(f"[{label}] Check: {wrong or doubt}\n")
                    messages += [{"role": "assistant", "content": text, "_nudge": True},
                                 {"role": "user", "content": doubt or FIX.format(wrong), "_nudge": True}]
                    continue
                if doubt == NOT_MODELLED and not self.cad_changes:
                    text += UNCHANGED
                elif wrong:
                    text += UNSOLVED.format(re.split(r": (?:call|use|pick) ", wrong)[0].replace("your answer", "the answer"))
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
                elif failed.get(call["name"], 0) >= FAILS:
                    stuck += 1
                    result = {"text": json.dumps({"ok": False, "error": f"{call['name']} failed {FAILS} times in a row and is closed for this "
                                                  "task. Work with what you have, or say what is missing."})}
                else:
                    result = self._execute(a, tools, call, depth)
                    failed[call["name"]] = failed.get(call["name"], 0) + 1 if result["text"].startswith('{"ok": false') and "cad_full" not in a.tools else 0
                messages.append({"role": "tool", "tool_call_id": call["id"], "content": result["text"]})
                for img in result.get("images", [])[:1]:
                    if self.cfg.get("vision"):
                        messages.append({"role": "user", "content": [
                            {"type": "text", "text": f"(image returned by {call['name']})"},
                            {"type": "image_url", "image_url": {"url": f"data:{img['mimeType']};base64,{img['data']}"}}]})
        return NOTHING

    def _check(self, a: AgentDef, text: str, facts: list[dict], changes: int) -> str:
        """What the code finds wrong with an agent's work: its CAD edits first, then its numbers."""
        if self.cad and self.cad_changes > changes and "cad_full" in a.tools:
            wrong = verify.check_design(*(self._cad(n, k) for n, k in (
                ("measure", {}), ("execute", {"command": "inspect.interference", "params": {}}))))
            if wrong:
                return wrong
        if a.role == "chief" and self.board.name and not self.consult_mode:
            return ""                          # a report on others' work, which was checked where it was done
        return "" if not self.check_answers else verify.check_answer(text, facts, self.last_user_text, self.level)

    def _cad(self, name: str, args: dict) -> str:
        try:
            r = self.cad.call(name, args)
            return r["result"] if r.get("ok") and isinstance(r.get("result"), str) else ""
        except Exception:                      # a check that cannot run finds nothing
            return ""

    def _chat(self, llm, system: dict, messages: list[dict], schemas, again: bool = False, think: int | None = None,
              max_tokens: int = 0, label: str = "", form: dict | None = None) -> dict:
        clean = []
        for m in messages:
            m = {k: v for k, v in m.items() if k != "_nudge"}
            before = clean[-1] if clean else {}
            if m["role"] == before.get("role") == "user" and isinstance(m["content"], str) and isinstance(before["content"], str):
                before["content"] += "\n\n" + m["content"]      # some chat templates refuse two in a row
            else:
                clean.append(m)
        if not self._real(llm):
            return llm.chat([system, *clean], schemas)
        started = []

        def show(piece: str):
            self.ev.thought(piece if started else f"[{label}] {piece}")
            started.append(1)
        r = llm.chat([system, *clean], schemas, again=again, think=think, max_tokens=max_tokens, form=form, stop=self.ev.cancelled,
                     on_thought=show if self.cfg.get("show_thoughts", True) else None)
        if started:
            self.ev.thought("\n")
        return r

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
            if ok and spec.group == "cad" and spec.kind == "edit" and isinstance(out, dict) and isinstance(out.get("result"), str):
                idle = verify.check_edit(name.removeprefix("cad_"), args, out["result"])
                if idle:
                    text = f"CHECK FAILED. {idle}\n{text}"
                now = verify.design_now(self._cad("measure", {})) if name != "cad_save" else ""
                if now:
                    text += "\n" + now
            limit = spec.group == "calc" and isinstance(out, dict) and out.get("ok") is False and "error" not in out      # a result: "no, too hot"
            self.facts.append({"tool": name, "args": args, "ok": ok or limit, "out": out})
            self.tool_results += ok
            self.cad_changes += ok and spec.group == "cad" and spec.kind == "edit"
            self.ev.tool_end(cid, ok, text)
        return {"text": text, "images": images}

    # ================================================================ team tools
    def _team_tools(self, a: AgentDef, groups: set[str], depth: int) -> list[ToolSpec]:
        S = {"type": "string"}
        r, bb = self.roster, self.board
        T: list[ToolSpec] = []
        idle_chief = a.role == "chief" and not bb.name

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

        if idle_chief:
            team("open_project", "Open or create a project folder. Only when the user asks to build, model or change something, or "
                 "to continue a project; the project's tools appear then.",
                 obj({"name": S}, ["name"]), lambda depth, name: self._open(name), "edit")
            if self.consult_fn is not None:      # always listed, so that the tools stay the same for every level
                team("consult_team", CONSULT_TEAM, obj({"question": S, "context": S}, ["question"]),
                     lambda depth, question, context="": self.consult_fn(question, context) if self.level != "fast" else
                     {"ok": False, "error": "this is a quick question: answer it yourself with your own tools"})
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
                team("consult_team", CONSULT_TEAM, obj({"question": S, "context": S}, ["question"]),
                     lambda depth, question, context="": self.consult_fn(question, context))
            if r.reviewers() and not self._small():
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
                 + (f"Project blackboard:\n{self.board.summary()}\n\nDESIGN_SPEC:\n{self.board.spec_text()}\n\n"
                    if self.board.name and not self.consult_mode else "")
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


CONSULT_TEAM = ("Ask the department leads for design advice (no project needed): the departments the question needs answer, each "
                "from its own calculations. Use it before a project exists, for what needs a department's work.")
PLAN = ("(System: plan before you work. Reply with JSON only: {\"goal\": \"what the user really needs\", \"constraints\": [], "
        "\"unknowns\": [\"only what the request leaves open\"], \"assume\": [\"your value for each unknown\"], \"steps\": [\"at most 5, each names the tool it uses\"]}. "
        "Copy every value of the request into constraints as it stands: never replace one by an assumption. "
        "Few words, no results yet, no tool call.)")
CALCULATE = (
    "You plan the work on an engineer's request and choose the calculations it needs; a program runs them. Reply with JSON. "
    "goal: what the user really needs. constraints: every value of the request as it stands. unknowns: only what the request leaves open. "
    "assume: your value for each unknown. For each of the calls: finds (what it gives), formula (in symbols), name (the calculation made "
    "for this, from the list; arithmetic only if none is), inputs (real values, the units are in the input names; leave out optional ones "
    "you do not know). arithmetic takes one expression with numbers only: put the whole formula in it, each quantity times its count. One "
    "call for each case to compare. No call may need the result of another. Leave calls empty if nothing is to be calculated. steps: what "
    "else is to do, at most 5. Few words.\nCalculations:\n")
_TEXTS = {"type": "array", "maxItems": 5, "items": {"type": "string"}}
PLAN_FORM = {"type": "object", "required": ["goal", "constraints", "unknowns", "assume", "calls", "steps"], "properties": {
    "goal": {"type": "string"}, "constraints": _TEXTS, "unknowns": _TEXTS, "assume": _TEXTS,
    "calls": {"type": "array", "maxItems": 6, "items": {
        "type": "object", "required": ["finds", "formula", "name", "inputs"], "properties": {
            "finds": {"type": "string"}, "formula": {"type": "string"},
            "name": {"type": "string", "enum": [c["name"] for rows in calcs.catalog()["calculations"].values() for c in rows]},
            "inputs": {"type": "object"}}}},
    "steps": _TEXTS}}
DONE = "(System: these calculations are done; use their results as they are, and call tools only for what is missing or failed)\n{}"
SHAPE = ("Start with the answer itself in one sentence, then the key numbers, then at most three risks, only those that could "
         "really make this fail. No headings, no repeats, under 150 words (a design: under 300).")
WORK = "Now do it: call the tools for every number first, with the values of the request, and write the answer only from their results. Look for what would make the design fail. " + SHAPE
BUILD = ("(System: this asks for something to be built. Call open_project now, then write_spec with the user's values and your "
         "defaults, then show the short summary and ask for LOCK. No design work before that.)")
QUICK = ("(System: a quick question. If a tool covers it (eng_calc, fasteners_info, parts_search, material_get), call it first, also for "
         "standard values. Then answer in at most three sentences.)")
FIX = "(System check: {} Correct only this, then give the whole answer again, without mentioning this check.)"
UNSOLVED = "\n\n**Not solved:** a check still finds a problem: {} Verify the numbers before you use them."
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


def read_plan(text: str) -> dict | None:
    m = re.search(r"\{.*\}", text or "", re.S)
    try:
        v = json.loads(m.group(0), strict=False) if m else None
    except ValueError:
        return None
    if not isinstance(v, dict) or not v.get("goal") or not isinstance(v.get("steps"), list):
        return None

    def texts(k):
        x = v.get(k)
        return [clip(str(s), 200) for s in (x if isinstance(x, list) else [x] if x else [])][:5]
    return {"goal": clip(str(v["goal"]), 300), **{k: texts(k) for k in ("constraints", "unknowns", "assume", "steps")}}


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
