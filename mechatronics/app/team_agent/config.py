"""Configuration: config/config.json, then ~/.sc-eng-team/config.json, then environment variables."""
from __future__ import annotations

import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

DEFAULTS = {
    "llm": {"base_url": "http://127.0.0.1:8080/v1", "model": "Qwen4-35B-A3B", "api_key": "",
            "temperature": 0.3, "max_tokens": 4096, "timeout_s": 900, "extra": {}},
    "workspace": "~/sc-eng-team/projects",
    "bridge": "~/sc-eng-team/bridge",          # folder granted to the Mechatronics plugin in SolidCraft
    "agents_dir": "agents",
    "approvals": "ask",              # ask | auto  (external programs: FEA, SPICE, KiCad, PlatformIO …)
    "vision": False,                 # send SolidCraft screenshots / attached views to the model
    "show_thoughts": True,
    "chief_max_steps": 40,
    "max_tool_chars": 6000,
    "max_report_chars": 5000,
    "chief_history_messages": 60,
    "solidcraft_fallback": None,     # e.g. {"command": "solidcraft-cli", "args": ["mcp"]} when run outside the panel
}


def _merge(a: dict, b: dict) -> dict:
    out = dict(a)
    for k, v in b.items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def load_config() -> dict:
    cfg = dict(DEFAULTS)
    for f in (ROOT / "config" / "config.json", Path.home() / ".sc-eng-team" / "config.json",
              Path(os.environ["SC_TEAM_CONFIG"]) if os.environ.get("SC_TEAM_CONFIG") else None):
        if f and f.exists():
            cfg = _merge(cfg, json.loads(f.read_text(encoding="utf-8")))
    env = os.environ
    if env.get("SC_TEAM_LLM_URL"):
        cfg["llm"]["base_url"] = env["SC_TEAM_LLM_URL"]
    if env.get("SC_TEAM_MODEL"):
        cfg["llm"]["model"] = env["SC_TEAM_MODEL"]
    if env.get("SC_TEAM_API_KEY"):
        cfg["llm"]["api_key"] = env["SC_TEAM_API_KEY"]
    if env.get("SC_TEAM_WORKSPACE"):
        cfg["workspace"] = env["SC_TEAM_WORKSPACE"]
    if env.get("SC_TEAM_APPROVALS"):
        cfg["approvals"] = env["SC_TEAM_APPROVALS"]
    return cfg
