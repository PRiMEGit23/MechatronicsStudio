"""The team's one model connection: an OpenAI-compatible chat client (LM Studio by default,
OpenRouter, llama-server, Ollama, vLLM). Standard library only.

`from_config(cfg)` picks the model: the configured one when the server has it loaded, otherwise
the model LM Studio already has loaded, so the team never makes LM Studio load a second model.

Handles native `tool_calls` and the text fallbacks local models sometimes emit instead
(Qwen/Hermes `<tool_call>{...}</tool_call>`, fenced JSON with name/arguments).
"""
from __future__ import annotations

import http.client
import json
import re
import socket
import sys
import threading
import urllib.error
import urllib.request
import uuid
from typing import Callable

_TC = re.compile(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", re.S)
_THINK = re.compile(r"<think>(.*?)</think>", re.S)


class LLMError(RuntimeError):
    pass


class LLM:
    """`model` may be empty: it is then resolved on the first chat (see `resolve_model`)."""

    def __init__(self, base_url: str, model: str, api_key: str = "", temperature: float = 0.3,
                 max_tokens: int = 4096, timeout: float = 900.0, extra: dict | None = None, top_p: float | None = None):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout = timeout
        self.extra = extra or {}
        self.top_p = top_p

    def chat(self, messages: list[dict], tools: list[dict] | None = None, again: bool = False, think: int | None = None,
             max_tokens: int = 0, form: dict | None = None, on_thought: Callable[[str], None] | None = None, stop: Callable[[], bool] | None = None) -> dict:
        """One reply, streamed.

        `think`: None leaves thinking to the model; 0 switches it off; a number lets it think for that many
        tokens, then stops it and has it answer from its own notes (no server setting does this reliably).
        `again`: the last reply was empty or cut off, so no thinking and room for twice the length.
        `form`: a JSON schema that the reply must follow, enforced by the server; without tools and without thinking.
        `on_thought` gets the thoughts as they come; `stop` ends the reply early when it returns True."""
        if not self.model:
            self.model = resolve_model(self.base_url, "", self.api_key)
        limit = max_tokens or self.max_tokens
        if again:
            think, limit = 0, limit * 2
        if form:
            return self._without_thinking(messages, None, limit, on_thought, stop, {"response_format": {
                "type": "json_schema", "json_schema": {"name": "reply", "strict": True, "schema": form}}})
        if think == 0:
            return self._without_thinking(messages, tools, limit, on_thought, stop)
        r = self._send(messages, tools, {"max_tokens": limit + (think or 0)}, think or 0, on_thought, stop)
        if r["finish_reason"] != "thought enough":
            return r
        notes, spent = r["reasoning"], r["usage"]
        if _TAGGED.search(self.model):           # the model goes on from its own notes
            r = self._send([*messages, {"role": "assistant", "content": f"<think>\n{notes.strip()}\n</think>\n\n"}],
                           tools, {"max_tokens": limit}, 0, None, stop)
        else:
            r = self._without_thinking(messages, tools, limit, None, stop)
        r["reasoning"] = notes
        u, detail = r["usage"], r["usage"].get("completion_tokens_details") or {}
        used = spent["completion_tokens"]
        r["usage"] = {**u, "completion_tokens": (u.get("completion_tokens") or 0) + used,
                      "completion_tokens_details": {**detail, "reasoning_tokens": (detail.get("reasoning_tokens") or 0) + used}}
        return r

    def _without_thinking(self, messages, tools, limit, on_thought, stop, more: dict | None = None) -> dict:
        """Servers differ in what switches thinking off, and take settings without a word that do nothing. So look at
        what came back: when the model thought all the same, the next call uses the next way."""
        key = (self.base_url, self.model)
        way = _off_way.get(key, "effort")
        if way == "empty" and not _TAGGED.search(self.model):
            way = "none"
        extra = {"max_tokens": limit, **(more or {})}
        if way == "effort":
            extra["reasoning_effort"] = "none"
        elif way == "empty":
            messages = [*messages, {"role": "assistant", "content": "<think>\n\n</think>\n\n"}]
        r = self._send(messages, tools, extra, 0, on_thought, stop)
        if r["reasoning"].strip() and way != "none":
            _off_way[key] = "empty" if way == "effort" else "none"
        return r

    def _send(self, messages, tools, extra: dict, cap: int, on_thought, stop) -> dict:
        body = {"model": self.model, "messages": messages, "temperature": self.temperature,
                **({"top_p": self.top_p} if self.top_p else {}), "stream": True,
                "stream_options": {"include_usage": True}, **self.extra, **extra}
        if tools:
            body["tools"] = tools
            body["tool_choice"] = "auto"
        plain = (self.base_url, self.model, "plain")
        if plain in _off_way:                    # this server refused streaming
            body.pop("stream"), body.pop("stream_options")
        while True:
            req = urllib.request.Request(f"{real_url(self.base_url)}/chat/completions", data=json.dumps(body).encode(),
                                         headers={"Content-Type": "application/json",
                                                  **({"Authorization": f"Bearer {self.api_key}"} if self.api_key else {})})
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as r:
                    if "event-stream" in (r.headers.get("Content-Type") or ""):
                        msg, finish, usage = _read_stream(r, cap, on_thought, stop)
                    else:
                        data = json.loads(r.read())
                        choice = (data.get("choices") or [{}])[0]
                        msg, finish, usage = choice.get("message") or {}, choice.get("finish_reason"), data.get("usage") or {}
                break
            except urllib.error.HTTPError as e:
                text = e.read()[:500].decode(errors="replace")
                if e.code in (400, 422) and "reasoning_effort" in extra and body.pop("reasoning_effort", None):
                    _off_way[(self.base_url, self.model)] = "empty"      # a model that cannot switch thinking off this way
                    continue
                if e.code in (400, 422) and "stream" in text.lower() and body.pop("stream", None):
                    body.pop("stream_options", None)
                    _off_way[plain] = "yes"
                    continue
                raise LLMError(f"LLM HTTP {e.code}: {text}") from e
            except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException) as e:
                raise LLMError(f"cannot reach LLM at {self.base_url}: {e}") from e
        content = msg.get("content") or ""
        reasoning = msg.get("reasoning_content") or msg.get("reasoning") or ""
        m = _THINK.search(content)
        if m:
            reasoning = (reasoning + "\n" + m.group(1)).strip()
            content = _THINK.sub("", content).strip()
        calls = []
        for tc in msg.get("tool_calls") or []:
            fn = tc.get("function", {})
            calls.append({"id": tc.get("id") or f"call_{uuid.uuid4().hex[:8]}", "name": fn.get("name", ""),
                          "arguments": _parse_args(fn.get("arguments"))})
        if not calls and tools:
            calls, content = _fallback_calls(content)
        return {"content": content, "reasoning": reasoning, "tool_calls": calls, "finish_reason": finish, "usage": usage}


