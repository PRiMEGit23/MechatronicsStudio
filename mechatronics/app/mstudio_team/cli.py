"""mstudio-team command line.

  python -m mstudio_team setup-lmstudio [--dry-run]   add "mechatronics-team" to LM Studio's mcp.json
  python -m mstudio_team remove-lmstudio               take it out again (the uninstaller runs this)
  python -m mstudio_team doctor [--no-probe] [--json]  check LM Studio, the model, tool calling, the team, the app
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


def remove_lmstudio(quiet: bool = False) -> int:
    """Take this copy's entry out of LM Studio's mcp.json; another copy's entry and all others stay."""
    f = lmstudio_mcp_json()
    say = (lambda *a: None) if quiet else print
    try:
        data = json.loads(f.read_text(encoding="utf-8-sig"))
        entry = data["mcpServers"][SERVER]
        mine = Path(entry["command"]) == Path(server_python())
    except (OSError, ValueError, KeyError, TypeError):
        say(f"No '{SERVER}' entry to take out of {f}.")
        return 0
    if not mine:
        say(f"'{SERVER}' in {f} belongs to another copy of the app; left as it is.")
        return 0
    del data["mcpServers"][SERVER]
    tmp = f.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, f)
    say(f"'{SERVER}' taken out of {f}.")
    return 0


# ---------------------------------------------------------------------------- doctor
LMSTUDIO_URL = "https://lmstudio.ai"
MODEL_HINT = ("Qwen3.6-35B-A3B, Q4_K_M. On a 16 GB graphics card turn on expert offload "
              "(\"Force model expert weights onto CPU\") when you load it")


def lmstudio_installed() -> bool:
    if lmstudio_mcp_json().parent.exists():
        return True
    local = Path(os.environ.get("LOCALAPPDATA") or "")
    return any((local / "Programs" / d / "LM Studio.exe").exists() for d in ("LM Studio", "lm-studio"))


def _team_server_tools() -> list[str]:
    """Start the team's MCP server the way LM Studio does and list its tools."""
    from .mcp_client import McpClient
    e = server_entry()
    client = McpClient("mechatronics-team", e["command"], e["args"], e["env"])
    try:
        return [t["name"] for t in client.start(timeout=30).tools]
    finally:
        client.close()


def _bridge(wait: float) -> tuple[bool, str]:
    """The team's way into the open design: connect to the app and list its tools."""
    from .studio import Studio, status
    end = time.monotonic() + wait
    ok, detail = status()
    while not ok and time.monotonic() < end:
        time.sleep(0.5)
        ok, detail = status()
    if not ok:
        return False, detail
    app = Studio()
    try:
        err = app._connect()
        return (False, err) if err else (True, f"{detail}, {len(app.client.tools)} tools")
    finally:
        app.close()


