"""Agent Client Protocol (ACP) server on stdin/stdout, so Mechatronics Studio's chat panel can run the team.

Transport only: the team (roster, routing, prompts, memory) is `mstudio_team.core`, the model
connection is `mstudio_team.llm`; LM Studio's chat reaches the same core through
`mstudio_team.mcp_server`.

Mechatronics Studio: Preferences → AI → Agents → Add agent… → Custom command →  mstudio-agent
(or: python -m team_agent). Mechatronics Studio passes its `mstudio-app` MCP server in session/new; the
team drives the open design through it, and every delegation/tool call shows as a card in the panel.
"""
from __future__ import annotations

import json
import os
import queue
import sys
import threading
import traceback
import uuid
from pathlib import Path

from mstudio_team.config import load_config, save_llm_setting
from mstudio_team.core import Blackboard, Cancelled, CadBridge, Roster, Team, TeamRuntime
from mstudio_team.llm import LLMError
from mstudio_team.llm import list_models as llm_models
from mstudio_team.llm import pick_model
from mstudio_team.mcp_client import McpClient, from_acp_server

ROOT = Path(__file__).resolve().parent.parent
_out_lock = threading.Lock()


def log(*a):
    print(*a, file=sys.stderr, flush=True)
    try:
        d = Path.home() / ".mstudio-team"
        d.mkdir(exist_ok=True)
        with (d / "agent.log").open("a", encoding="utf-8") as f:
            f.write(" ".join(str(x) for x in a) + "\n")
    except OSError:
        pass


def use_utf8():
    """The app speaks UTF-8; Windows gives a program's pipes an old code page that has no "→"."""
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def send(msg: dict):
    with _out_lock:
        sys.stdout.write(json.dumps(msg, ensure_ascii=False) + "\n")
        sys.stdout.flush()