# How to switch thinking off, by server and model, as found out from the replies: "effort" (reasoning_effort "none", the
# way LM Studio follows), "empty" (an empty <think> block to go on from), "none" (nothing works).
_off_way: dict[tuple, str] = {}
_TAGGED = re.compile(r"qwen|qwq|deepseek|glm|bonsai", re.I)      # models that think between <think> tags


def _read_stream(r, cap: int, on_thought, stop) -> tuple[dict, str | None, dict]:
    """The message, finish reason and usage of a streamed reply. Ends it after `cap` thinking tokens
    ("thought enough") or when `stop` says so ("stopped"): closing the connection stops the model."""
    text, thought, shown, tokens = [], [], 0, 0
    calls: dict[int, dict] = {}
    finish, usage = None, {}
    for raw in r:
        line = raw.decode("utf-8", "replace").strip()
        if not line.startswith("data:") or line.endswith("[DONE]"):
            continue
        try:
            d = json.loads(line[5:])
        except json.JSONDecodeError:
            continue
        if d.get("error"):
            e = d["error"]
            raise LLMError(f"LLM: {e.get('message') if isinstance(e, dict) else e}")
        usage = d.get("usage") or usage
        choice = (d.get("choices") or [{}])[0]
        delta = choice.get("delta") or {}
        finish = choice.get("finish_reason") or finish
        text.append(delta.get("content") or "")
        for tc in delta.get("tool_calls") or []:
            c = calls.setdefault(tc.get("index", len(calls)), {"id": "", "function": {"name": "", "arguments": ""}})
            c["id"] = tc.get("id") or c["id"]
            for k in ("name", "arguments"):
                c["function"][k] += (tc.get("function") or {}).get(k) or ""
        piece = delta.get("reasoning_content") or delta.get("reasoning") or ""
        if piece:
            thought.append(piece)
            tokens += 1
            if on_thought and (piece.endswith("\n") or tokens - shown >= 40):
                on_thought("".join(thought[shown:]))
                shown = tokens
        if stop and stop():
            finish = "stopped"
        elif cap and tokens >= cap and not calls and not "".join(text).strip():
            finish = "thought enough"
        else:
            continue
        usage = {"completion_tokens": tokens, "completion_tokens_details": {"reasoning_tokens": tokens}}
        break
    if on_thought and shown < tokens:
        on_thought("".join(thought[shown:]))
    return ({"content": "".join(text), "reasoning_content": "".join(thought),
             "tool_calls": [calls[i] for i in sorted(calls)] if finish not in ("stopped", "length") else []}, finish, usage)


_ipv4: dict[str, bool] = {}