def checks(probe: bool = True, wait_app: float = 0.0):
    """The checks one by one, as they finish: {id, ok, what, detail, fix}. The app's setup window
    shows the same ones (`doctor --json`)."""
    from .llm import LLM, list_models, pick_model
    cfg = load_config()
    c = cfg["llm"]

    def result(cid, ok, what, detail, fix="", **more):
        return {"id": cid, "ok": bool(ok), "what": what, "detail": str(detail), "fix": "" if ok else fix, **more}

    models = list_models(c["base_url"], c.get("api_key", ""))
    installed = lmstudio_installed()
    if models:
        yield result("server", True, "Model server", c["base_url"])
    elif installed:
        yield result("server", False, "Model server", f"{c['base_url']} not reachable",
                     "Open LM Studio, go to the Developer tab and start the server (port 1234).", installed=True)
    else:
        yield result("server", False, "Model server", "LM Studio was not found on this computer",
                     f"Install LM Studio ({LMSTUDIO_URL}), then download a model: {MODEL_HINT}.", installed=False)
    model = pick_model(c.get("model", ""), models) if models else ""
    loaded = [m for m in models if m.get("loaded")]
    known = any(m.get("loaded") is not None for m in models)
    ready = bool(loaded) or (bool(models) and not known)
    yield result("model", ready, "Loaded model", model or "none", f"Load one model in LM Studio. Suggested: {MODEL_HINT}.")
    info = next((m for m in models if m["id"] == model), None)
    if ready and info and info.get("tool_use") is False:
        yield result("tools", False, "Tool calling", f"{model} cannot use tools", "Load a model that can (Qwen3 or gpt-oss).")
    elif ready and probe:
        tool = {"type": "function", "function": {"name": "eng_calc", "description": "run a calculation",
                                                  "parameters": {"type": "object", "properties": {"name": {"type": "string"}},
                                                                 "required": ["name"]}}}
        t = time.time()
        try:
            r = LLM(c["base_url"], model, c.get("api_key", ""), 0.0, 512, 120).chat(
                [{"role": "user", "content": "Call eng_calc with name 'heatsink'. Do not answer in text."}], [tool])
            good = any(x["name"] == "eng_calc" for x in r["tool_calls"])
            yield result("tools", good, "Tool calling", f"{'works' if good else 'the model did not call the tool'} ({time.time() - t:.0f} s)",
                         "Use a model that can call tools (Qwen3 or gpt-oss) with its own chat template.")
        except Exception as e:
            yield result("tools", False, "Tool calling", str(e)[:200], "Load the model again in LM Studio, then check again.")
    else:
        yield result("tools", ready, "Tool calling", "not tried" if ready else "needs a loaded model", "Load a model first.")
    try:
        names = _team_server_tools()
        yield result("team", "ask_team" in names, "Team server", f"starts, {len(names)} tools",
                     "Reinstall Mechatronics Studio: its team server is not complete.")
    except Exception as e:
        yield result("team", False, "Team server", f"does not start ({type(e).__name__}: {str(e)[:160]})",
                     f"Reinstall Mechatronics Studio, or run: \"{server_python()}\" -m pip install mcp")
    ok, detail = _bridge(wait_app)
    yield result("bridge", ok, "MCP bridge", detail,
                 "Optional: it lets LM Studio's chat work in your open design. In Mechatronics Studio turn on "
                 "Settings › Assistant › Let AI agents connect. The chat in the app works without it.")
    f = lmstudio_mcp_json()
    entry = None
    try:
        entry = json.loads(f.read_text(encoding="utf-8-sig") or "{}").get("mcpServers", {}).get(SERVER)
    except (OSError, ValueError, AttributeError):
        pass
    mine = bool(entry) and entry.get("command") == server_entry()["command"] and Path(entry["command"]).exists()
    yield result("chat", mine, "Team in LM Studio's chat",
                 "added" if mine else ("added for another copy of the app" if entry else "not added"),
                 "python -m mstudio_team setup-lmstudio" if installed else "Open LM Studio once, then check again.")


def doctor(probe: bool = True, as_json: bool = False, wait_app: float = 0.0) -> int:
    bad = 0
    if not as_json:
        print(f"mstudio-team doctor (settings: {team_toml()})\n")
    for r in checks(probe, wait_app):
        bad += not r["ok"]
        if as_json:
            print(json.dumps(r, ensure_ascii=False), flush=True)
            continue
        print(f"  {'ok  ' if r['ok'] else 'FIX '}{r['what']:26} {r['detail']}", flush=True)
        if r["fix"]:
            print(f"      -> {r['fix']}")
    if not as_json:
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
        return doctor(probe="--no-probe" not in args, as_json="--json" in args,
                      wait_app=5.0 if "--wait-app" in args else 0.0)
    if cmd == "remove-lmstudio":
        return remove_lmstudio(quiet="--quiet" in args)
    if cmd == "ask" and len(args) > 1:
        return ask(" ".join(args[1:]))
    if cmd == "mcp":
        from .mcp_server import main as serve
        serve()
        return 0
    print(__doc__)
    return 0 if cmd in ("help", "-h", "--help") else 2
