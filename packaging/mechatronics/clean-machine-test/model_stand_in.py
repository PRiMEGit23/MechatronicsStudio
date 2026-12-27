"""A stand-in for LM Studio's server on port 1234, for the clean-machine test only.

It lists one loaded model and answers a chat with a call to the first tool offered, then, once that
tool has answered, with a sentence full of symbols (Windows' old code pages have none of them), so the
doctor's checks can be run where no model fits. It shows that the app talks to such a server; it
says nothing about a real model.
"""
import json
from http.server import BaseHTTPRequestHandler, HTTPServer

MODEL = "stand-in-model"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, body, kind="application/json"):
        data = body.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.reply(json.dumps({"data": [{"id": MODEL, "type": "llm", "state": "loaded",
                                          "capabilities": ["tool_use"], "loaded_context_length": 8192}]}))

    def do_POST(self):
        asked = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        tools = asked.get("tools") or []
        if any(m.get("role") == "tool" for m in asked.get("messages") or []):
            tools = []
        message = {"role": "assistant", "content": None if tools else "10 k\u03a9 \u2192 3.3 V is fine \u26a0\ufe0f",
                   "reasoning_content": "pull-up \u2192 10 k\u03a9"}
        if tools:
            message["tool_calls"] = [{"index": 0, "id": "call_1", "type": "function", "function": {
                "name": tools[0]["function"]["name"], "arguments": json.dumps({"name": "heatsink"})}}]
        usage = {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}
        finish = "tool_calls" if tools else "stop"
        if asked.get("stream"):
            chunk = {"id": "1", "object": "chat.completion.chunk", "model": MODEL,
                     "choices": [{"index": 0, "delta": message, "finish_reason": finish}], "usage": usage}
            self.reply(f"data: {json.dumps(chunk)}\n\ndata: [DONE]\n\n", "text/event-stream")
        else:
            self.reply(json.dumps({"id": "1", "object": "chat.completion", "model": MODEL, "usage": usage,
                                   "choices": [{"index": 0, "message": message, "finish_reason": finish}]}))


HTTPServer(("127.0.0.1", 1234), Handler).serve_forever()
