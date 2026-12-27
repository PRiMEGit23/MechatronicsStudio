"""The team's one model connection: an OpenAI-compatible chat client (LM Studio by default,
OpenRouter, llama-server, Ollama, vLLM). Standard library only.

`from_config(cfg)` picks the model: the configured one when the server has it loaded, otherwise
the model LM Studio already has loaded, so the team never makes LM Studio load a second model.

Handles native `tool_calls` and the text fallbacks local models sometimes emit instead
(Qwen/Hermes `<tool_call>{...}</tool_call>`, fenced JSON with name/arguments).
"""
from __future__ import annotations

import json
import re
import sys
import threading
import urllib.error
import urllib.request
import uuid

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

    def chat(self, messages: list[dict], tools: list[dict] | None = None, again: bool = False) -> dict:
        """One reply. `again`: the last one was empty or cut off, so answer without thinking first (where
        the server can switch that off) and with room for twice the length."""
        if not self.model:
            self.model = resolve_model(self.base_url, "", self.api_key)
        body = {"model": self.model, "messages": messages, "temperature": self.temperature,
                "max_tokens": self.max_tokens, **({"top_p": self.top_p} if self.top_p else {}), **self.extra}
        if again:
            body.update(reasoning_effort="none", max_tokens=self.max_tokens * 2)
        if tools:
            body["tools"] = tools
            body["tool_choice"] = "auto"
        req = urllib.request.Request(f"{self.base_url}/chat/completions", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json",
                                              **({"Authorization": f"Bearer {self.api_key}"} if self.api_key else {})})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                data = json.loads(r.read())
        except urllib.error.HTTPError as e:
            if again and e.code in (400, 422):       # a model that cannot switch thinking off
                return self.chat(messages, tools)
            raise LLMError(f"LLM HTTP {e.code}: {e.read()[:500].decode(errors='replace')}") from e
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            raise LLMError(f"cannot reach LLM at {self.base_url}: {e}") from e
        choice = (data.get("choices") or [{}])[0]
        msg = choice.get("message", {}) or {}
        content = msg.get("content") or ""
        reasoning = msg.get("reasoning_content") or ""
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
        return {"content": content, "reasoning": reasoning, "tool_calls": calls,
                "finish_reason": choice.get("finish_reason"), "usage": data.get("usage", {})}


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
    req = urllib.request.Request(url)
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
