"""Shared helpers for workbench tools: tool specs, external-program discovery, subprocess runs."""
from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

MAX_OUT = 12_000
# On Windows the studio runs windowless (pythonw); stop child console programs from flashing a window.
NO_WINDOW = {"creationflags": 0x08000000} if os.name == "nt" else {}


@dataclass
class ToolSpec:
    name: str
    description: str
    parameters: dict                      # JSON schema (object)
    fn: Callable[..., Any]
    group: str
    needs_approval: bool = False          # runs an external program or writes outside the project
    kind: str = "execute"                 # ACP tool kind: read | edit | execute | search | think | other

    def schema(self) -> dict:
        return {"type": "function", "function": {
            "name": self.name, "description": self.description, "parameters": self.parameters}}


def obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


def find_program(*names: str, env_var: str | None = None) -> str | None:
    """Locate an external program: explicit env var first, then PATH."""
    if env_var and os.environ.get(env_var):
        p = os.environ[env_var]
        if Path(p).exists() or shutil.which(p):
            return p
    for n in names:
        p = shutil.which(n)
        if p:
            return p
    import sys
    for d in (Path(sys.prefix) / "Scripts", Path(sys.prefix) / "bin"):  # tools pip-installed into the app's Python
        for n in names:
            for cand in (d / n, d / f"{n}.exe"):
                if cand.exists():
                    return str(cand)
    return None


def missing(program: str, install_hint: str) -> dict:
    return {"ok": False, "error": f"{program} not found on PATH", "install": install_hint}


def run(cmd: list[str], cwd: str | Path | None = None, timeout: int = 900, env: dict | None = None) -> dict:
    e = os.environ.copy()
    if env:
        e.update(env)
    try:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout, env=e,
                           encoding="utf-8", errors="replace", **NO_WINDOW)
    except subprocess.TimeoutExpired:
        return {"ok": False, "returncode": None, "error": f"timed out after {timeout}s", "cmd": " ".join(cmd)}
    except FileNotFoundError as ex:
        return {"ok": False, "returncode": None, "error": str(ex), "cmd": " ".join(cmd)}
    return {"ok": p.returncode == 0, "returncode": p.returncode, "cmd": " ".join(cmd),
            "stdout": clip(p.stdout), "stderr": clip(p.stderr, 4000)}


def clip(s: str, n: int = MAX_OUT) -> str:
    s = s or ""
    return s if len(s) <= n else s[: n // 2] + f"\n…[{len(s) - n} chars cut]…\n" + s[-n // 2:]


def resolve_in(base: Path, rel: str) -> Path:
    """Resolve a path that must stay inside `base` (absolute paths inside base are accepted)."""
    p = (base / rel).resolve() if not os.path.isabs(rel) else Path(rel).resolve()
    if base.resolve() not in [p, *p.parents]:
        raise ValueError(f"path '{rel}' is outside the project folder")
    return p
