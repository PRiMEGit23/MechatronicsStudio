"""The shared team core, its model choice, settings, LM Studio setup and the MCP server.

    cd mechatronics/app; python -m unittest tests.test_team
The integration test (stdio MCP server, ask_team end to end) needs the `mcp` package; it is
skipped without it. No real model is used: a scripted fake answers.
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

from mstudio_team import cli as team_cli  # noqa: E402
from mstudio_team import config as team_config  # noqa: E402
from mstudio_team.core import Team  # noqa: E402
from mstudio_team.core.estimate import NOTE, has_numbers, is_estimate  # noqa: E402
from mstudio_team.core.team import keyword_route, parse_departments, parse_findings  # noqa: E402
from mstudio_team.llm import pick_model  # noqa: E402
from mstudio_team.mcp_server import TeamService  # noqa: E402
from mstudio_team.studio import NOT_RUNNING, Studio  # noqa: E402


def fake_reply(messages: list[dict], tools: list[dict] | None) -> dict:
    """What the scripted model says, from the system prompt it gets."""
    system = str(messages[0].get("content", "")) if messages else ""
    last = str(messages[-1].get("content", ""))
    names = {t["function"]["name"] for t in tools or []}
    if "deciding who answers" in system:
        return {"content": '{"departments": ["mechanical", "electronics"]}', "tool_calls": []}
    if "Combine the department answers" in system:
        return {"content": "COMBINED: 3 mm PETG bracket, two MG996R servos, 6 V 5 A supply.", "tool_calls": []}
    if "Review this design spec" in last:
        dept = "mech" if "Mechanical" in system[:400] else "other"
        return {"content": '[{"severity": "critical", "finding": "no stall torque margin (' + dept + ')", '
                           '"action": "size servos for 2x the static torque"}]', "tool_calls": []}
    if "delegate_to_member" in names and messages[-1].get("role") == "user" and "servo" in last.lower() \
            and "Mechanical" in system[:400]:
        return {"content": "", "tool_calls": [{"id": "c1", "name": "delegate_to_member",
                                               "arguments": {"member": "design_engineer", "task": "bracket wall thickness?"}}]}
    if messages[-1].get("role") == "tool":
        return {"content": "MECH: 3 mm walls (from the design engineer).", "tool_calls": []}
    if "Task from" in last:
        return {"content": "3 mm walls, M3 inserts.", "tool_calls": []}
    who = "MECH" if "Mechanical" in system[:400] else ("ELEC" if "Electronics" in system[:400] else "COMM")
    return {"content": f"{who}: advice.", "tool_calls": []}


class FakeLLM:
    def __init__(self):
        self.calls = 0
        self.tool_lists: list[set] = []

    def chat(self, messages, tools=None):
        self.calls += 1
        self.tool_lists.append({t["function"]["name"] for t in tools or []})
        r = fake_reply(messages, tools)
        return {"content": r["content"], "reasoning": "", "tool_calls": r["tool_calls"], "finish_reason": "stop", "usage": {}}


def cfg(**team):
    c = team_config.load_config()
    c["team"] = {**c["team"], **team}
    c["workspace"] = tempfile.mkdtemp()
    return c


class TestRouting(unittest.TestCase):
    def test_parse_departments(self):
        self.assertEqual(parse_departments('{"departments": ["Electronics", "mech"]}'), ["electronics", "mechanical"])
        self.assertEqual(parse_departments("mechanical and communication"), ["mechanical", "communication"])
        self.assertEqual(parse_departments("nothing"), [])

    def test_keyword_route(self):
        self.assertEqual(keyword_route("bracket stiffness and wall thickness")[0], "mechanical")
        self.assertIn("communication", keyword_route("esp32 firmware over i2c"))
        self.assertEqual(keyword_route("hello"), ["mechanical", "electronics", "communication"])

    def test_ask_team_routes_and_combines(self):
        llm = FakeLLM()
        r = Team(cfg(), llm=llm).ask_team("design a 2-DOF servo arm bracket")
        self.assertEqual(r["departments"], ["mechanical", "electronics"])
        self.assertTrue(r["answer"].startswith("COMBINED"))
        self.assertIn("Mechanical", r["summary"])
        self.assertIn("ELEC: advice.", r["summary"])

    def test_lead_asks_a_specialist(self):
        llm = FakeLLM()
        r = Team(cfg(), llm=llm).ask_department("mechanical", "servo bracket walls?")
        self.assertIn("design engineer", r["answer"])

    def test_depth_limit_hides_delegation(self):
        llm = FakeLLM()
        Team(cfg(max_depth=1), llm=llm).ask_department("mechanical", "servo bracket walls?")
        self.assertTrue(all("delegate_to_member" not in t for t in llm.tool_lists))

    def test_advice_only_tools(self):
        llm = FakeLLM()
        Team(cfg(), llm=llm).ask_department("electronics", "power for two servos")
        used = set().union(*llm.tool_lists)
        for banned in ("project_write", "log_decision", "write_spec", "delegate_to_lead", "ask_team"):
            self.assertNotIn(banned, used)

    def test_numbers_without_a_tool_are_marked_estimate(self):
        r = Team(cfg(), llm=FakeLLM()).ask_team("servo bracket?")
        self.assertTrue(r["estimate"])
        self.assertTrue(r["answer"].endswith(NOTE))
        r = Team(cfg(), llm=FakeLLM()).ask_department("electronics", "supply?")   # "ELEC: advice."
        self.assertFalse(r["estimate"])
        self.assertNotIn(NOTE, r["answer"])

    def test_estimate_rule(self):
        for text in ("Use 3 mm walls.", "Ø4 hole", "about .5 A", "1. Wall: 2 mm"):
            self.assertTrue(has_numbers(text), text)
        for text in ("Use an ESP32 and M3 screws.", "1. Pick a servo\n2) Print it", "firmware v1.2", "```\nx = 5\n```", ""):
            self.assertFalse(has_numbers(text), text)
        self.assertTrue(is_estimate("3 mm", 0))
        self.assertFalse(is_estimate("3 mm", 1))
        self.assertFalse(is_estimate("3 mm, see https://example.com/sheet", 0))

    def test_unknown_department(self):
        self.assertIn("error", Team(cfg(), llm=FakeLLM()).ask_department("marketing", "q"))

    def test_design_review(self):
        r = Team(cfg(), llm=FakeLLM()).design_review("2-DOF arm, MG996R servos, 300 g payload at 200 mm")
        self.assertEqual(r["verdict"], "fail")
        self.assertEqual({f["department"] for f in r["findings"]}, {"mechanical", "electronics", "communication"})

    def test_one_broken_finding_does_not_hide_the_others(self):
        text = ('```json\n[{"severity": "critical", "finding": "PLA by the motor", "action": "ASA"},\n'
                '{"severity"critical", "finding": "No fuse", "action": "Add one"}, {"severity": "major", "finding": "Weak supply"}]\n```')
        self.assertEqual([(f["severity"], f["finding"]) for f in parse_findings(text)],
                         [("critical", "PLA by the motor"), ("critical", "No fuse"), ("major", "Weak supply")])
        self.assertEqual(parse_findings("[]"), [])

    def test_parse_findings_fallback(self):
        self.assertEqual(parse_findings("looks fine")[0]["severity"], "minor")
        self.assertEqual(parse_findings(""), [])


class TestModelChoice(unittest.TestCase):
    def test_never_a_second_model(self):
        ms = [{"id": "qwen3.6-35b-a3b", "loaded": True}, {"id": "Qwen4-35B-A3B", "loaded": False}]
        self.assertEqual(pick_model("Qwen4-35B-A3B", ms), "qwen3.6-35b-a3b")
        self.assertEqual(pick_model("", ms), "qwen3.6-35b-a3b")
        self.assertEqual(pick_model("qwen3.6-35b-a3b", ms), "qwen3.6-35b-a3b")

    def test_unknown_state_keeps_the_setting(self):
        ms = [{"id": "a", "loaded": None}, {"id": "b", "loaded": None}]
        self.assertEqual(pick_model("b", ms), "b")
        self.assertEqual(pick_model("", ms), "a")
        self.assertEqual(pick_model("x", [{"id": "x", "loaded": False}]), "x")   # nothing loaded: one load


class TestSettings(unittest.TestCase):
    def test_team_toml(self):
        d = tempfile.mkdtemp()
        f = Path(d, "team.toml")
        with mock.patch.dict(os.environ, {"MSTUDIO_TEAM_CONFIG": str(f)}):
            for k in ("MSTUDIO_TEAM_MODEL", "MSTUDIO_TEAM_BASE_URL"):
                os.environ.pop(k, None)
            team_config.save_llm_setting("model", "gpt-oss-20b")
            team_config.save_llm_setting("base_url", "https://openrouter.ai/api/v1")
            c = team_config.load_config()
            self.assertEqual(c["llm"]["model"], "gpt-oss-20b")
            self.assertEqual(c["llm"]["base_url"], "https://openrouter.ai/api/v1")
            self.assertIn("[team]", f.read_text(encoding="utf-8"))


class TestSetupLmStudio(unittest.TestCase):
    def test_merge_keeps_others_and_backs_up(self):
        d = Path(tempfile.mkdtemp())
        f = d / "mcp.json"
        f.write_text(json.dumps({"mcpServers": {"other": {"command": "x"}}}), encoding="utf-8")
        with mock.patch.dict(os.environ, {"LMSTUDIO_MCP_JSON": str(f), "MSTUDIO_TEAM_CONFIG": str(d / "team.toml")}):
            self.assertEqual(team_cli.setup_lmstudio(quiet=True), 0)
            data = json.loads(f.read_text(encoding="utf-8"))
            self.assertEqual(data["mcpServers"]["other"], {"command": "x"})
            e = data["mcpServers"]["mechatronics-team"]
            self.assertEqual(e["args"], ["-m", "mstudio_team.mcp_server"])
            self.assertTrue(Path(e["command"]).is_absolute())
            self.assertEqual(len(list(d.glob("mcp.json.bak-*"))), 1)
            before = f.read_text(encoding="utf-8")
            self.assertEqual(team_cli.setup_lmstudio(quiet=True), 0)        # no-op when present
            self.assertEqual(f.read_text(encoding="utf-8"), before)
            self.assertEqual(len(list(d.glob("mcp.json.bak-*"))), 1)

    def test_remove_takes_only_our_entry(self):
        d = Path(tempfile.mkdtemp())
        f = d / "mcp.json"
        f.write_text(json.dumps({"mcpServers": {"other": {"command": "x"}}}), encoding="utf-8")
        with mock.patch.dict(os.environ, {"LMSTUDIO_MCP_JSON": str(f), "MSTUDIO_TEAM_CONFIG": str(d / "team.toml")}):
            team_cli.setup_lmstudio(quiet=True)
            self.assertEqual(team_cli.remove_lmstudio(quiet=True), 0)
            self.assertEqual(json.loads(f.read_text(encoding="utf-8")), {"mcpServers": {"other": {"command": "x"}}})
            another = {"mcpServers": {"mechatronics-team": {"command": str(d / "elsewhere" / "python.exe")}}}
            f.write_text(json.dumps(another), encoding="utf-8")
            self.assertEqual(team_cli.remove_lmstudio(quiet=True), 0)
            self.assertEqual(json.loads(f.read_text(encoding="utf-8")), another)

    def test_doctor_checks_without_lm_studio(self):
        d = Path(tempfile.mkdtemp())
        env = {"LMSTUDIO_MCP_JSON": str(d / "none" / "mcp.json"), "MSTUDIO_TEAM_CONFIG": str(d / "team.toml"), "LOCALAPPDATA": str(d)}
        with mock.patch.dict(os.environ, env), mock.patch("mstudio_team.llm.list_models", return_value=[]), \
                mock.patch.object(team_cli, "_team_server_tools", return_value=["ask_team"]), \
                mock.patch.object(team_cli, "_bridge", return_value=(True, "app")):
            found = {r["id"]: r for r in team_cli.checks()}
        self.assertEqual(list(found), ["server", "model", "tools", "team", "bridge", "chat"])
        self.assertIs(found["server"]["installed"], False)
        self.assertIn("https://lmstudio.ai", found["server"]["fix"])
        self.assertIn("Qwen3.6-35B-A3B", found["server"]["fix"])
        self.assertTrue(found["team"]["ok"] and found["bridge"]["ok"] and not found["chat"]["ok"])

    def test_broken_file_is_left_alone(self):
        d = Path(tempfile.mkdtemp())
        f = d / "mcp.json"
        f.write_text("{ not json", encoding="utf-8")
        with mock.patch.dict(os.environ, {"LMSTUDIO_MCP_JSON": str(f)}):
            self.assertEqual(team_cli.setup_lmstudio(quiet=True), 1)
        self.assertEqual(f.read_text(encoding="utf-8"), "{ not json")


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class TestEngineStart(unittest.TestCase):
    """engine.pyw, started as the app starts it, in an empty home folder."""

    def test_starts_and_a_second_one_leaves_it_alone(self):
        app = Path(__file__).resolve().parent.parent
        with tempfile.TemporaryDirectory() as home:
            env = {**os.environ, "USERPROFILE": home, "HOME": home, "APPDATA": str(Path(home) / "AppData")}
            cmd = [sys.executable, str(app / "engine.pyw"), "--no-app-refresh"]
            err = Path(home) / "stderr.txt"
            with err.open("w") as f:
                first = subprocess.Popen(cmd, cwd=app, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=f)
            try:
                bridge = Path(home) / "mstudio-team" / "bridge"
                lock = bridge / "engine.lock"          # written after the panels
                end = time.time() + 40
                while not (lock.exists() and lock.read_text()) and first.poll() is None and time.time() < end:
                    time.sleep(0.1)
                self.assertIsNone(first.poll(), err.read_text(errors="replace"))
                self.assertTrue((bridge / "panels" / "calculate.tsv").exists(), "the engine wrote no panels")
                self.assertEqual(lock.read_text(), str(first.pid))
                second = subprocess.run(cmd, cwd=app, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=40)
                self.assertEqual(second.returncode, 0, second.stderr)
                self.assertIsNone(first.poll())
            finally:
                first.kill()
                first.wait()


class TestOneEngine(unittest.TestCase):
    def test_app_and_chat_start_together(self):
        """The app and the Assistant start an engine at the same moment: one stays, the other leaves quietly."""
        app = Path(__file__).resolve().parent.parent
        with tempfile.TemporaryDirectory() as home:
            env = {**os.environ, "USERPROFILE": home, "HOME": home, "APPDATA": str(Path(home) / "AppData")}
            quiet = {"cwd": app, "env": env, "stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
            both = [subprocess.Popen([sys.executable, "engine.pyw", "--no-app-refresh"], **quiet),
                    subprocess.Popen([sys.executable, "-m", "team_agent", "engine", "--parent", str(os.getpid())], **quiet)]
            try:
                lock = Path(home) / "mstudio-team" / "bridge" / "engine.lock"
                end = time.time() + 40
                while (all(p.poll() is None for p in both) or not lock.exists()) and time.time() < end:
                    time.sleep(0.1)
                time.sleep(0.5)
                self.assertEqual(sorted(str(p.poll()) for p in both), ["0", "None"])
                self.assertEqual(lock.read_text(), str(next(p.pid for p in both if p.poll() is None)))
            finally:
                for p in both:
                    p.kill()
                    p.wait()


class TestMcpTools(unittest.TestCase):
    def service(self, **team):
        return TeamService(cfg(**team), llm=FakeLLM())

    def test_team_tools(self):
        s = self.service()
        self.assertTrue(s.ask_team("design a 2-DOF servo arm bracket")["answer"].startswith("COMBINED"))
        self.assertEqual(s.ask_department("electronics", "servo supply?")["department"], "electronics")
        self.assertEqual(s.design_review("spec text")["verdict"], "fail")
        self.assertIn("error", s.ask_team("  "))

    def test_recursion_guard(self):
        with mock.patch.dict(os.environ, {"MSTUDIO_TEAM_DEPTH": "2"}):
            s = self.service()
        self.assertIn("inside a team call", s.ask_team("q")["error"])

    def test_one_call_at_a_time(self):
        s = self.service()
        s._busy.acquire()
        try:
            self.assertIn("already working", s.ask_team("q")["error"])
        finally:
            s._busy.release()

    def test_cad_tools_without_the_app(self):
        with mock.patch.dict(os.environ, {"MSTUDIO_PORT": str(free_port())}):
            s = TeamService(cfg(), llm=FakeLLM(), studio=Studio())
            for r in (s.list_features(), s.create_part([{"command": "sketch.create", "params": {}}]),
                      s.edit_feature("Extrude1", {"extent": {"distance": "30"}}), s.export("C:/tmp/a.step")):
                self.assertFalse(r["ok"])
                self.assertEqual(r["error"], NOT_RUNNING)
        self.assertFalse(TeamService(cfg(), llm=FakeLLM()).create_part([])["ok"])

    def test_cad_tools_forward(self):
        class FakeStudio:
            def __init__(self):
                self.seen = []

            def call(self, tool, args):
                self.seen.append((tool, args))
                return {"ok": True, "result": "done"}
        st = FakeStudio()
        s = TeamService(cfg(), llm=FakeLLM(), studio=st)
        s.create_part([{"command": "sketch.create", "params": {}}])
        s.edit_feature("Extrude1", {"extent": {"distance": "30"}})
        s.list_features()
        s.export("a.step", "step")
        self.assertEqual([t for t, _ in st.seen], ["batch", "execute", "inspect_design", "export"])
        self.assertEqual(st.seen[1][1]["command"], "timeline.edit")


# ---------------------------------------------------------------------------- integration
class _FakeOpenAI(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.endswith("/v1/models"):
            self._send(200, {"data": [{"id": "fake-model"}]})
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        r = fake_reply(body.get("messages", []), body.get("tools"))
        msg = {"role": "assistant", "content": r["content"]}
        if r["tool_calls"]:
            msg["tool_calls"] = [{"id": c["id"], "type": "function",
                                  "function": {"name": c["name"], "arguments": json.dumps(c["arguments"])}}
                                 for c in r["tool_calls"]]
        self._send(200, {"choices": [{"message": msg, "finish_reason": "stop"}], "usage": {}})


try:
    import mcp  # noqa: F401
    HAVE_MCP = True
except ImportError:
    HAVE_MCP = False


@unittest.skipUnless(HAVE_MCP, "the mcp package is not installed")
class TestMcpServerStdio(unittest.TestCase):
    def test_list_tools_and_ask_team(self):
        import anyio
        from mcp import ClientSession
        from mcp.client.stdio import StdioServerParameters, stdio_client

        httpd = ThreadingHTTPServer(("127.0.0.1", 0), _FakeOpenAI)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        d = tempfile.mkdtemp()
        env = {**os.environ, "PYTHONPATH": str(APP), "PYTHONIOENCODING": "utf-8",
               "MSTUDIO_TEAM_BASE_URL": f"http://127.0.0.1:{httpd.server_port}/v1",
               "MSTUDIO_TEAM_MODEL": "fake-model", "MSTUDIO_TEAM_CONFIG": str(Path(d, "team.toml")),
               "MSTUDIO_TEAM_WORKSPACE": d, "MSTUDIO_PORT": str(free_port())}
        env.pop("MSTUDIO_TEAM_DEPTH", None)
        params = StdioServerParameters(command=sys.executable, args=["-m", "mstudio_team.mcp_server"], env=env, cwd=d)
        out = {}

        async def run():
            async with stdio_client(params) as (r, w):
                async with ClientSession(r, w) as s:
                    await s.initialize()
                    out["tools"] = sorted(t.name for t in (await s.list_tools()).tools)
                    res = await s.call_tool("ask_team", {"question": "design a 2-DOF servo arm bracket"})
                    out["answer"] = json.loads(res.content[0].text)
                    res = await s.call_tool("list_features", {})
                    out["cad"] = json.loads(res.content[0].text)
        try:
            anyio.run(run)
        finally:
            httpd.shutdown()
        self.assertEqual(out["tools"], ["ask_department", "ask_team", "create_part", "design_review",
                                        "edit_feature", "export", "list_features"])
        self.assertTrue(out["answer"]["answer"].startswith("COMBINED"), out["answer"])
        self.assertEqual(out["answer"]["departments"], ["mechanical", "electronics"])
        self.assertEqual(out["cad"]["error"], NOT_RUNNING)



class TestEngineLife(unittest.TestCase):
    def test_the_engine_ends_with_the_app(self):
        with tempfile.TemporaryDirectory() as d:
            env = {**os.environ, "HOME": d, "USERPROFILE": d, "APPDATA": d, "LOCALAPPDATA": d}
            root = Path(__file__).resolve().parents[1]
            app = subprocess.Popen([sys.executable, "-c", "import sys; sys.stdin.read()"], stdin=subprocess.PIPE)
            engine = subprocess.Popen([sys.executable, "-m", "team_agent", "engine", "--bridge", d, "--no-app-refresh",
                                       "--parent", str(app.pid)], cwd=root, env=env,
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                lock, end = Path(d, "engine.lock"), time.monotonic() + 30
                while not lock.exists() and time.monotonic() < end:
                    time.sleep(0.1)
                time.sleep(1)
                self.assertTrue(lock.exists())
                self.assertIsNone(engine.poll(), "it runs while the app does")
                app.communicate()
                self.assertEqual(engine.wait(timeout=10), 0)
                self.assertFalse(lock.exists())
            finally:
                for p in (app, engine):
                    if p.poll() is None:
                        p.kill()
                        p.wait()



class TestSymbols(unittest.TestCase):
    """Windows gives pipes and files a code page without "→" and "Ω"; the team must not depend on it."""

    def test_a_turn_with_symbols_reaches_the_app_and_ends(self):
        script = (
            "import sys; sys.path.insert(0, sys.argv[1])\n"
            "from team_agent import acp_server as a\n"
            "class S(a.Session):\n"
            "    def __init__(self, server):\n"
            "        self.server, self.id, self.cfg = server, 's', server.cfg\n"
            "        self.clients = []\n"
            "    def prompt(self, blocks):\n"
            "        text = blocks[0]['text']\n"
            "        if text == 'fail': raise RuntimeError('broken')\n"
            "        self.thought(text)\n"
            "        return 'end_turn'\n"
            "srv = a.AcpServer(); srv.sessions['s'] = S(srv); srv.serve()\n"
            "import time; time.sleep(1)\n")
        with tempfile.TemporaryDirectory() as d:
            env = {**os.environ, "HOME": d, "USERPROFILE": d, "APPDATA": d, "LOCALAPPDATA": d,
                   "PYTHONIOENCODING": "cp1252"}
            env.pop("PYTHONUTF8", None)
            text = "3.3 V → 10 kΩ ⚠️"
            lines = [json.dumps({"jsonrpc": "2.0", "id": i, "method": "session/prompt",
                                 "params": {"sessionId": "s", "prompt": [{"type": "text", "text": t}]}}, ensure_ascii=False)
                     for i, t in ((1, text), (2, "fail"))]
            root = str(Path(__file__).resolve().parents[1])
            run = subprocess.run([sys.executable, "-c", script, root], input=("\n".join(lines) + "\n").encode("utf-8"),
                                 capture_output=True, env=env, timeout=30)
        out = [json.loads(x) for x in run.stdout.decode("utf-8").splitlines()]
        self.assertIn(text, [m["params"]["update"]["content"]["text"] for m in out if m.get("method") == "session/update"])
        self.assertEqual({m["id"] for m in out if "result" in m}, {1, 2}, "every prompt is answered, also a failed one")

    def test_project_files_keep_symbols_and_older_ones_open(self):
        from mstudio_team.core import Blackboard
        with tempfile.TemporaryDirectory() as d:
            board = Blackboard(Path(d))
            board.open("lamp")
            spec = board.root / "DESIGN_SPEC.md"
            board.write_spec("# Spec\nR1 = 10 kΩ → LED")
            self.assertIn("10 kΩ → LED", board.spec_text())
            spec.write_bytes("# Spec\n20 °C — dry".encode("cp1252"))   # as 0.1.0-beta.2 wrote it
            self.assertIn("20 °C — dry", board.spec_text())



class Scripted:
    """A model that gives the listed replies one after the other, the last one for ever."""

    def __init__(self, *replies):
        self.replies, self.asked = list(replies), []

    def chat(self, messages, tools=None):
        self.asked.append((json.loads(json.dumps(messages)), tools))
        r = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(r, Exception):
            raise r
        return {"content": "", "reasoning": "", "tool_calls": [], "finish_reason": "stop", "usage": {}, **r}


def tool(tool_name, **arguments):
    return {"tool_calls": [{"id": "c1", "name": tool_name, "arguments": arguments}], "finish_reason": "tool_calls"}


class TestLoop(unittest.TestCase):
    """What the agent loop does when the model does not behave (seen with local models)."""

    def runtime(self, *replies, **settings):
        from mstudio_team.core import Blackboard, Roster, TeamRuntime
        c = cfg()
        c["llm"] = {**c["llm"], **settings}
        events = mock.Mock()
        events.cancelled.return_value = False
        model = Scripted(*replies)
        rt = TeamRuntime(Roster(APP / "agents"), Blackboard(Path(c["workspace"])), c, events, None, "", llm=model)
        return rt, model, events

    def test_an_empty_or_cut_answer_is_asked_for_again(self):
        rt, model, events = self.runtime({"finish_reason": "length", "reasoning": "hm"}, {"content": "4 mm"})
        self.assertEqual(rt.user_turn("hole?"), "4 mm")
        events.message.assert_called_once_with("4 mm")
        self.assertEqual([m["role"] for m in rt.history], ["user", "assistant"])
        self.assertFalse(any("_nudge" in m for asked, _ in model.asked for m in asked))
        rt, _, _ = self.runtime({"content": "The bracket ", "finish_reason": "length"}, {"content": "needs 3 mm."})
        self.assertEqual(rt.user_turn("walls?"), "The bracket needs 3 mm.")

    def test_the_retry_switches_thinking_off_where_the_server_can(self):
        from mstudio_team.llm import LLM
        bodies = []

        class Server(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                bodies.append(body)
                refused = "reasoning_effort" in body
                data = json.dumps({"choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}]}).encode()
                self.send_response(400 if refused else 200)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), Server)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        try:
            llm = LLM(f"http://127.0.0.1:{httpd.server_port}/v1", "m", top_p=0.95)
            self.assertEqual(llm.chat([{"role": "user", "content": "x"}], None, again=True)["content"], "ok")
        finally:
            httpd.shutdown()
            httpd.server_close()
        self.assertEqual([b.get("reasoning_effort") for b in bodies], ["none", None])
        self.assertEqual(bodies[0]["max_tokens"], 2 * bodies[1]["max_tokens"])

    def test_a_twice_quoted_word_reaches_the_cad_plain(self):
        from mstudio_team.core import CadBridge
        got = []

        class Client:
            tools = [{"name": "inspect_design", "description": "", "inputSchema": {}}]

            def call_tool(self, name, args):
                got.append(args)
                return "{}", False, []
        CadBridge(Client()).call("inspect_design", {"bodies": '"names"', "name": 'a "b"', "measure": False})
        self.assertEqual(got, [{"bodies": "names", "name": 'a "b"', "measure": False}])
        cad, home = CadBridge(Client()), Path(tempfile.mkdtemp()).resolve()
        cad.folder = lambda: home
        for asked in ("exports/plate.step", "/tmp/plate.step", "../../plate.step", str(home / "exports" / "plate.step")):
            cad.call("export", {"path": asked})
            self.assertEqual(Path(got[-1]["path"]), home / "exports" / "plate.step", asked)

    def test_formulas_come_out_as_plain_text(self):
        from mstudio_team.core.plain_math import plain_math
        for latex, plain in (
                (r"$$R = \frac{12\,\text{V} - 3.2\,\text{V}}{0.015\,\text{A}} \approx 587\,\Omega$$", "R = (12 V - 3.2 V) / 0.015 A \u2248 587 \u03a9"),
                (r"$\mathbf{5.89 \text{ N}\cdot\text{m}}$", "5.89 N\u00b7m"),
                (r"\[ \delta = \frac{F L^3}{3 E I} \]", "\u03b4 = (F L\u00b3) / (3 E I)"),
                (r"$80^\circ\text{C}$, $V_{out}$", "80\u00b0C, V_out")):
            self.assertEqual(plain_math(latex), plain)
        for same in ("$5 and $10 today", r"C:\Users\new\frac", "`echo $PATH $HOME`", "```\ncost = '$a^2$'\n```", "a $20 board", ""):
            self.assertEqual(plain_math(same), same)

    def test_lock_on_a_spec_that_is_only_chat_text_saves_it_first(self):
        rt, model, _ = self.runtime({"content": "Spec: plate 60 x 60 x 6. Reply LOCK."}, tool("open_project", name="plate"),
                                    tool("write_spec", markdown="# Spec\nPlate 60 x 60 x 6"), {"content": "Saved. Reply LOCK."},
                                    {"content": "Locked."})
        self.assertEqual(rt.user_turn("Write the spec of a plate 60 x 60 x 6."), "Saved. Reply LOCK.")
        self.assertIn("no spec is saved", model.asked[1][0][-1]["content"])
        self.assertEqual([m["role"] for m in rt.history if not m.get("tool_calls") and m["role"] != "tool"], ["user", "assistant"])
        self.assertEqual(rt.user_turn("LOCK"), "Locked.")
        self.assertTrue(rt.board.locked)
        self.assertIn("the spec is now locked", model.asked[4][0][-1]["content"])

    def test_the_users_lock_counts_even_when_the_model_forgets_it(self):
        for words, locked in (("LOCK. Then stop.", True), ("Don't lock it yet.", False), ("What does LOCK do?", False)):
            rt, model, _ = self.runtime({"content": "Fine."})
            rt.board.open("p")
            rt.board.write_spec("# Spec")
            rt.user_turn(words)
            self.assertEqual(rt.board.locked, locked, words)
        rt, model, _ = self.runtime({"content": "The spec is now locked."}, {"content": "It is not locked."})
        self.assertEqual(rt.user_turn("Go on."), "It is not locked.")

    def test_modelled_is_not_said_when_nothing_was(self):
        rt, model, _ = self.runtime({"content": "The motor plate has been modelled in the open design."})
        rt.cad = mock.Mock(**{"specs.return_value": []})
        self.assertIn("nothing has been modelled yet", rt.user_turn("Model the plate."))
        self.assertIn("no tool changed the design", model.asked[1][0][-1]["content"])
        for honest in ("The plate is not modelled yet.", "I can model the plate in the design.", "Use a 3 mm wall."):
            rt, model, _ = self.runtime({"content": honest})
            rt.cad = mock.Mock(**{"specs.return_value": []})
            self.assertEqual((rt.user_turn("How far are you?"), len(model.asked)), (honest, 1))
        rt, model, _ = self.runtime({"content": "The plate has been modelled in the design."})
        rt.cad = mock.Mock(**{"specs.return_value": []})
        loop = rt._doubt
        rt._doubt = lambda a, text, changes: loop(a, text, changes - 1)      # as if a CAD call had worked
        self.assertNotIn("Note:", rt.user_turn("Model the plate."))

    def test_going_in_circles_ends_with_a_report(self):
        rt, model, _ = self.runtime(*[tool("read_spec")] * 6, {"content": "Nothing is locked."})
        self.assertEqual(rt.user_turn("status"), "Nothing is locked.")
        self.assertEqual(len(model.asked), 7)
        self.assertIsNone(model.asked[-1][1])

    def test_a_model_that_never_answers_is_said_so(self):
        rt, model, _ = self.runtime({"finish_reason": "length"})
        self.assertIn("gave no answer", rt.user_turn("hi"))
        self.assertEqual(len(model.asked), 3)

    def test_the_same_call_is_not_repeated_for_ever(self):
        rt, model, events = self.runtime(tool("library_list"))
        rt.cfg["chief_max_steps"] = 8
        rt.user_turn("hi")
        self.assertEqual(events.tool_start.call_count, 3)
        self.assertIsNone(model.asked[-1][1], "the last request has no tools, so a report must come")

    def test_a_long_chat_is_shortened_to_the_context(self):
        rt, model, _ = self.runtime({"content": "ok"}, context_window=16000)
        for i in range(12):
            rt.history += [{"role": "assistant", "content": None, "tool_calls": [{"id": f"t{i}", "type": "function",
                            "function": {"name": "library_read", "arguments": "{}"}}]},
                           {"role": "tool", "tool_call_id": f"t{i}", "content": f"{i} " + "x" * 6000}]
        rt.user_turn("and now?")
        sent = [m for m in model.asked[-1][0] if m["role"] == "tool"]
        self.assertLess(len(sent[0]["content"]), 500)
        self.assertGreater(len(sent[-1]["content"]), 6000, "the newest result stays whole")

    def test_too_long_is_retried_shorter(self):
        from mstudio_team.llm import LLMError
        rt, model, _ = self.runtime(LLMError("LLM HTTP 400: the request exceeds the context length"), {"content": "ok"})
        rt.history += [{"role": "tool", "tool_call_id": f"t{i}", "content": "x" * 5000} for i in range(30)]
        self.assertEqual(rt.user_turn("hi"), "ok")
        size = [sum(len(m["content"] or "") for m in asked) for asked, _ in model.asked]
        self.assertLess(size[1], size[0] * 0.7)

    def test_a_stopped_turn_leaves_a_chat_that_works(self):
        from mstudio_team.core import Cancelled
        rt, model, events = self.runtime(tool("library_list"), {"content": "ok"})
        events.cancelled.side_effect = [False, True]
        with self.assertRaises(Cancelled):
            rt.user_turn("hi")
        events.cancelled.side_effect = None
        self.assertEqual(rt.user_turn("again"), "ok")
        self.assertEqual([m["role"] for m in model.asked[-1][0]], ["system", "user", "assistant", "tool", "user"])

    def test_notes_without_a_project_say_what_to_do(self):
        rt, _, _ = self.runtime(tool("log_decision", decision="PETG"), {"content": "ok"})
        rt.user_turn("hi")
        self.assertIn("open_project", rt.history[2]["content"])


class TestLockWords(unittest.TestCase):
    def test_only_a_clear_yes_locks_the_spec(self):
        from mstudio_team.core.blackboard import confirms
        for yes in ("LOCK", "lock it", "Lock the spec and proceed with CAD, don't order anything", "Looks good. Go ahead.",
                    "LOCK. Stop after locking, do no other work yet.", "yes, approved!"):
            self.assertTrue(confirms(yes), yes)
        for no in ("Don't lock yet, change the payload", "don\u2019t lock it", "do not proceed", "not approved", "Looks good, but make it 300 mm",
                   "I haven't confirmed the budget", "what does lock mean?", "lock it once I send the budget", "", "ok",
                   "looks good, change the reach to 300 mm first", "unlock the spec"):
            self.assertFalse(confirms(no), no)


class TestCalcInputs(unittest.TestCase):
    def test_loose_inputs_of_small_models(self):
        from workbench.calcs import run
        self.assertEqual(run("heatsink", '{"power_W": "10"}')["ok"], True)
        self.assertIn("heatsink", run("heat_sink", {})["did_you_mean"])
        self.assertIn("plain number", run("heatsink", {"power_W": "ten"})["error"])
        self.assertFalse(run("heatsink", "ten watts")["ok"])
        led = run("led_resistor", {"supply_V": 12, "led_V": 3.2, "current_mA": 15})
        self.assertEqual((led["exact_ohm"], led["e24_ohm"], led["e12_ohm"]), (586.7, 620, 680))

    def test_common_names_find_their_entry_and_other_grades_do_not(self):
        from workbench import fasteners
        from workbench.materials import get_material
        for name, key in (("aluminium 6061", "al6061-t6"), ("6061-T6 aluminum", "al6061-t6"), ("PETG filament", "petg"),
                          ("stainless steel 304", "ss304"), ("steel", "steel-1018")):
            self.assertEqual((get_material(name) or {}).get("id"), key, name)
        for name in ("S355 steel", "stainless 316", "titanium grade 5", ""):
            self.assertIsNone(get_material(name), name)
        self.assertEqual(fasteners.info("heat-set insert", "m3")["holes"]["insert_hole_mm"], 4.0)
        self.assertIn("use_one_of", fasteners.info("screw", "M3"))

    def test_a_parts_search_with_a_word_too_many_finds_the_nearest(self):
        from workbench.registry import parts_search
        found = parts_search("buck converter 6v to 5v", limit=5)
        self.assertTrue(all("buck" in p["name"].lower() for p in found["parts"]) and found["parts"])
        self.assertIn("6v", found["note"])
        self.assertEqual(parts_search("unicorn flux sensor")["parts"], [])
        self.assertNotIn("note", parts_search("MG996R"))
        from workbench import parts
        self.assertIn("esp32", " ".join(parts.pinout("esp32-devkitc-36")["did_you_mean"]))


if __name__ == "__main__":
    unittest.main()
