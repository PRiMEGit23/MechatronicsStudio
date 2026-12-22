"""sc-eng-team command line.

  sc-eng-team                 run as an ACP agent (what Mechatronics Studio launches; no arguments)
  sc-eng-team engine          run the engineering engine behind the Mechatronics plugin in Mechatronics Studio
  sc-eng-team studio          one click: start the local model if needed, then open Mechatronics Studio
  sc-eng-team doctor [--probe] check every tool, the model endpoint (and tool calling with --probe)
  sc-eng-team setup [--yes]   install the pip-installable pieces, print the rest per OS
  sc-eng-team register        print the exact Mechatronics Studio "Custom command" line
  sc-eng-team calc [name] [json]   run / list engineering calculations from a terminal
  sc-eng-team report <project>     build docs/Design_Package.html for a project
  sc-eng-team team            print the org chart
"""
from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from mstudio_team.config import load_config

ROOT = Path(__file__).resolve().parent.parent
OS = platform.system()  # Windows | Darwin | Linux


def _launcher() -> str:
    return str(ROOT / "bin" / ("sc-eng-team.cmd" if OS == "Windows" else "sc-eng-team"))


def _http_ok(url: str, timeout=3) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.status < 500
    except Exception:
        return False


def _llm_up(cfg) -> bool:
    base = cfg["llm"]["base_url"].rstrip("/")
    root = base[:-3] if base.endswith("/v1") else base
    return _http_ok(f"{root}/health") or _http_ok(f"{base}/models")


TOOLS = [
    # name, finder, purpose, install per OS
    ("Mechatronics Studio CLI", lambda: shutil.which("mechstudio-cli") or shutil.which("mechstudio")
     or next((p for p in [r"C:\Program Files\MechStudio\mechstudio-cli.exe"] if Path(p).exists()), None),
     "CAD (the app itself hands its tools to the team)",
     {"Windows": "Install Mechatronics Studio (docs.mechstudio.invalid); CLI is C:\\Program Files\\MechStudio\\mechstudio-cli.exe",
      "Darwin": "Install Mechatronics Studio .dmg; or `pip install mechstudio` for the headless CLI",
      "Linux": "Mechatronics Studio AppImage/Snap; or `pip install mechstudio` for the headless CLI"}),
    ("llama-server", lambda: os.environ.get("LLAMA_SERVER") if os.environ.get("LLAMA_SERVER") and Path(os.environ["LLAMA_SERVER"]).exists() else shutil.which("llama-server"),
     "local model server", {"Windows": "llama.cpp release zip (CUDA) → add folder to PATH or set LLAMA_SERVER",
                            "Darwin": "brew install llama.cpp", "Linux": "build llama.cpp with -DGGML_CUDA=ON or use a release binary"}),
    ("Gmsh", lambda: shutil.which("gmsh") or shutil.which("gmsh.exe") or os.environ.get("GMSH") or _py_has("gmsh"), "FEA meshing",
     {"Windows": "gmsh.info → download the Windows SDK/app, add the folder with gmsh.exe to PATH or set GMSH",
      "Darwin": "brew install gmsh", "Linux": "sudo apt install gmsh (or pip install gmsh)"}),
    ("CalculiX ccx", lambda: shutil.which("ccx") or shutil.which("ccx.exe") or os.environ.get("CCX"), "FEA solver",
     {"Windows": "CalculiX for Windows (bConverged) → set CCX=...\\ccx.exe", "Darwin": "brew install calculix-ccx (or MacPorts)",
      "Linux": "sudo apt install calculix-ccx"}),
    ("ngspice", lambda: shutil.which("ngspice") or shutil.which("ngspice_con") or os.environ.get("NGSPICE"), "circuit simulation",
     {"Windows": "ngspice.sourceforge.io → set NGSPICE=...\\ngspice_con.exe", "Darwin": "brew install ngspice", "Linux": "sudo apt install ngspice"}),
    ("kicad-cli", lambda: shutil.which("kicad-cli") or os.environ.get("KICAD_CLI")
     or next((p for p in [r"C:\Program Files\KiCad\9.0\bin\kicad-cli.exe", r"C:\Program Files\KiCad\8.0\bin\kicad-cli.exe",
                          "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli"] if Path(p).exists()), None),
     "PCB checks/exports", {"*": "Install KiCad 9 (kicad.org); set KICAD_CLI if not on PATH"}),
    ("PlatformIO", lambda: __import__("workbench.common", fromlist=["x"]).find_program("pio", "platformio"), "firmware build/test",
     {"*": "Settings → Install PlatformIO (or: pip install platformio)"}),
    ("OpenFOAM", lambda: shutil.which("simpleFoam"), "CFD (optional)",
     {"Windows": "WSL2 + openfoam.org packages, or Docker", "Darwin": "Docker image openfoam/openfoam12-paraview510",
      "Linux": "openfoam.org apt repository"}),
    ("ROS 2 colcon", lambda: shutil.which("colcon"), "ROS 2 builds (optional)",
     {"Windows": "WSL2 Ubuntu 24.04 + ROS 2 Jazzy", "Darwin": "Docker / VM", "Linux": "ROS 2 Jazzy apt packages"}),
]


