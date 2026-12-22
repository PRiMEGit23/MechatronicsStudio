"""mstudio-team command line.

  python -m mstudio_team setup-lmstudio [--dry-run]   add "mechatronics-team" to LM Studio's mcp.json
  python -m mstudio_team doctor [--no-probe]          check LM Studio, the model, tool calling, mcp.json, the app
  python -m mstudio_team ask "question"               ask the team from a terminal
  python -m mstudio_team mcp                          run the MCP server (same as -m mstudio_team.mcp_server)
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import time
from pathlib import Path

from . import APP_DIR
from .config import ensure_team_toml, load_config, team_toml

SERVER = "mechatronics-team"


def lmstudio_mcp_json() -> Path:
    if os.environ.get("LMSTUDIO_MCP_JSON"):
        return Path(os.environ["LMSTUDIO_MCP_JSON"])
    home = os.environ.get("USERPROFILE") or str(Path.home())
    return Path(home) / ".lmstudio" / "mcp.json"


def server_python() -> str:
    """The interpreter LM Studio should start: python.exe (not pythonw: stdio needs a console program)."""
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe" and (exe.parent / "python.exe").exists():
        exe = exe.parent / "python.exe"
    return str(exe)


def server_entry() -> dict:
    return {"command": server_python(), "args": ["-m", "mstudio_team.mcp_server"],
            "env": {"PYTHONPATH": str(APP_DIR), "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}}


def merge_entry(data: dict, entry: dict) -> tuple[dict, str]:
    """(new data, what happened: added | updated | unchanged). Other servers are kept as they are."""
    servers = data.get("mcpServers")
    if not isinstance(servers, dict):
        servers = {}
    old = servers.get(SERVER)
    if old == entry:
        return data, "unchanged"
    out = dict(data)
    out["mcpServers"] = {**servers, SERVER: entry}
    return out, ("updated" if old is not None else "added")


def setup_lmstudio(dry_run: bool = False, quiet: bool = False) -> int:
    f = lmstudio_mcp_json()
    say = (lambda *a: None) if quiet else print
    try:
        import mcp  # noqa: F401  (LM Studio would start a server that cannot run)
    except ImportError:
        say(f"This Python has no 'mcp' package, so LM Studio could not start the team; nothing changed. "
            f"Install it: \"{server_python()}\" -m pip install mcp")
        return 1
    data: dict = {}
    if f.exists():
        try:
            text = f.read_text(encoding="utf-8-sig")
            data = json.loads(text) if text.strip() else {}
            if not isinstance(data, dict):
                raise ValueError("not a JSON object")
        except (OSError, ValueError) as e:
            say(f"LM Studio's {f} could not be read ({e}); left as it is. Fix it, then run this again.")
            return 1
    elif not f.parent.exists():
        say(f"LM Studio is not set up for this user ({f.parent} is missing). Install and open LM Studio once, "
            "then run: python -m mstudio_team setup-lmstudio")
        return 1
    new, what = merge_entry(data, server_entry())
    if what == "unchanged":
        say(f"LM Studio already has '{SERVER}' ({f}).")
        return 0
    if dry_run:
        say(json.dumps(new, indent=2))
        return 0
    if f.exists():
        backup = f.with_name(f"mcp.json.bak-{time.strftime('%Y%m%d-%H%M%S')}")
        shutil.copy2(f, backup)
        say(f"Backup: {backup}")
    tmp = f.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(new, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, f)
    try:
        ensure_team_toml()
    except OSError:
        pass
    say(f"'{SERVER}' {what} in {f}. In LM Studio's chat, turn it on under the tools (plug) button.")
    return 0


# ---------------------------------------------------------------------------- doctor
def doctor(probe: bool = True) -> int:
    from .llm import LLM, list_models, pick_model
    from .studio import status as studio_status
    cfg = load_config()
    c = cfg["llm"]
    bad = 0

    def line(ok, what, detail, fix=""):
        nonlocal bad
        bad += 0 if ok else 1
        mark = "ok  " if ok else "FIX "
        print(f"  {mark}{what:18} {detail}")
        if fix and not ok:
            print(f"      -> {fix}")

    print(f"mstudio-team doctor (settings: {team_toml()})\n")
    try:
        import mcp  # noqa: F401
        line(True, "mcp package", "installed")
    except ImportError:
        line(False, "mcp package", "missing", f"\"{server_python()}\" -m pip install mcp")
    models = list_models(c["base_url"], c.get("api_key", ""))
    line(bool(models), "model server", c["base_url"] + ("" if models else " not reachable"),
         "Start LM Studio and its local server (Developer tab > Start server, port 1234), "
         "or set [llm] base_url in team.toml.")
    model = pick_model(c.get("model", ""), models) if models else ""
    loaded = [m for m in models if m.get("loaded")]
    known = any(m.get("loaded") is not None for m in models)
    if models:
        ok = bool(loaded) or not known
        line(ok, "model loaded", model or "none",
             "Load one model in LM Studio (one only: 16 GB VRAM).")
        if c.get("model") and model and model != c["model"]:
            print(f"      note: the settings name '{c['model']}', which is not loaded; the team uses '{model}'.")
        info = next((m for m in models if m["id"] == model), None)
        if info and info.get("tool_use") is False:
            line(False, "tool calling", f"{model} has no tool use", "Load a model with tool use (Qwen3, gpt-oss).")
        elif probe and model and (loaded or not known):
            tool = {"type": "function", "function": {"name": "eng_calc", "description": "run a calculation",
                                                      "parameters": {"type": "object", "properties": {"name": {"type": "string"}},
                                                                     "required": ["name"]}}}
            t = time.time()
            try:
                r = LLM(c["base_url"], model, c.get("api_key", ""), 0.0, 512, 120).chat(
                    [{"role": "user", "content": "Call eng_calc with name 'heatsink'. Do not answer in text."}], [tool])
                good = any(x["name"] == "eng_calc" for x in r["tool_calls"])
                line(good, "tool calling", f"{'works' if good else 'the model did not call the tool'} ({time.time() - t:.0f}s)",
                     "Use a tool-capable model (Qwen3, gpt-oss) with its chat template.")
            except Exception as e:
                line(False, "tool calling", str(e)[:200])
        elif info and info.get("tool_use"):
            line(True, "tool calling", "model reports tool use")
    f = lmstudio_mcp_json()
    entry = None
    try:
        entry = json.loads(f.read_text(encoding="utf-8-sig") or "{}").get("mcpServers", {}).get(SERVER)
    except (OSError, ValueError, AttributeError):
        pass
    want = server_entry()
    line(entry is not None and entry.get("command") == want["command"], "LM Studio mcp.json",
         f"{f}: " + ("entry present" if entry else "no entry") +
         ("" if not entry or entry.get("command") == want["command"] else " (other Python)"),
         "python -m mstudio_team setup-lmstudio")
    if entry and not Path(entry.get("command", "")).exists():
        line(False, "server program", entry.get("command", ""), "python -m mstudio_team setup-lmstudio")
    ok, detail = studio_status()
    line(ok, "Mechatronics Studio", detail,
         "Start Mechatronics Studio and open its chat (CAD tools only; team tools work without it).")
    print("\nAll good." if not bad else f"\n{bad} thing(s) to fix.")
    return 0 if not bad else 1


def ask(question: str) -> int:
    from .core import Team
    try:
        r = Team().ask_team(question)
    except Exception as e:
        print(f"error: {e}")
        return 1
    print(r["answer"])
    print(f"\n(departments: {', '.join(r['departments'])})")
    return 0


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):   # Windows consoles are cp1252: never fail on a symbol
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    args = list(sys.argv[1:] if argv is None else argv)
    cmd = args[0] if args else "help"
    if cmd == "setup-lmstudio":
        return setup_lmstudio(dry_run="--dry-run" in args, quiet="--quiet" in args)
    if cmd == "doctor":
        return doctor(probe="--no-probe" not in args)
    if cmd == "ask" and len(args) > 1:
        return ask(" ".join(args[1:]))
    if cmd == "mcp":
        from .mcp_server import main as serve
        serve()
        return 0
    print(__doc__)
    return 0 if cmd in ("help", "-h", "--help") else 2
