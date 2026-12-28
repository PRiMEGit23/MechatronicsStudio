"""The engineering team as an MCP server (stdio), for LM Studio's chat or any MCP client.

    python -m mstudio_team.mcp_server

Team tools: ask_team, ask_department, design_review (the same core the Studio chat uses).
CAD tools: create_part, edit_feature, list_features, export, forwarded to the running app.

Recursion guard: the team's own model calls go straight to the model server with only the team's
internal tools, never these MCP tools; one team call runs at a time; nested servers (started from
inside a team call) refuse past MSTUDIO_TEAM_DEPTH; every call has a deadline (team.toml timeout_s).
"""
from __future__ import annotations

import json
import os
import sys
import threading
from typing import Any

from . import __version__
from .config import load_config
from .llm import LLMError

DEPTH_ENV = "MSTUDIO_TEAM_DEPTH"
INSTRUCTIONS = ("Mechatronics engineering team (mechanical, electronics, communication leads with specialists). "
                "Use ask_team for design questions; ask_department for one discipline; design_review to check a "
                "spec. A question may start with \"fast:\", \"normal:\" or \"deep:\" to set how much work it gets; without it "
                "the team decides. Answers are short; `summary` holds each department's details. When `estimate` is true, no "
                "tool or source is behind the numbers: keep that note when you pass the answer on. CAD tools change the design "
                "open in Mechatronics Studio.")


class TeamService:
    """The tool logic, free of the MCP SDK so it can be tested directly."""

    def __init__(self, cfg: dict | None = None, llm: Any = None, studio: Any = None):
        self.cfg = cfg or load_config()
        self._llm = llm
        self._team = None
        self._studio = studio
        self._busy = threading.Lock()
        self.depth = _int(os.environ.get(DEPTH_ENV), 0)
        self.max_depth = int(self.cfg.get("team", {}).get("max_depth", 2))

    # ---------------------------------------------------------------- team
    def team(self):
        if self._team is None:
            from .core import Team
            cfg = self.cfg
            t = float(cfg.get("team", {}).get("timeout_s", 600))
            cfg["llm"]["timeout_s"] = min(float(cfg["llm"].get("timeout_s", 900)), t)
            self._team = Team(cfg, llm=self._llm)
        return self._team

    def _run(self, fn, *args) -> dict:
        if self.depth >= self.max_depth:
            return {"error": "the team was called from inside a team call; answer directly instead"}
        if not self._busy.acquire(blocking=False):
            return {"error": "the team is already working on another question; wait for it, then ask again"}
        os.environ[DEPTH_ENV] = str(self.depth + 1)       # anything started from here sees the nesting
        try:
            return fn(*args)
        except LLMError as e:
            return {"error": f"model error: {e}. Is LM Studio running with a model loaded? "
                             "Run: python -m mstudio_team doctor"}
        except Exception as e:  # a tool never takes the server down
            return {"error": f"{type(e).__name__}: {e}"}
        finally:
            os.environ[DEPTH_ENV] = str(self.depth)
            self._busy.release()

    def ask_team(self, question: str, context: str = "") -> dict:
        if not (question or "").strip():
            return {"error": "question is empty"}
        return self._run(lambda: self.team().ask_team(question, context or ""))

    def ask_department(self, dept: str, question: str) -> dict:
        if not (question or "").strip():
            return {"error": "question is empty"}
        return self._run(lambda: self.team().ask_department(dept, question))

    def design_review(self, spec: str) -> dict:
        if not (spec or "").strip():
            return {"error": "spec is empty"}
        return self._run(lambda: self.team().design_review(spec))

    # ---------------------------------------------------------------- CAD
    def studio(self):
        if self._studio is None:
            from .studio import Studio
            self._studio = Studio()
        return self._studio

    def create_part(self, steps: list) -> dict:
        if not isinstance(steps, list) or not steps:
            return {"ok": False, "error": "steps must be a list of {command, params}"}
        return self.studio().call("batch", {"steps": list(steps)})

    def edit_feature(self, feature: str, set: dict) -> dict:  # noqa: A002 - matches timeline.edit
        return self.studio().call("execute", {"command": "timeline.edit", "params": {"feature": feature, "set": set}})

    def list_features(self) -> dict:
        return self.studio().call("inspect_design", {})

    def export(self, path: str, format: str = "") -> dict:  # noqa: A002
        args = {"path": path}
        if format:
            args["format"] = format
        return self.studio().call("export", args)


def _int(v, d: int) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return d


def _text(result: dict) -> str:
    return json.dumps(result, ensure_ascii=False, default=str)


def build_server(service: TeamService | None = None):
    try:
        from mcp.server.mcpserver import MCPServer as Server
    except ImportError:
        from mcp.server.fastmcp import FastMCP as Server  # mcp 1.x
    import anyio

    svc = service or TeamService()
    srv = Server("mechatronics-team", instructions=INSTRUCTIONS)

    async def bg(fn, *a):
        return _text(await anyio.to_thread.run_sync(fn, *a))

    @srv.tool(description="Ask the whole engineering team. The leads decide which departments answer "
                          "(mechanical, electronics, communication); you get one combined answer, plus each "
                          "department's details in `summary`.")
    async def ask_team(question: str, context: str = "") -> str:
        return await bg(svc.ask_team, question, context)

    @srv.tool(description="Ask one department: dept is mechanical, electronics or communication.")
    async def ask_department(dept: str, question: str) -> str:
        return await bg(svc.ask_department, dept, question)

    @srv.tool(description="Review a design spec (text) with all three departments. Returns verdict "
                          "(pass, pass_with_actions, fail) and findings with severity and action.")
    async def design_review(spec: str) -> str:
        return await bg(svc.design_review, spec)

    @srv.tool(description="Build a part in the open Mechatronics Studio design: steps is a list of "
                          "{command, params} app commands run as one undo step (e.g. sketch.create, "
                          "sketch.rectangle.two_point, solid.extrude).")
    async def create_part(steps: list[dict[str, Any]]) -> str:
        return await bg(svc.create_part, steps)

    @srv.tool(description="Change a feature in the open design: feature is its id or name, set holds the "
                          "fields to change, e.g. {\"extent\": {\"distance\": \"30\"}}.")
    async def edit_feature(feature: str, set: dict[str, Any]) -> str:  # noqa: A002
        return await bg(svc.edit_feature, feature, set)

    @srv.tool(description="List the open design's features, bodies and parameters.")
    async def list_features() -> str:
        return await bg(svc.list_features)

    @srv.tool(description="Export the open design to a file: path ends in .step, .stl, .3mf, .urdf ...")
    async def export(path: str, format: str = "") -> str:  # noqa: A002
        return await bg(svc.export, path, format)

    return srv


def main() -> None:
    try:
        srv = build_server()
    except ImportError as e:
        print(f"mechatronics-team MCP server needs the 'mcp' package ({e}). "
              f"Install it: \"{sys.executable}\" -m pip install mcp", file=sys.stderr)
        sys.exit(2)
    print(f"mechatronics-team MCP server {__version__} on stdio", file=sys.stderr)
    srv.run("stdio")


if __name__ == "__main__":
    main()