def _py_has(mod: str):
    try:
        __import__(mod)
        return f"python module {mod}"
    except Exception:
        return None


def cmd_doctor(args):
    cfg = load_config()
    print(f"sc-eng-team doctor — {OS}, Python {platform.python_version()}\n")
    ok_all = True
    for name, finder, purpose, hints in TOOLS:
        try:
            where = finder()
        except Exception:
            where = None
        hint = hints.get(OS) or hints.get("*", "")
        print(f"  {'✓' if where else '✗'} {name:16} {purpose:45} {where or ('→ ' + hint)}")
        ok_all &= bool(where) or name in ("OpenFOAM", "ROS 2 colcon")
    up = _llm_up(cfg)
    print(f"\n  {'✓' if up else '✗'} model endpoint   {cfg['llm']['base_url']} ({cfg['llm']['model']})"
          + ("" if up else "  → run `sc-eng-team studio` or start_brain"))
    if up and "--probe" in args:
        from mstudio_team.llm import LLM
        tool = {"type": "function", "function": {"name": "eng_calc", "description": "run a calculation",
                                                  "parameters": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}}}
        t = time.time()
        try:
            r = LLM(cfg["llm"]["base_url"], cfg["llm"]["model"], cfg["llm"].get("api_key", ""), 0.0, 256, 120).chat(
                [{"role": "user", "content": "Call eng_calc with name 'heatsink'. Do not answer in text."}], [tool])
            good = any(c["name"] == "eng_calc" for c in r["tool_calls"])
            print(f"  {'✓' if good else '✗'} tool calling     {'works' if good else 'model did not call the tool — use --jinja and a tool-capable model'}"
                  f" ({time.time() - t:.1f}s)")
        except Exception as e:
            print(f"  ✗ tool calling     {e}")
    ws = Path(os.path.expanduser(cfg["workspace"]))
    try:
        ws.mkdir(parents=True, exist_ok=True)
        (ws / ".write_test").write_text("x")
        (ws / ".write_test").unlink()
        print(f"  ✓ workspace        {ws}")
    except OSError as e:
        print(f"  ✗ workspace        {ws}: {e}")
    print(f"\nIn Mechatronics Studio: Preferences → AI → Add agent… → Custom command:\n    {_launcher()}")
    print(f"and Preferences → Assistant → Allowed folders: add\n    {ws}")
    return 0 if ok_all and up else 1