class Session:
    def __init__(self, server: "AcpServer", sid: str, cfg: dict, mcp_entries: list[dict], cwd: str):
        self.server, self.id, self.cfg = server, sid, cfg
        self.cancel = threading.Event()
        self.mode = "auto"
        self.clients: list[McpClient] = []
        cad = None
        entries = list(mcp_entries or [])
        if not entries and cfg.get("mstudio_fallback"):
            fb = cfg["mstudio_fallback"]
            entries = [{"name": "mstudio", "command": fb["command"], "args": fb.get("args", []), "env": []}]
        for e in entries:
            try:
                c = from_acp_server(e, log=log).start()
                self.clients.append(c)
                if cad is None and any(t["name"] in ("batch", "call_command") for t in c.tools):
                    cad = CadBridge(c)
            except Exception as ex:
                log(f"MCP server {e.get('name')} failed: {ex}")
        roster = Roster(ROOT / cfg.get("agents_dir", "agents"))
        board = Blackboard(Path(os.path.expanduser(cfg["workspace"])))
        rules_file = ROOT / "config" / "shared_rules.md"
        self.rt = TeamRuntime(roster, board, cfg, self, cad,
                              rules_file.read_text(encoding="utf-8") if rules_file.exists() else "")
        # The same advice path LM Studio's ask_team uses, shown as cards in this panel.
        team = Team(cfg, cad=cad, events=self, roster=roster)
        self.rt.consult_fn = lambda question, context="": team.ask_team(question, context)
        self.cad_ok = cad is not None

    # ----------------------------------------------------------- Events protocol (used by runtime)
    def _update(self, u: dict):
        send({"jsonrpc": "2.0", "method": "session/update", "params": {"sessionId": self.id, "update": u}})

    def usage(self, u: dict):
        """The chief's last request size, for the context meter under the prompt box."""
        prompt = u.get("prompt_tokens") or u.get("input_tokens")
        if prompt is None:
            return
        upd = {"sessionUpdate": "usage_update", "used": int(prompt)}
        if u.get("completion_tokens") is not None:
            upd["outputTokens"] = int(u["completion_tokens"])
        window = self.cfg["llm"].get("context_window")
        if window:
            upd["size"] = int(window)
        self._update(upd)

    def message(self, text: str):
        self._update({"sessionUpdate": "agent_message_chunk", "content": {"type": "text", "text": text}})

    def thought(self, text: str):
        self._update({"sessionUpdate": "agent_thought_chunk", "content": {"type": "text", "text": text}})

    def plan(self, entries: list[dict]):
        self._update({"sessionUpdate": "plan", "entries": [dict(e) for e in entries]})

    def tool_start(self, call_id, title, kind, raw=None):
        u = {"sessionUpdate": "tool_call", "toolCallId": call_id, "title": title,
             "kind": kind if kind in ("read", "edit", "delete", "move", "search", "execute", "think", "fetch") else "other",
             "status": "in_progress"}
        if raw is not None:
            u["rawInput"] = raw
        self._update(u)

    def tool_end(self, call_id, ok, text):
        self._update({"sessionUpdate": "tool_call_update", "toolCallId": call_id,
                      "status": "completed" if ok else "failed",
                      "content": [{"type": "content", "content": {"type": "text", "text": text}}]})

    def ask_permission(self, call_id, title) -> str:
        res = self.server.request("session/request_permission", {
            "sessionId": self.id,
            "toolCall": {"toolCallId": call_id, "title": title, "kind": "execute"},
            "options": [{"optionId": "allow", "name": "Allow", "kind": "allow_once"},
                        {"optionId": "always", "name": "Always allow", "kind": "allow_always"},
                        {"optionId": "deny", "name": "Deny", "kind": "reject_once"}]}, cancel=self.cancel)
        if not res or res.get("outcome", {}).get("outcome") == "cancelled":
            return "deny"
        return res.get("outcome", {}).get("optionId", "deny")

    def cancelled(self) -> bool:
        return self.cancel.is_set()

    # ----------------------------------------------------------- prompt
    def prompt(self, blocks: list[dict]) -> str:
        self.cancel.clear()
        texts, images = [], []
        for b in blocks:
            t = b.get("type")
            if t == "text":
                texts.append(b.get("text", ""))
            elif t == "image":
                images.append({"mimeType": b.get("mimeType", "image/png"), "data": b.get("data", "")})
            elif t == "resource":
                r = b.get("resource", {})
                texts.append(f"\n[attached {r.get('uri', '')}]\n{r.get('text', '')}")
            elif t == "resource_link":
                texts.append(f"\n[file: {b.get('uri') or b.get('name')}]")
        text = "\n".join(texts).strip()
        if not self.cad_ok:
            text += "\n\n(System: no Mechatronics Studio MCP tools are connected in this session.)"
        if self.mode == "step":
            text += "\n\n(System: STEP mode — pause after each pipeline stage and ask the user to continue.)"
        try:
            self.rt.user_turn(text, images)
            return "end_turn"
        except Cancelled:
            return "cancelled"
        except LLMError as e:
            self.message(f"\n⚠️ Model error: {e}\nIs LM Studio running at {self.cfg['llm']['base_url']} with a model "
                         "loaded? Check with: python -m mstudio_team doctor")
            return "end_turn"
        except Exception as e:
            log(traceback.format_exc())
            self.message(f"\n⚠️ Internal error: {type(e).__name__}: {e} (details in ~/.mstudio-team/agent.log)")
            return "end_turn"

    def close(self):
        for c in self.clients:
            c.close()


def list_models(cfg: dict) -> list[dict]:
    """The models the model server offers, loaded ones first (from the shared client)."""
    ms = llm_models(cfg["llm"]["base_url"], cfg["llm"].get("api_key", ""), timeout=3)
    ms.sort(key=lambda m: not m.get("loaded"))
    return [{"modelId": m["id"], "name": m["id"] + (" (loaded)" if m.get("loaded") else ""),
             "description": ""} for m in ms][:60]


def current_model(cfg: dict) -> str:
    ms = llm_models(cfg["llm"]["base_url"], cfg["llm"].get("api_key", ""), timeout=3)
    return pick_model(cfg["llm"].get("model", ""), ms) or cfg["llm"].get("model", "") or "(no model loaded)"


def save_model(model: str) -> None:
    """Keep the chosen model for next time (team.toml)."""
    try:
        save_llm_setting("model", model)
    except Exception as e:
        log("could not save the model choice:", e)


