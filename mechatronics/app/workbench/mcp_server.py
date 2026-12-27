"""Expose the engineering workbench as a stdio MCP server (standard library only).

For external MCP clients (Claude Code, OpenCode, Cursor …) that drive Mechatronics Studio through
`mstudio-cli mcp` and want the same FEA / SPICE / KiCad / PlatformIO / URDF tools:

    {"mcpServers": {"mstudio-workbench": {"command": "python", "args": ["-m", "workbench.mcp_server",
                                      "--project", "/path/to/project"]}}}

Paths in tool arguments are relative to --project (default: current folder).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .registry import build_workbench_tools


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", default=".", help="project folder that tool paths are relative to")
    a = ap.parse_args(argv)
    for stream in (sys.stdin, sys.stdout):   # JSON lines are UTF-8, whatever Windows' code page is
        stream.reconfigure(encoding="utf-8", errors="replace")
    root = Path(a.project).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    tools = {t.name: t for t in build_workbench_tools(lambda: root)}

    def send(m):
        sys.stdout.write(json.dumps(m) + "\n")
        sys.stdout.flush()

    for line in sys.stdin:
        if not line.strip():
            continue
        msg = json.loads(line)
        mid, method, p = msg.get("id"), msg.get("method"), msg.get("params", {}) or {}
        if mid is None:
            continue  # notifications
        if method == "initialize":
            send({"jsonrpc": "2.0", "id": mid, "result": {
                "protocolVersion": p.get("protocolVersion", "2025-06-18"),
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "mstudio-workbench", "version": "0.1.0"},
                "instructions": f"Engineering workbench. Paths are relative to {root}. Export parts from "
                                "Mechatronics Studio into that folder first (STEP for FEA, STL for CFD, URDF for ROS 2)."}})
        elif method == "tools/list":
            send({"jsonrpc": "2.0", "id": mid, "result": {"tools": [
                {"name": t.name, "description": t.description, "inputSchema": t.parameters} for t in tools.values()]}})
        elif method == "tools/call":
            t = tools.get(p.get("name"))
            if not t:
                send({"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": f"unknown tool {p.get('name')}"}})
                continue
            try:
                out = t.fn(**(p.get("arguments") or {}))
                err = isinstance(out, dict) and out.get("ok") is False
            except Exception as e:
                out, err = {"ok": False, "error": f"{type(e).__name__}: {e}"}, True
            send({"jsonrpc": "2.0", "id": mid, "result": {
                "content": [{"type": "text", "text": json.dumps(out, default=str)}], "isError": err}})
        elif method == "ping":
            send({"jsonrpc": "2.0", "id": mid, "result": {}})
        else:
            send({"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"method not found: {method}"}})


if __name__ == "__main__":
    main()