def cmd_setup(args):
    pkgs = [p for p in ("pywebview", "pyserial", "platformio") if not _py_has({"pywebview": "webview", "pyserial": "serial"}.get(p, p))]
    if pkgs:
        cmd = [sys.executable, "-m", "pip", "install", *pkgs]
        print("Python packages to install:", " ".join(pkgs))
        if "--yes" in args:
            subprocess.run(cmd, check=False)
        else:
            print("  run:", " ".join(cmd), "  (or `sc-eng-team setup --yes`)")
    print("\nInstall these yourself (they need admin rights or a GUI installer):")
    for name, finder, purpose, hints in TOOLS:
        if name == "PlatformIO":
            continue
        try:
            found = finder()
        except Exception:
            found = None
        if not found:
            print(f"  - {name}: {hints.get(OS) or hints.get('*')}")
    if OS == "Windows" and not (ROOT / "config" / "config.json").exists():
        pass
    print("\nThen: sc-eng-team doctor --probe")
    return 0


def _find_mechstudio_app(cfg):
    if cfg.get("mechstudio_app"):
        return [cfg["mechstudio_app"]]
    if OS == "Windows":
        for p in (r"C:\Program Files\MechStudio\MechStudio.exe", r"C:\Program Files\MechStudio\mechstudio.exe",
                  os.path.expandvars(r"%LOCALAPPDATA%\Programs\MechStudio\MechStudio.exe")):
            if Path(p).exists():
                return [p]
    elif OS == "Darwin":
        if Path("/Applications/MechStudio.app").exists():
            return ["open", "-a", "Mechatronics Studio"]
    else:
        for name in ("mechstudio-app", "Mechatronics Studio"):
            if shutil.which(name):
                return [shutil.which(name)]
        imgs = sorted(Path.home().glob("Applications/MechStudio*.AppImage")) + sorted(Path.home().glob("Mechatronics Studio*.AppImage"))
        if imgs:
            return [str(imgs[-1])]
        if shutil.which("snap") and Path("/snap/bin/mechstudio").exists():
            return ["/snap/bin/mechstudio"]
    return None


def cmd_studio(args):
    cfg = load_config()
    logdir = Path.home() / ".sc-eng-team"
    logdir.mkdir(exist_ok=True)
    if _llm_up(cfg):
        print(f"✓ model already running at {cfg['llm']['base_url']}")
    else:
        script = ROOT / ("start_brain.ps1" if OS == "Windows" else "start_brain.sh")
        cmd = (["powershell", "-ExecutionPolicy", "Bypass", "-File", str(script)] if OS == "Windows" else ["bash", str(script)])
        print(f"… starting the local model ({script.name}); log: {logdir / 'llama.log'}")
        log = open(logdir / "llama.log", "a")
        kw = {"creationflags": 0x00000008 | 0x00000200} if OS == "Windows" else {"start_new_session": True}
        subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, **kw)
        for i in range(int(cfg.get("model_start_timeout_s", 300))):
            if _llm_up(cfg):
                print(f"✓ model ready after {i} s")
                break
            time.sleep(1)
        else:
            print("✗ model did not come up in time — check the log; set MODEL / LLAMA_SERVER for start_brain")
            return 1
    app = _find_mechstudio_app(cfg)
    if not app:
        print("✗ Mechatronics Studio app not found — set \"mechstudio_app\" in config/config.json to its executable")
        return 1
    print("✓ opening Mechatronics Studio:", " ".join(app))
    subprocess.Popen(app, start_new_session=(OS != "Windows"))
    print("\nIn Mechatronics Studio: open the Assistant (Ctrl+Shift+A) and pick **sc-eng-team**."
          f"\nFirst time only — Preferences → AI → Add agent… → Custom command: {_launcher()}")
    return 0


def cmd_calc(args):
    from workbench.calcs import catalog, run
    if not args:
        cat = catalog()
        for d, items in cat["calculations"].items():
            print(f"[{d}]")
            for c in items:
                print(f"  {c['name']:22} {c['summary']}")
        return 0
    if len(args) == 1:
        c = catalog()
        for items in c["calculations"].values():
            for it in items:
                if it["name"] == args[0]:
                    print(json.dumps(it, indent=2))
                    return 0
    print(json.dumps(run(args[0], json.loads(args[1]) if len(args) > 1 else {}), indent=2))
    return 0


