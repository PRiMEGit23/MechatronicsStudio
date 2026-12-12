"""End-to-end test of the Mechatronics plugin inside SolidCraft (headless) with the real engine.

Presses the plugin's buttons in the order a user would: Refresh → pick a body → set the load →
Analyse → (engine runs Gmsh + CalculiX) → Show stress in model → Remove results, plus a calculation
and a board outline. Checks the files each step leaves and that stress bands enter the design.

Needs: `solidcraft` (pip install solidcraft), gmsh + ccx, and the built plugin zip
(plugin/build/mechatronics.zip, made by plugin/build.sh).
"""
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from team_agent.mcp_client import McpClient  # noqa: E402

ZIP = Path(os.environ.get("PLUGIN_ZIP", ROOT / "plugin" / "build" / "mechatronics.zip"))
tmp = Path(tempfile.mkdtemp(prefix="plug_e2e_"))
bridge, ws = tmp / "bridge", tmp / "projects"
plugins = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "solidcraft" / "plugins"
plugins.mkdir(parents=True, exist_ok=True)
env = {**os.environ, "SC_TEAM_WORKSPACE": str(ws), "PYTHONPATH": str(ROOT), "HOME": os.environ.get("HOME", "")}
cfgf = tmp / "cfg.json"
cfgf.write_text(json.dumps({"bridge": str(bridge), "workspace": str(ws)}))
env["SC_TEAM_CONFIG"] = str(cfgf)
eng = subprocess.Popen([sys.executable, "-m", "team_agent", "engine", "--bridge", str(bridge), "--no-app-refresh"],
                       cwd=ROOT, env=env, stderr=open(tmp / "engine.log", "w"))
time.sleep(1.5)
(ws / "desk_arm" / ".team").mkdir(parents=True, exist_ok=True)

sc = McpClient("sc", "solidcraft", ["mcp", "--headless", "--allow-path", str(bridge), "--allow-path", str(ZIP.parent),
                                    "--allow-path", str(plugins), "--allow-path", str(ws)]).start()


def X(cmd, params):
    t, err, _ = sc.call_tool("execute", {"command": cmd, "params": params})
    return err, t


ok = True
try:
    err, t = X("plugin.install", {"path": str(ZIP), "replace": True, "approve": {
        "command_groups": ["file", "doc"], "folders": [{"name": "bridge", "path": str(bridge), "read": True, "write": True}],
        "fuel": 2000000000, "memory_mib": 64}})
    assert not err, t
    err, t = X("plugin.inspect", {"path": str(plugins / "mechatronics")})
    H = json.loads(t)["approval"]
    sc.call_tool("batch", {"commands": [{"command": "solid.box", "params": {"length": 160, "width": 30, "height": 34,
                                                                           "corner": [0, 0, 0], "body_name": "Link1"}}]})

    def press(entry, event=None, wait=1.2):
        env_ = {"approval": H, "params": event or {}}
        if event:
            env_["ui_event"] = event
        err, t = X(f"mechatronics.{entry}", env_)
        print(f"  {entry:12} {'ERROR ' + t[:200] if err else 'ok'}")
        time.sleep(wait)
        return not err, t

    def panel(name):
        f = bridge / "panels" / f"{name}.tsv"
        return dict(l.split("\t", 2)[0::2] for l in f.read_text().splitlines() if l.count("\t") >= 2) if f.exists() else {}

    print("Refresh + pick project")
    press("sync")
    press("proj-pick", {"panel": "project", "event": "select", "path": "/projects", "row": "desk_arm"})
    print("  bodies in panel:", [v for k, v in panel("simulate").items() if k.startswith("/bodies/") and k.endswith("/name")])
    print("Pick body, set load, analyse")
    press("sim-body", {"panel": "simulate", "event": "select", "path": "/bodies", "row": "Link1"})
    press("sim-set", {"panel": "simulate", "event": "change", "path": "/setup/fz", "value": {"number": -30}})
    press("sim-run", {"panel": "simulate", "event": "press", "path": "sim-run"}, wait=0.5)
    for _ in range(240):
        st = panel("simulate").get("/status/state")
        if st not in ("Running", "Ready", None):
            break
        time.sleep(1)
    sim = panel("simulate")
    print("  status:", sim.get("/status/state"), "|", sim.get("/status/message"))
    ok &= sim.get("/status/state") == "Pass"
    print("Show stress in model")
    press("sync", wait=0.6)
    good, t = press("sim-show", {"panel": "simulate", "event": "press", "path": "sim-show"})
    err, t = X("document.inspect", {})
    names = [b["name"] for b in json.loads(t).get("bodies", [])]
    bands = [n for n in names if "MPa" in n or "band" in n.lower()]
    print(f"  design bodies: {len(names)} ({len(bands)} stress bands)")
    ok &= good and len(bands) >= 3
    print("Calculate")
    press("calc-pick", {"panel": "calculate", "event": "select", "path": "/catalog", "row": "bolt_joint"})
    press("calc-set", {"panel": "calculate", "event": "change", "path": "/calc/inputs", "value": {"text": "d_mm=8, property_class=8.8"}})
    press("calc-run", {"panel": "calculate", "event": "press", "path": "calc-run"})
    calc = panel("calculate")
    torque = [v for k, v in calc.items() if k.startswith("/result/") and k.endswith("/value")]
    print("  result values:", torque[:6])
    ok &= any(v.startswith("26.") for v in torque)
    print("Electronics: new board")
    press("elec-outline", {"panel": "electronics", "event": "press", "path": "elec-outline"})
    el = panel("electronics")
    print("  status:", el.get("/status/state"), "| boards:", [v for k, v in el.items() if k.startswith("/boards/") and k.endswith("/file")])
    ok &= el.get("/status/state") == "Board created"
    print("View (read-only workspace hook)")
    good, _ = press("view")
    ok &= good
finally:
    sc.close()
    eng.terminate()
print("PLUGIN E2E", "PASS" if ok else "FAIL", "—", tmp)
sys.exit(0 if ok else 1)