class AcpServer:
    def __init__(self):
        self.cfg = load_config()
        self.sessions: dict[str, Session] = {}
        self._pending: dict = {}
        self._next = 1000

    def request(self, method: str, params: dict, cancel: threading.Event | None = None, timeout=600):
        self._next += 1
        rid = self._next
        q: queue.Queue = queue.Queue()
        self._pending[rid] = q
        send({"jsonrpc": "2.0", "id": rid, "method": method, "params": params})
        waited = 0.0
        while waited < timeout:
            try:
                msg = q.get(timeout=0.5)
                return msg.get("result")
            except queue.Empty:
                waited += 0.5
                if cancel is not None and cancel.is_set():
                    return None
        return None

    def reply(self, rid, result=None, error=None):
        m = {"jsonrpc": "2.0", "id": rid}
        if error:
            m["error"] = error
        else:
            m["result"] = result if result is not None else {}
        send(m)

    def handle(self, msg: dict):
        method, rid, p = msg.get("method"), msg.get("id"), msg.get("params", {}) or {}
        if method is None and rid is not None:          # response to our request
            q = self._pending.pop(rid, None)
            if q:
                q.put(msg)
            return
        try:
            if method == "initialize":
                self.reply(rid, {"protocolVersion": 1,
                                 "agentInfo": {"name": "mstudio-agent", "title": "Engineering Team (Mech · Elec · Comms)",
                                               "version": "0.1.0"},
                                 "agentCapabilities": {"loadSession": False,
                                                       "promptCapabilities": {"image": True, "embeddedContext": True}},
                                 "authMethods": []})
            elif method == "session/new":
                try:  # the Mechatronics plugin's engine: start it with the Assistant if it isn't running
                    from .bridge import ensure_engine
                    ensure_engine(self.cfg, parent=os.getppid())  # the app: the engine ends with it
                except Exception as e:
                    log("engine start skipped:", e)
                sid = f"team-{uuid.uuid4().hex[:10]}"
                self.sessions[sid] = Session(self, sid, self.cfg, p.get("mcpServers", []), p.get("cwd", ""))
                models = list_models(self.cfg)
                cur = current_model(self.cfg)
                if cur not in [m["modelId"] for m in models]:
                    models.insert(0, {"modelId": cur, "name": cur})
                self.reply(rid, {"sessionId": sid,
                                 "models": {"currentModelId": cur, "availableModels": models},
                                 "modes": {"currentModeId": "auto", "availableModes": [
                    {"id": "auto", "name": "Team: run all stages", "description": "After the spec is locked, run stages 1-7"},
                    {"id": "step", "name": "Team: pause each stage", "description": "Stop for review after every stage"}]}})
            elif method == "session/set_model":
                model = str(p.get("modelId") or "").strip()
                if not model:
                    self.reply(rid, error={"code": -32602, "message": "no modelId"})
                    return
                self.cfg["llm"]["model"] = model          # every session shares this config
                from mstudio_team.llm import forget_models
                forget_models()
                save_model(model)
                self.reply(rid, {})
                s = self.sessions.get(p.get("sessionId"))
                if s:
                    s._update({"sessionUpdate": "current_model_update", "currentModelId": model})
            elif method == "session/set_mode":
                s = self.sessions.get(p.get("sessionId"))
                if s:
                    s.mode = p.get("modeId", "auto")
                    if s.rt.board.name:
                        s.rt.board.state["mode"] = s.mode
                self.reply(rid, {})
            elif method == "session/prompt":
                s = self.sessions.get(p.get("sessionId"))
                if not s:
                    self.reply(rid, error={"code": -32602, "message": "unknown session"})
                    return

                def work():
                    reason = "end_turn"
                    try:
                        reason = s.prompt(p.get("prompt", []))
                    except Exception:
                        log(traceback.format_exc())
                    finally:          # without an answer the app would show "thinking" for ever
                        self.reply(rid, {"stopReason": reason})
                threading.Thread(target=work, daemon=True).start()
            elif method == "session/cancel":
                s = self.sessions.get(p.get("sessionId"))
                if s:
                    s.cancel.set()
            elif rid is not None:
                self.reply(rid, error={"code": -32601, "message": f"method not found: {method}"})
        except Exception as e:
            log(traceback.format_exc())
            if rid is not None:
                self.reply(rid, error={"code": -32603, "message": f"{type(e).__name__}: {e}"})

    def serve(self):
        use_utf8()
        log(f"team ACP server started; LLM {self.cfg['llm']['base_url']} model {self.cfg['llm']['model'] or '(loaded model)'}")
        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                log(f"bad JSON from client: {line[:200]}")
                continue
            self.handle(msg)
        for s in self.sessions.values():
            s.close()


def main():
    sys.path.insert(0, str(ROOT))
    args = sys.argv[1:]
    if args:  # command-line tools (doctor, studio, calc …); no arguments = ACP agent for Mechatronics Studio
        from .cli import main as cli_main
        sys.exit(cli_main(args))
    AcpServer().serve()


if __name__ == "__main__":
    main()