def real_url(url: str) -> str:
    """`localhost` as 127.0.0.1 where the server listens there: Windows tries IPv6 first and loses two
    seconds on every request."""
    m = re.match(r"(https?://)localhost(:\d+)?(?=/|$)", url)
    if not m:
        return url
    if url not in _ipv4:
        port = int((m.group(2) or (":443" if m.group(1) == "https://" else ":80"))[1:])
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.5).close()
            _ipv4[url] = True
        except OSError:
            return url                           # not there, or not yet: ask again next time
    return m.group(1) + "127.0.0.1" + (m.group(2) or "") + url[m.end():]


def _parse_args(a) -> dict:
    if isinstance(a, dict):
        return a
    if not a:
        return {}
    try:
        v = json.loads(a)
        return v if isinstance(v, dict) else {"value": v}
    except json.JSONDecodeError:
        return {"_raw": a}


def _fallback_calls(content: str) -> tuple[list[dict], str]:
    calls = []
    for m in _TC.finditer(content):
        try:
            d = json.loads(m.group(1))
            calls.append({"id": f"call_{uuid.uuid4().hex[:8]}", "name": d.get("name", ""),
                          "arguments": _parse_args(d.get("arguments", d.get("parameters", {})))})
        except json.JSONDecodeError:
            continue
    if calls:
        return calls, _TC.sub("", content).strip()
    return [], content


def assistant_message(resp: dict) -> dict:
    """Turn a chat() result back into an OpenAI-format assistant message for the history."""
    msg = {"role": "assistant", "content": resp["content"] or None}
    if resp["tool_calls"]:
        msg["tool_calls"] = [{"id": c["id"], "type": "function",
                              "function": {"name": c["name"], "arguments": json.dumps(c["arguments"])}}
                             for c in resp["tool_calls"]]
    return msg


# ---------------------------------------------------------------------------- model choice
_resolved: dict[tuple[str, str], str] = {}
_lock = threading.Lock()


def _get_json(url: str, api_key: str = "", timeout: float = 4.0):
    req = urllib.request.Request(real_url(url))
    if api_key:
        req.add_header("Authorization", f"Bearer {api_key}")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def list_models(base_url: str, api_key: str = "", timeout: float = 4.0) -> list[dict]:
    """[{id, type, loaded, tool_use}] from LM Studio's own list (loaded state known) or the
    standard GET /models (loaded/tool_use None = unknown). Empty when the server is not reachable."""
    base = base_url.rstrip("/")
    root = base[:-3] if base.endswith("/v1") else base
    try:
        data = _get_json(root + "/api/v0/models", api_key, timeout)
        out = []
        for m in data.get("data", []) or []:
            if m.get("id") and m.get("type") in ("llm", "vlm"):
                caps = m.get("capabilities")
                out.append({"id": m["id"], "type": m.get("type"), "loaded": m.get("state") == "loaded",
                            "tool_use": ("tool_use" in caps) if isinstance(caps, list) else None,
                            "context": m.get("loaded_context_length") or m.get("max_context_length")})
        if out:
            return out
    except Exception:
        pass
    try:
        data = _get_json(base + "/models", api_key, timeout)
    except Exception:
        return []
    out = []
    for m in data.get("data", []) or data.get("models", []) or []:
        mid = m.get("id") or m.get("name") or m.get("model")
        if mid and "embed" not in mid.lower():
            out.append({"id": mid, "type": "llm", "loaded": None, "tool_use": None, "context": None})
    return out


def pick_model(configured: str, models: list[dict]) -> str:
    """The configured model if it is loaded (or the server can't say); otherwise a loaded one."""
    loaded = [m["id"] for m in models if m.get("loaded")]
    known = any(m.get("loaded") is not None for m in models)
    if configured:
        if not known or configured in loaded or configured.lower() in (x.lower() for x in loaded):
            return configured
        if loaded:
            return loaded[0]
        return configured            # nothing loaded: LM Studio loads this one (the only one)
    if loaded:
        return loaded[0]
    if models and not known:
        return models[0]["id"]
    return ""


def resolve_model(base_url: str, configured: str, api_key: str = "") -> str:
    key = (base_url, configured)
    with _lock:
        if key in _resolved:
            return _resolved[key]
    model = pick_model(configured, list_models(base_url, api_key))
    if not model:
        raise LLMError(f"no model is loaded at {base_url}. Load one in LM Studio, "
                       "or set [llm] model in team.toml.")
    if configured and model != configured:
        print(f"mstudio_team: '{configured}' is not loaded; using the loaded model '{model}'", file=sys.stderr)
    with _lock:
        _resolved[key] = model
    return model


def forget_models() -> None:
    with _lock:
        _resolved.clear()


def from_config(cfg: dict, model: str = "") -> LLM:
    c = cfg["llm"]
    return LLM(c["base_url"], resolve_model(c["base_url"], model or c.get("model", ""), c.get("api_key", "")),
               c.get("api_key", ""), c.get("temperature", 0.3), c.get("max_tokens", 4096),
               c.get("timeout_s", 900), c.get("extra", {}), c.get("top_p"))