def cmd_report(args):
    from workbench.report import design_package
    cfg = load_config()
    if not args:
        print("usage: sc-eng-team report <project-name>")
        return 2
    root = Path(os.path.expanduser(cfg["workspace"])) / args[0]
    print(json.dumps(design_package(root), indent=2))
    return 0


def cmd_team(args):
    from mstudio_team.core.roster import Roster
    r = Roster(ROOT / load_config().get("agents_dir", "agents"))
    print(r.org_chart())
    print(f"\n{len(r.agents)} agents")
    return 0


def cmd_register(args):
    print(_launcher())
    return 0


def cmd_engine(args):
    from .bridge import main as engine_main
    engine_main(args)
    return 0


COMMANDS = {"engine": cmd_engine, "doctor": cmd_doctor, "setup": cmd_setup, "studio": cmd_studio, "calc": cmd_calc,
            "report": cmd_report, "team": cmd_team, "register": cmd_register}


def main(argv: list[str]) -> int:
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(__doc__)
        return 0
    fn = COMMANDS.get(argv[0])
    if not fn:
        print(f"unknown command {argv[0]}\n{__doc__}")
        return 2
    return fn(argv[1:])


def studio_entry():
    sys.exit(cmd_studio(sys.argv[1:]))


def doctor_data() -> dict:
    """Machine-readable doctor report (used by the studio's Settings view)."""
    cfg = load_config()
    rows = []
    for name, finder, purpose, hints in TOOLS:
        try:
            where = finder()
        except Exception:
            where = None
        rows.append({"name": name, "purpose": purpose, "found": bool(where), "where": where or "",
                     "install": hints.get(OS) or hints.get("*", ""),
                     "optional": name in ("OpenFOAM", "ROS 2 colcon")})
    return {"os": OS, "python": platform.python_version(), "tools": rows,
            "model": {"url": cfg["llm"]["base_url"], "name": cfg["llm"]["model"], "up": _llm_up(cfg)}}


# ------------------------------------------------------------------------------- Mechatronics Studio setup
def _mechstudio_cli():
    cands = [shutil.which("mechstudio-cli"), shutil.which("mechstudio")]
    if OS == "Windows":
        for base in (os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("LOCALAPPDATA", "") + r"\Programs"):
            cands.append(str(Path(base) / "Mechatronics Studio" / "mechstudio-cli.exe"))
    elif OS == "Darwin":
        cands.append("/Applications/MechStudio.app/Contents/MacOS/mechstudio-cli")
    cfg = load_config()
    if cfg.get("mechstudio_cli"):
        cands.insert(0, cfg["mechstudio_cli"])
    return next((c for c in cands if c and Path(c).exists()), None)


def _run_quiet(cmd):
    kw = {"creationflags": 0x08000000} if OS == "Windows" else {}
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180, **kw)


