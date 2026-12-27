"""One turn with the AI team, spoken as the app's chat speaks it (ACP on stdin/stdout).

python chat_check.py <folder with agent_main.py> [question] [seconds]
Ends with 0 when the answer comes back whole, symbols included, and the turn ends.
"""
import json
import os
import subprocess
import sys
import threading

app = sys.argv[1]
question = sys.argv[2] if len(sys.argv) > 2 else "Is 10 k\u03a9 \u2192 3.3 V fine as a pull-up?"
limit = float(sys.argv[3]) if len(sys.argv) > 3 else 60
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
agent = subprocess.Popen([sys.executable, os.path.join(app, "agent_main.py")], cwd=app, stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
timer = threading.Timer(limit, agent.kill)
timer.start()


def say(rid, method, params):
    line = json.dumps({"jsonrpc": "2.0", "id": rid, "method": method, "params": params}, ensure_ascii=False)
    agent.stdin.write(line.encode("utf-8") + b"\n")
    agent.stdin.flush()


said, thought, tools, ended = "", "", [], False
say(1, "initialize", {"protocolVersion": 1})
say(2, "session/new", {"cwd": app, "mcpServers": []})
for raw in agent.stdout:
    m = json.loads(raw.decode("utf-8", "replace"))
    if m.get("id") == 2 and "result" in m:
        say(3, "session/prompt", {"sessionId": m["result"]["sessionId"], "prompt": [{"type": "text", "text": question}]})
    elif m.get("id") == 3:
        ended = "result" in m
        break
    elif m.get("method") == "session/request_permission":
        agent.stdin.write(json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": {
            "outcome": {"outcome": "selected", "optionId": "deny"}}}).encode() + b"\n")
        agent.stdin.flush()
    elif m.get("method") == "session/update":
        u = m["params"]["update"]
        text = (u.get("content") or {}).get("text", "") if isinstance(u.get("content"), dict) else ""
        said += text if u["sessionUpdate"] == "agent_message_chunk" else ""
        thought += text if u["sessionUpdate"] == "agent_thought_chunk" else ""
        if u["sessionUpdate"] == "tool_call":
            tools.append(u.get("title", ""))
timer.cancel()
agent.kill()
symbols = [s for s in "\u2192\u03a9" if s in said + thought]
print(f"turn ended: {ended}; symbols back: {' '.join(symbols) or 'none'}; tools: {', '.join(tools) or 'none'}")
print(said.strip()[:1500])
sys.exit(0 if ended and symbols and "error" not in said[:60].lower() else 1)
