"""Reaching the running Mechatronics Studio from outside the app (the MCP server's CAD tools).

The app writes the port of its control channel to %LOCALAPPDATA%/MechatronicsStudio/control/current.port
while it runs (the chat panel or "allow agents" turns it on). `mechstudio-cli mcp --connect` speaks
to it; we start that once and forward calls. Every failure is a plain message, never a crash.
"""
from __future__ import annotations

import json
import os
import shutil
import socket
from pathlib import Path

from . import APP_DIR
from .mcp_client import McpClient

NOT_RUNNING = ("Mechatronics Studio not running (or not accepting agents). Start Mechatronics Studio and "
               "open its chat panel, or turn on Preferences > AI > Allow agents, then try again.")


def data_dir() -> Path | None:
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA")
        return Path(base) / "MechatronicsStudio" if base else None
    xdg = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(xdg) / "mechatronics-studio"


def current_port() -> int | None:
    if os.environ.get("MSTUDIO_PORT"):
        try:
            return int(os.environ["MSTUDIO_PORT"])
        except ValueError:
            return None
    d = os.environ.get("CONTROL_DIR") or (str(data_dir() / "control") if data_dir() else "")
    try:
        return int(Path(d, "current.port").read_text(encoding="utf-8").strip()[:8])
    except (OSError, ValueError):
        return None


def listening(port: int, timeout: float = 0.5) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=timeout):
            return True
    except OSError:
        return False


def find_cli() -> str | None:
    if os.environ.get("MECHSTUDIO_CLI") and Path(os.environ["MECHSTUDIO_CLI"]).exists():
        return os.environ["MECHSTUDIO_CLI"]
    exe = "mechstudio-cli.exe" if os.name == "nt" else "mechstudio-cli"
    root = APP_DIR.parent.parent                       # install folder, or the source checkout
    for p in (root / exe, root / "target" / "release" / exe, root.parent / "release" / exe,
              Path(r"C:\Program Files\Mechatronics Studio") / exe):
        if p.exists():
            return str(p)
    return shutil.which("mechstudio-cli")


def status() -> tuple[bool, str]:
    """(reachable, what we found) for `doctor`."""
    port = current_port()
    if port is None:
        return False, "no running app found (no current.port)"
    if not listening(port):
        return False, f"port {port} is not answering (the app closed?)"
    if not find_cli():
        return False, f"app on port {port}, but mechstudio-cli was not found"
    return True, f"app on 127.0.0.1:{port}"


class Studio:
    """One lazily started `mechstudio-cli mcp --connect` client; restarted when the app restarts."""

    def __init__(self):
        self.client: McpClient | None = None
        self.port: int | None = None

    def _connect(self) -> str | None:
        port = current_port()
        if port is None or not listening(port):
            self.close()
            return NOT_RUNNING
        if self.client is not None and self.port == port and self.client.proc and self.client.proc.poll() is None:
            return None
        self.close()
        cli = find_cli()
        if not cli:
            return "mechstudio-cli was not found next to Mechatronics Studio; reinstall the app."
        try:
            self.client = McpClient("mechstudio-app", cli, ["mcp", "--connect", f"127.0.0.1:{port}"]).start(timeout=20)
            self.port = port
        except Exception as e:
            self.close()
            return f"{NOT_RUNNING} ({type(e).__name__}: {e})"
        return None

    def call(self, tool: str, args: dict) -> dict:
        err = self._connect()
        if err:
            return {"ok": False, "error": err}
        assert self.client is not None
        text, is_error, _ = self.client.call_tool(tool, args, timeout=120)
        try:
            result = json.loads(text)
        except ValueError:
            result = text
        return {"ok": not is_error, "result": result}

    def close(self):
        if self.client is not None:
            try:
                self.client.close()
            except Exception:
                pass
        self.client = None
        self.port = None