def cmd_setup_mechstudio(args):
    """Install the Mechatronics plugin into Mechatronics Studio with its folder grant, prepare the agent launcher,
    and start the engine (and on Windows, start it at sign-in). Safe to run again."""
    cfg = load_config()
    bridge = Path(os.path.expanduser(cfg.get("bridge", "~/sc-eng-team/bridge")))
    ws = Path(os.path.expanduser(cfg["workspace"]))
    for d in (bridge, ws, bridge / "outbox", bridge / "results", bridge / "panels", bridge / "pre", bridge / "requests"):
        d.mkdir(parents=True, exist_ok=True)
    report = [f"Projects folder: {ws}", f"Plugin bridge folder: {bridge}"]
    ok = True
    zipf = next((p for p in (ROOT / "plugin" / "mechatronics.zip", ROOT / "plugin" / "build" / "mechatronics.zip") if p.exists()), None)
    cli = _mechstudio_cli()
    if not cli:
        ok = False
        report.append("Mechatronics Studio not found. Install Mechatronics Studio, then run 'Connect to Mechatronics Studio' from the Start menu.")
    elif not zipf:
        ok = False
        report.append("Plugin package missing from this installation.")
    else:
        payload = json.dumps({"path": str(zipf), "replace": True, "approve": {
            "command_groups": ["file", "doc"], "folders": [{"name": "bridge", "path": str(bridge), "read": True, "write": True}],
            "fuel": 2000000000, "memory_mib": 64}})
        r = _run_quiet([cli, "--keep-plugin-approvals", "exec", "plugin.install", payload])
        if r.returncode == 0 and '"installed": true' in r.stdout:
            report.append("Mechatronics plugin installed in Mechatronics Studio (Engineering and Project workspaces).")
        else:
            ok = False
            report.append("Plugin install failed: " + (r.stderr or r.stdout)[-600:])
    # Assistant agent launcher with absolute paths (what Mechatronics Studio's 'Custom command' runs)
    py = Path(sys.executable)
    if py.name.lower() == "pythonw.exe":
        py = py.parent / "python.exe"
    if OS == "Windows":
        launcher = ROOT / "sc-eng-team-agent.cmd"
        launcher.write_text(f'@echo off\r\ncd /d "{ROOT}"\r\n"{py}" -m team_agent %*\r\n', encoding="utf-8")
    else:
        launcher = ROOT / "sc-eng-team-agent"
        launcher.write_text(f'#!/bin/sh\ncd "{ROOT}"\nexec "{py}" -m team_agent "$@"\n')
        launcher.chmod(0o755)
    report.append(f"Assistant agent command: {launcher}")
    if OS == "Windows":
        try:
            import winreg
            pyw = py.parent / "pythonw.exe"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_SET_VALUE) as k:
                winreg.SetValueEx(k, "MechatronicsEngine", 0, winreg.REG_SZ, f'"{pyw}" "{ROOT / "engine.pyw"}"')
            report.append("Engine starts automatically when you sign in to Windows.")
            subprocess.run(["cmd", "/c", f"echo {launcher}| clip"], creationflags=0x08000000)
            report.append("(The agent command above is on your clipboard.)")
        except Exception as e:
            report.append(f"Could not set the engine to start at sign-in: {e}")
    try:
        from .bridge import ensure_engine
        ensure_engine(cfg)
        report.append("Engine started.")
    except Exception as e:
        report.append(f"Engine not started: {e}")
    report += ["", "In Mechatronics Studio (once):",
               f"  1. Preferences > AI > Agents > Add agent... > Custom command:  {launcher}",
               f"  2. Preferences > Assistant > Allowed folders: add  {ws}",
               "  3. Preferences > Assistant > Agents through MCP > turn on 'Let AI agents connect' (panels update by themselves)",
               "  4. Switch to the Engineering or Project workspace (next to Design and Render)."]
    text = "\n".join(report)
    (Path.home() / ".sc-eng-team").mkdir(exist_ok=True)
    (Path.home() / ".sc-eng-team" / "setup.txt").write_text(text, encoding="utf-8")
    print(text)
    return 0 if ok else 1


def cmd_uninstall_mechstudio(args):
    cli = _mechstudio_cli()
    if cli:
        _run_quiet([cli, "--keep-plugin-approvals", "exec", "plugin.remove", json.dumps({"id": "mechatronics"})])
    if OS == "Windows":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_SET_VALUE) as k:
                winreg.DeleteValue(k, "MechatronicsEngine")
        except OSError:
            pass
        _run_quiet(["taskkill", "/F", "/FI", "WINDOWTITLE eq MechatronicsEngine*"])
    lock = Path(os.path.expanduser(load_config().get("bridge", "~/sc-eng-team/bridge"))) / "engine.lock"
    try:
        pid = int(lock.read_text())
        if OS == "Windows":
            _run_quiet(["taskkill", "/F", "/PID", str(pid)])
        else:
            os.kill(pid, 15)
    except Exception:
        pass
    print("Mechatronics removed from Mechatronics Studio.")
    return 0


COMMANDS["setup-mechstudio"] = cmd_setup_mechstudio
COMMANDS["uninstall-mechstudio"] = cmd_uninstall_mechstudio
