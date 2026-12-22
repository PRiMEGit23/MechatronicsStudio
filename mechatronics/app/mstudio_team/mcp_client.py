"""Minimal MCP client over stdio (JSON-RPC 2.0, one message per line). Standard library only.

Used to talk to the `mechstudio-app` server that Mechatronics Studio hands the agent in `session/new`,
and to any extra MCP servers listed in config.json.
"""
from __future__ import annotations

import json
import os
import queue
import subprocess
import threading
from typing import Any

PROTOCOL_VERSION = "2025-06-18"


class McpError(RuntimeError):
    pass


class McpClient:
    def __init__(self, name: str, command: str, args: list[str] | None = None,
                 env: dict[str, str] | None = None, cwd: str | None = None, log=None):
        self.name = name
        self.command = command
        self.args = args or []
        self.env = env or {}
        self.cwd = cwd
        self.log = log or (lambda *a: None)
        self.proc: subprocess.Popen | None = None
        self._next = 0
        self._pending: dict[int, queue.Queue] = {}
        self._lock = threading.Lock()
        self.tools: list[dict] = []
        self.instructions = ""

    # ------------------------------------------------------------------ lifecycle
    def start(self, timeout: float = 60.0) -> "McpClient":
        env = os.environ.copy()
        env.update(self.env)
        self.proc = subprocess.Popen(
            [self.command, *self.args], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, cwd=self.cwd, env=env, text=True, encoding="utf-8", bufsize=1,
            **({"creationflags": 0x08000000} if os.name == "nt" else {}))
        threading.Thread(target=self._reader, daemon=True).start()
        threading.Thread(target=self._stderr, daemon=True).start()
        res = self.request("initialize", {
            "protocolVersion": PROTOCOL_VERSION, "capabilities": {"roots": {"listChanged": False}},
            "clientInfo": {"name": "sc-eng-team", "version": "0.1.0"}}, timeout=timeout)
        self.instructions = res.get("instructions", "") or ""
        self.notify("notifications/initialized", {})
        self.tools = self.request("tools/list", {}, timeout=timeout).get("tools", [])
        self.log(f"[mcp:{self.name}] {len(self.tools)} tools")
        return self

    def close(self):
        if self.proc and self.proc.poll() is None:
            try:
                self.proc.stdin.close()
                self.proc.terminate()
                self.proc.wait(timeout=5)
            except Exception:
                self.proc.kill()

    # ------------------------------------------------------------------ transport
    def _write(self, msg: dict):
        if not self.proc or self.proc.poll() is not None:
            raise McpError(f"MCP server '{self.name}' is not running")
        with self._lock:
            self.proc.stdin.write(json.dumps(msg) + "\n")
            self.proc.stdin.flush()

    def _reader(self):
        assert self.proc
        for line in self.proc.stdout:
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                self.log(f"[mcp:{self.name}] non-JSON: {line[:200]}")
                continue
            if "method" in msg and "id" in msg:          # server -> client request
                self._answer_server_request(msg)
            elif "id" in msg:                              # response
                q = self._pending.pop(msg["id"], None)
                if q:
                    q.put(msg)
            # notifications (progress, logging) are ignored
        for q in list(self._pending.values()):
            q.put({"error": {"code": -1, "message": f"MCP server '{self.name}' exited"}})

    def _stderr(self):
        assert self.proc
        for line in self.proc.stderr:
            self.log(f"[mcp:{self.name}:stderr] {line.rstrip()}")

    def _answer_server_request(self, msg: dict):
        if msg["method"] == "roots/list":
            self._write({"jsonrpc": "2.0", "id": msg["id"], "result": {"roots": []}})
        elif msg["method"] == "ping":
            self._write({"jsonrpc": "2.0", "id": msg["id"], "result": {}})
        else:
            self._write({"jsonrpc": "2.0", "id": msg["id"],
                         "error": {"code": -32601, "message": "not supported by sc-eng-team"}})

    def notify(self, method: str, params: dict):
        self._write({"jsonrpc": "2.0", "method": method, "params": params})

    def request(self, method: str, params: dict, timeout: float = 600.0) -> dict:
        with self._lock:
            self._next += 1
            rid = self._next
        q: queue.Queue = queue.Queue()
        self._pending[rid] = q
        self._write({"jsonrpc": "2.0", "id": rid, "method": method, "params": params})
        try:
            msg = q.get(timeout=timeout)
        except queue.Empty:
            self._pending.pop(rid, None)
            raise McpError(f"{self.name}.{method} timed out after {timeout:.0f}s")
        if "error" in msg:
            raise McpError(f"{self.name}.{method}: {msg['error'].get('message')}")
        return msg.get("result", {})

    # ------------------------------------------------------------------ tools
    def call_tool(self, name: str, arguments: dict, timeout: float = 900.0) -> tuple[str, bool, list[dict]]:
        """Returns (text, is_error, images[{mimeType,data}])."""
        try:
            res = self.request("tools/call", {"name": name, "arguments": arguments}, timeout=timeout)
        except McpError as e:
            return str(e), True, []
        texts, images = [], []
        for block in res.get("content", []) or []:
            if block.get("type") == "text":
                texts.append(block.get("text", ""))
            elif block.get("type") == "image":
                images.append({"mimeType": block.get("mimeType", "image/png"), "data": block.get("data", "")})
                texts.append("[image returned]")
        if not texts and "structuredContent" in res:
            texts.append(json.dumps(res["structuredContent"]))
        return "\n".join(texts), bool(res.get("isError")), images


def from_acp_server(entry: dict, log=None) -> McpClient:
    """Build a client from an ACP `mcpServers` entry ({name, command, args, env:[{name,value}]})."""
    env = {e["name"]: e["value"] for e in entry.get("env", []) if "name" in e}
    return McpClient(entry.get("name", "mechstudio-app"), entry["command"], entry.get("args", []), env, log=log)
