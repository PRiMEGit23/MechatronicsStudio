"""Team settings, read in this order (later wins):

  built-in defaults
  <app>/config/config.json and ~/.mstudio-team/config.json   (older settings files, still read)
  %APPDATA%/MechatronicsStudio/team.toml                    (the place to change the model)
  environment variables (MSTUDIO_TEAM_BASE_URL, MSTUDIO_TEAM_MODEL, MSTUDIO_TEAM_API_KEY, ...)

team.toml:

    [llm]
    base_url = "http://localhost:1234/v1"   # LM Studio; OpenRouter: "https://openrouter.ai/api/v1"
    api_key = ""
    model = ""                              # empty: the model LM Studio already has loaded

    [team]
    max_depth = 2        # how deep leads may hand work down (lead -> specialist)
    timeout_s = 600      # one team answer, end to end
    think_tokens = 1000  # longest thinking before one reply of the chief or a lead, for deep requests only
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

try:
    import tomllib
except ImportError:  # Python < 3.11
    tomllib = None  # type: ignore[assignment]

ROOT = Path(__file__).resolve().parent.parent          # mechatronics/app

DEFAULTS = {
    "llm": {"base_url": "http://localhost:1234/v1", "model": "", "api_key": "",
            # 0.6 and 0.95: at lower temperatures Qwen models often think in circles until the length limit
            "temperature": 0.6, "top_p": 0.95, "max_tokens": 4096, "timeout_s": 900, "extra": {}},
    "team": {"max_depth": 2, "timeout_s": 600, "max_answer_chars": 4000,
             # deep requests: how long the chief or a lead may think before one reply, and in one piece of work
             "think_tokens": 1000, "think_total": 2000},
    "workspace": "~/mstudio-team/projects",
    "bridge": "~/mstudio-team/bridge",
    "agents_dir": "agents",
    "approvals": "ask",              # ask | auto  (external programs: FEA, SPICE, KiCad, PlatformIO ...)
    "vision": False,
    "show_thoughts": True,
    "chief_max_steps": 40,
    "max_tool_chars": 6000,
    "max_report_chars": 5000,
    "chief_history_messages": 60,
    "mstudio_fallback": None,
}

TEMPLATE = """# Mechatronics Studio engineering team: model settings.
# LM Studio (default): leave model empty to use the model LM Studio already has loaded.
# OpenRouter: base_url = "https://openrouter.ai/api/v1", api_key = "sk-or-...", model = "qwen/qwen3-coder"

[llm]
base_url = "http://localhost:1234/v1"
api_key = ""
model = ""

[team]
max_depth = 2
timeout_s = 600
"""


def settings_dir() -> Path:
    if os.name == "nt":
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        return Path(base) / "MechatronicsStudio"
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "mechatronics-studio"


def team_toml() -> Path:
    if os.environ.get("MSTUDIO_TEAM_CONFIG"):
        return Path(os.environ["MSTUDIO_TEAM_CONFIG"])
    return settings_dir() / "team.toml"


def _merge(a: dict, b: dict) -> dict:
    out = dict(a)
    for k, v in b.items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def _read_json(f: Path) -> dict:
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _read_toml(f: Path) -> dict:
    if tomllib is None:
        return {}
    try:
        return tomllib.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        print(f"mstudio_team: ignoring {f}: {e}", file=sys.stderr)
        return {}


def load_config() -> dict:
    cfg = json.loads(json.dumps(DEFAULTS))
    legacy = [ROOT / "config" / "config.json", Path.home() / ".mstudio-team" / "config.json"]
    if os.environ.get("MSTUDIO_TEAM_JSON"):
        legacy.append(Path(os.environ["MSTUDIO_TEAM_JSON"]))
    for f in legacy:
        if f.exists():
            cfg = _merge(cfg, _read_json(f))
    t = team_toml()
    if t.exists():
        cfg = _merge(cfg, _read_toml(t))
    env = os.environ
    for key, name in (("base_url", "MSTUDIO_TEAM_BASE_URL"), ("model", "MSTUDIO_TEAM_MODEL"),
                      ("api_key", "MSTUDIO_TEAM_API_KEY")):
        if env.get(name):
            cfg["llm"][key] = env[name]
    if env.get("MSTUDIO_TEAM_TIMEOUT"):
        try:
            cfg["team"]["timeout_s"] = float(env["MSTUDIO_TEAM_TIMEOUT"])
        except ValueError:
            pass
    if env.get("MSTUDIO_TEAM_WORKSPACE"):
        cfg["workspace"] = env["MSTUDIO_TEAM_WORKSPACE"]
    if env.get("MSTUDIO_TEAM_APPROVALS"):
        cfg["approvals"] = env["MSTUDIO_TEAM_APPROVALS"]
    return cfg


def ensure_team_toml() -> Path:
    """Write the commented template if there is no team.toml yet."""
    f = team_toml()
    if not f.exists():
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(TEMPLATE, encoding="utf-8")
    return f


def save_llm_setting(key: str, value: str) -> None:
    """Set one `[llm]` value in team.toml, keeping the rest of the file as it is."""
    f = ensure_team_toml()
    text = f.read_text(encoding="utf-8")
    line = f'{key} = {json.dumps(value)}'
    sec = re.search(r"(?m)^\[llm\]\s*$", text)
    if not sec:
        text = text.rstrip() + f"\n\n[llm]\n{line}\n"
    else:
        nxt = re.search(r"(?m)^\[", text[sec.end():])
        end = sec.end() + (nxt.start() if nxt else len(text) - sec.end())
        body = text[sec.end():end]
        pat = re.compile(rf"(?m)^{re.escape(key)}\s*=.*$")
        body = pat.sub(line, body, count=1) if pat.search(body) else "\n" + line + body
        text = text[:sec.end()] + body + text[end:]
    f.write_text(text, encoding="utf-8")
