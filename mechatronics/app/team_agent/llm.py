"""OpenAI-compatible chat client (llama-server, Ollama, LM Studio, vLLM, cloud). Standard library only.

Handles native `tool_calls` and the text fallbacks local models sometimes emit instead
(Qwen/Hermes `<tool_call>{...}</tool_call>`, fenced JSON with name/arguments).
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
import uuid

_TC = re.compile(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", re.S)
_THINK = re.compile(r"<think>(.*?)</think>", re.S)


class LLMError(RuntimeError):
    pass


class LLM:
    def __init__(self, base_url: str, model: str, api_key: str = "", temperature: float = 0.3,
                 max_tokens: int = 4096, timeout: float = 900.0, extra: dict | None = None):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout = timeout
        self.extra = extra or {}

    def chat(self, messages: list[dict], tools: list[dict] | None = None) -> dict:
        body = {"model": self.model, "messages": messages, "temperature": self.temperature,
                "max_tokens": self.max_tokens, **self.extra}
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
