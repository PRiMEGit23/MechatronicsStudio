"""Engine side of the Mechatronics plugin for Mechatronics Studio.

The plugin (sandboxed WebAssembly inside Mechatronics Studio) and this engine (a normal local process that
may run CalculiX, Gmsh, KiCad, PlatformIO …) talk through one folder the user grants the plugin:

  <bridge>/requests/<job>-<entry>.json   plugin → engine   a button press, selection or form change
  <bridge>/panels/<panel>.tsv            engine → plugin   what each docked panel shows
  <bridge>/pre/<entry>.tsv               engine → plugin   Mechatronics Studio commands to run on the next press
  <bridge>/outbox/                       plugin → engine   bodies the plugin exported (STEP)
  <bridge>/results/                      engine → plugin   meshes for the plugin to insert (stress plots)
  <bridge>/design.json                   plugin → engine   the open design's bodies

When Mechatronics Studio lets agents connect (Preferences › Assistant › Agents through MCP), the engine also
asks the app to re-show the panels after a job finishes, so results appear without pressing Refresh.
"""
from __future__ import annotations

import json
import math
import os
import platform
import re
import shutil
import struct
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mstudio_team.core.blackboard import Blackboard  # noqa: E402
from team_agent.bridge_ext import EngineExt  # noqa: E402
from team_agent.bridge_prep import PrepExt  # noqa: E402
from mstudio_team.config import load_config  # noqa: E402
from workbench import calcs, fea, firmware, harness, kicad, parts, quality, report  # noqa: E402
from workbench.common import NO_WINDOW, find_program  # noqa: E402

SIDES = ["x_min", "x_max", "y_min", "y_max", "z_min", "z_max"]
PLUGIN_ID = "mechatronics"


def log(*a):
    line = time.strftime("%H:%M:%S ") + " ".join(str(x) for x in a)
    try:
        d = Path.home() / ".mstudio-team"
        d.mkdir(exist_ok=True)
        with (d / "engine.log").open("a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass
    if sys.stderr:
        print(line, file=sys.stderr, flush=True)


def as_json(x):
    """A command result as JSON: already parsed, or text that starts with JSON (MCP replies add a summary)."""
    if not isinstance(x, str):
        return x
    try:
        return json.JSONDecoder().raw_decode(x.lstrip())[0]
    except (json.JSONDecodeError, ValueError):
        return None


def esc(v) -> str:
    return str(v).replace("\\", "\\\\").replace("\t", "\\t").replace("\n", "\\n").replace("\r", "")


def val(v):
    """Typed UI value from an event → plain Python."""
    if isinstance(v, dict) and len(v) == 1:
        (k, x), = v.items()
        return x
    return v


# ======================================================================================= GLB writer
TURBO = [(48, 18, 59), (70, 98, 215), (54, 170, 249), (26, 228, 182), (114, 254, 94), (200, 239, 52),
         (250, 186, 57), (246, 107, 25), (202, 42, 4), (122, 4, 3)]


def stress_glb(field: dict, path: Path, bands: int = 10, deform: float = 0.0) -> list[dict]:
    """Write the FEA surface as `bands` meshes, one material colour per stress band (glTF, metres)."""
    P, I, V, U = field["positions"], field["indices"], field["von_mises"], field["displacement"]
    lo, hi = field["vm_min"], field["vm_max"] or 1.0
    step = (hi - lo) / bands or 1.0
    groups: list[list[int]] = [[] for _ in range(bands)]
    for t in range(0, len(I), 3):
        a, b, c = I[t], I[t + 1], I[t + 2]
        m = (V[a] + V[b] + V[c]) / 3
        groups[min(bands - 1, int((m - lo) / step))].append(t)
    meshes, accessors, views, materials, nodes = [], [], [], [], []
    blob = bytearray()
    legend = []
    for k, tris in enumerate(groups):
        if not tris:
            continue
        pts = []
        for t in tris:
            for j in range(3):
                n = I[t + j]
                pts.append(tuple((P[3 * n + q] + deform * U[3 * n + q]) * 0.001 for q in range(3)))
        mn = [min(p[q] for p in pts) for q in range(3)]
        mx = [max(p[q] for p in pts) for q in range(3)]
        off = len(blob)
        for p in pts:
            blob += struct.pack("<3f", *p)
        views.append({"buffer": 0, "byteOffset": off, "byteLength": 12 * len(pts), "target": 34962})
        accessors.append({"bufferView": len(views) - 1, "componentType": 5126, "count": len(pts), "type": "VEC3", "min": mn, "max": mx})
        col = TURBO[min(9, int(k * 10 / bands))]
        a0, a1 = lo + k * step, lo + (k + 1) * step
        materials.append({"name": f"{a0:.2f}-{a1:.2f} MPa", "pbrMetallicRoughness": {
            "baseColorFactor": [col[0] / 255, col[1] / 255, col[2] / 255, 1.0], "metallicFactor": 0.0, "roughnessFactor": 0.8},
            "doubleSided": True})
        meshes.append({"name": f"stress {a0:.2f}-{a1:.2f} MPa", "primitives": [{"attributes": {"POSITION": len(accessors) - 1},
                                                                                "material": len(materials) - 1}]})
        nodes.append({"name": f"band {k + 1}: {a0:.2f}-{a1:.2f} MPa", "mesh": len(meshes) - 1})
        legend.append({"band": k + 1, "from": round(a0, 3), "to": round(a1, 3), "rgb": "#%02x%02x%02x" % col})
    while len(blob) % 4:
        blob += b"\0"
    gltf = {"asset": {"version": "2.0", "generator": "mstudio-agent"}, "scene": 0,
            "scenes": [{"nodes": list(range(len(nodes)))}], "nodes": nodes, "meshes": meshes, "materials": materials,
            "accessors": accessors, "bufferViews": views, "buffers": [{"byteLength": len(blob)}]}
    js = json.dumps(gltf, separators=(",", ":")).encode()
    js += b" " * ((4 - len(js) % 4) % 4)
    out = struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(blob))
    out += struct.pack("<II", len(js), 0x4E4F534A) + js + struct.pack("<II", len(blob), 0x004E4942) + bytes(blob)
    path.write_bytes(out)
    return legend


# ======================================================================================= app link
class AppLink:
    """Optional connection to the running Mechatronics Studio app, used only to re-show the plugin's panels."""

    def __init__(self):
        self.client = None
        self.approval = None
        self.failed_at = 0.0

    def refresh(self):
        if time.time() - self.failed_at < 60:
            return
        try:
            if self.client is None:
                from mstudio_team.mcp_client import McpClient
                cli = find_program("mstudio-cli", "mstudio", env_var="MSTUDIO_CLI") or \
                    (r"C:\Program Files\MStudio\mstudio-cli.exe" if Path(r"C:\Program Files\MStudio\mstudio-cli.exe").exists() else None)
                if not cli:
                    raise RuntimeError("mstudio-cli not found")
                self.client = McpClient("app", cli, ["mcp", "--connect", os.environ.get("SC_APP_ADDR", "127.0.0.1:27878")]).start(timeout=20)
                folder = self._plugin_folder()
                t, err, _ = self.client.call_tool("execute", {"command": "plugin.inspect", "params": {"path": str(folder)}})
                self.approval = json.loads(t).get("approval") if not err else None
            if self.approval:
                t, err, _ = self.client.call_tool("execute", {"command": f"{PLUGIN_ID}.view", "params": {"approval": self.approval, "params": {}}})
                if err:
                    raise RuntimeError(t[:200])
        except Exception as e:
            self.failed_at = time.time()
            if self.client:
                self.client.close()
            self.client = None
            log("app refresh unavailable (turn on Preferences › Assistant › Agents through MCP › Let AI agents connect):", e)

    @staticmethod
    def _plugin_folder() -> Path:
        if platform.system() == "Windows":
            base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
            cands = [base / "Mechatronics Studio" / "plugins", base / "mstudio" / "plugins"]
        elif platform.system() == "Darwin":
            cands = [Path.home() / "Library" / "Application Support" / "Mechatronics Studio" / "plugins"]
        else:
            cands = [Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "mstudio" / "plugins"]
        for c in cands:
            if (c / PLUGIN_ID).exists():
                return c / PLUGIN_ID
        return cands[0] / PLUGIN_ID


# ======================================================================================= engine
class Engine(EngineExt, PrepExt):
    def __init__(self, bridge: Path | None = None, app_refresh: bool = True):
        self.cfg = load_config()
        self.bridge = Path(os.path.expanduser(bridge or self.cfg.get("bridge", "~/mstudio-team/bridge")))
        for d in ("requests", "requests/done", "panels", "pre", "outbox", "results"):
            (self.bridge / d).mkdir(parents=True, exist_ok=True)
        self.board = Blackboard(Path(os.path.expanduser(self.cfg["workspace"])))
        self.state_file = self.bridge / "engine_state.json"
        self.s = json.loads(self.state_file.read_text()) if self.state_file.exists() else {}
        self.s.setdefault("setup", {"material": "petg", "fixed": "x_min", "load_side": "x_max", "fx": 0, "fy": 0, "fz": -20,
                                    "mesh": 0, "sf": 2})
        self.s.setdefault("board", {"file": "pcb/main_board.kicad_pcb", "width": 100, "height": 70, "corner": 3})
        self.s.setdefault("fw", {"dir": "firmware", "env": "", "port": "", "baud": 115200, "send": ""})
        self.s.setdefault("runs", [])
        self.s.setdefault("log", [])
        self.s.setdefault("find", {"q": "", "category": "All"})
        self.s.setdefault("wire_new", {"from": "J1:1", "to": "J2:1", "signal": "", "awg": "22", "color": "red", "current": 0.5, "voltage": 5.0})
        self.s.setdefault("conn", {"id": "J1", "series": "JST XH", "label": ""})
        self.status = {"simulate": ("Ready", "Pick a part, set the loads, press Analyse."),
                       "electronics": ("Ready", ""), "firmware": ("Ready", ""),
                       "parts": ("Ready", "Search, pick a part, then Insert into assembly."),
                       "wiring": ("Ready", "Add wires, then select two connector faces in the model and press Route wire.")}
        self.app = AppLink() if app_refresh else None
        self.bodies: list[str] = []
        self.serial = None
        self.lock = threading.RLock()
        self.ext_init()
        self.prep_init()
        if self.s.get("project"):
            try:
                self.board.open(self.s["project"])
            except Exception:
                pass
        self.write_all()

    # ------------------------------------------------------------------ persistence / panels
    def save(self):
        self.state_file.write_text(json.dumps(self.s, indent=1))

    def panel(self, name: str, rows: list[tuple]):
        """rows: (path, value) — value type picks the TSV kind."""
        lines = []
        for path, v in rows:
            if v is None:
                lines.append(f"{path}\tx\t")
            elif isinstance(v, bool):
                lines.append(f"{path}\tb\t{1 if v else 0}")
            elif isinstance(v, int):
                lines.append(f"{path}\ti\t{v}")
            elif isinstance(v, float):
                lines.append(f"{path}\tn\t{v!r}")
            else:
                lines.append(f"{path}\tt\t{esc(v)}")
        tmp = self.bridge / "panels" / f".{name}.tmp"
        tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
        os.replace(tmp, self.bridge / "panels" / f"{name}.tsv")

    def pre(self, entry: str, commands: list[tuple[str, dict]]):
        f = self.bridge / "pre" / f"{entry}.tsv"
        if commands:
            f.write_text("\n".join(f"{c}\t{json.dumps(a)}" for c, a in commands) + "\n", encoding="utf-8")
        elif f.exists():
            f.unlink()

    @staticmethod
    def rows(table: str, items: list[dict], keys: list[str], idkey: str | None = None) -> list[tuple]:
        out = []
        for i, it in enumerate(items):
            out.append((f"{table}/{i}/id", str(it.get(idkey, i)) if idkey else str(i)))
            for k in keys:
                v = it.get(k, "")
                out.append((f"{table}/{i}/{k}", v if isinstance(v, (int, float)) and not isinstance(v, bool) else ("" if v is None else str(v))))
        return out

    def write_all(self):
        with self.lock:
            self.write_simulate()
            self.write_electronics()
            self.write_firmware()
            self.write_project()
            self.write_calculate()
            self.write_parts()
            self.write_wiring()
            self.write_prep()

    def write_simulate(self):
        st = self.status["simulate"]
        rows = [("/status/state", st[0]), ("/status/message", st[1])]
        rows += self.rows("/bodies", [{"name": b, "volume": ""} for b in self.bodies], ["name", "volume"], "name")
        su = self.s["setup"]
        rows += [(f"/setup/{k}", float(su[k]) if k in ("fx", "fy", "fz", "mesh", "sf") else su[k]) for k in su]
        rows += self.rows("/runs", self.s["runs"], ["part", "verdict", "vm", "sf", "u", "material"], "job")
        self.panel("simulate", rows)
        body = self.s.get("body")
        self.pre("sim-run", [("file.export", {"path": "grant:bridge/outbox/sim-run.step", "format": "step", "bodies": [body]})] if body else [])
        run = next((r for r in self.s["runs"] if r["job"] == self.s.get("run")), self.s["runs"][-1] if self.s["runs"] else None)
        self.pre("sim-show", [("file.insert_mesh", {"path": f"grant:bridge/results/{run['job']}.glb",
                                                    "name": f"FEA {run['part']} {run['vm']} MPa", "up": "z"})] if run and run.get("glb") else [])
        shown = self.s.get("shown", [])
        self.pre("sim-clear", [("component.delete", {"component": c}) for c in shown])

    def write_electronics(self):
        st = self.status["electronics"]
        rows = [("/status/state", st[0]), ("/status/message", st[1])]
        b = self.s["board"]
        rows += [("/board/file", b["file"]), ("/board/width", float(b["width"])), ("/board/height", float(b["height"])),
                 ("/board/corner", float(b["corner"]))]
        boards, docs, bom = [], [], []
        if self.board.name:
            r = self.board.root
            boards = [{"file": p.relative_to(r).as_posix(), "checked": self.s.get("drc", {}).get(p.relative_to(r).as_posix(), "")}
                      for p in sorted(r.rglob("*.kicad_pcb"))]
            docs = [{"file": p.relative_to(r).as_posix()} for p in sorted(r.glob("0[345]_*.md")) + sorted(r.glob("pcb/*.md"))]
            for cand in ("bom.csv", "docs/bom.csv"):
                if (r / cand).exists():
                    import csv
                    import io
                    bom = list(csv.DictReader(io.StringIO((r / cand).read_text(encoding="utf-8"))))[:300]
                    break
        rows += self.rows("/boards", boards, ["file", "checked"], "file")
        rows += self.rows("/docs", docs, ["file"], "file")
        rows += self.rows("/bom", bom, ["ref", "description", "qty", "unit_cost", "supplier"])
        rows += self.csim_rows()
        self.panel("electronics", rows)
        sel = self.s.get("board_pick")
        step = self.bridge / "outbox" / "board.step"
        self.pre("elec-fit", [("file.insert_step", {"path": "grant:bridge/outbox/board.step"})] if sel and step.exists() else
                 ([("doc.open", {"path": str(self.board.root / sel)})] if sel and self.board.name else []))

    def write_firmware(self):
        st = self.status["firmware"]
        f = self.s["fw"]
        rows = [("/status/state", st[0]), ("/status/message", st[1]), ("/fw/dir", f["dir"]), ("/fw/env", f["env"]),
                ("/fw/port", f["port"]), ("/fw/baud", float(f["baud"])), ("/fw/send", "")]
        ports = []
        try:
            from serial.tools import list_ports
            ports = [{"device": p.device, "description": p.description} for p in list_ports.comports()]
        except Exception:
            pass
        rows += self.rows("/ports", ports, ["device", "description"], "device")
        rows += self.rows("/log", [{"line": x} for x in self.s["log"][-200:]], ["line"])
        self.panel("firmware", rows)

    def write_project(self):
        rows = []
        projects = sorted(p.name for p in self.board.workspace.iterdir() if p.is_dir() and (p / ".team").exists())
        rows += self.rows("/projects", [{"name": p} for p in projects], ["name"], "name")
        if self.board.name:
            st = self.board.state
            g = st.get("gates", {})
            reqs = quality.req_list(self.board.root)["requirements"]
            tr = quality.trace_matrix(self.board.root) if reqs else {}
            rows += [("/overview/project", self.board.name), ("/overview/stage", st.get("stage", "")),
                     ("/overview/spec", f"{st.get('spec_version')} {'locked' if st.get('spec_locked') else 'draft'}")]
            rows += [(f"/overview/{k.lower()}", g.get(k, {}).get("verdict", "not held").replace("_", " ")) for k in ("SRR", "PDR", "CDR", "PRR")]
            rows += [("/overview/coverage", f"{tr.get('design_coverage_pct', 0)} %"), ("/overview/verified", f"{tr.get('verified_pct', 0)} %")]
            links = json.loads((self.board.root / ".team" / "trace.json").read_text()) if (self.board.root / ".team" / "trace.json").exists() else []
            for q in reqs:
                v = [l for l in links if l["req"] == q["id"] and l["kind"] == "verification"]
                q["vv"] = "pass" if v and all(l["status"] in ("pass", "waived") for l in v) else ("fail" if any(l["status"] == "fail" for l in v) else "open")
            rows += self.rows("/requirements", reqs, ["id", "text", "target", "verification", "vv"], "id")
            findings = [{"gate": k, **f} for k, gv in g.items() for f in gv.get("findings", [])]
            rows += self.rows("/findings", findings, ["gate", "severity", "finding", "owner", "action"])
            fm = json.loads((self.board.root / ".team" / "fmea.json").read_text()) if (self.board.root / ".team" / "fmea.json").exists() else []
            rows += self.rows("/fmea", [{"id": x["id"], "item": x["item"], "mode": x["failure_mode"], "rpn": x["RPN"], "ap": x["AP"], "action": x["action"]} for x in fm],
                              ["id", "item", "mode", "rpn", "ap", "action"], "id")
            rk = json.loads((self.board.root / ".team" / "risks.json").read_text()) if (self.board.root / ".team" / "risks.json").exists() else []
            rows += self.rows("/risks", rk, ["id", "title", "level", "mitigation"], "id")
            rows += self.rows("/decisions", list(reversed(st.get("decisions", [])))[:100], ["t", "by", "decision"])
        else:
            rows += [("/overview/project", "No project yet — pick one below, or ask the Chief Engineer in the Assistant to start one.")]
        self.panel("project", rows)

    def write_calculate(self):
        cat = calcs.catalog()
        items = [{"name": c["name"], "summary": c["summary"]} for d in ("mech", "fits", "elec", "thermal") for c in cat["calculations"].get(d, [])]
        rows = self.rows("/catalog", items, ["name", "summary"], "name")
        cur = self.s.get("calc")
        rows.append(("/calc/inputs", self.s.get("calc_inputs", "")))
        if cur:
            c = next((x for d in cat["calculations"].values() for x in d if x["name"] == cur), None)
            if c:
                rows += self.rows("/inputs", [{"name": k, "about": v} for k, v in c["inputs"].items()], ["name", "about"], "name")
        res = self.s.get("calc_result") or {}
        rows += self.rows("/result", [{"name": k.replace("_", " "), "value": v if isinstance(v, (int, float)) else json.dumps(v) if not isinstance(v, str) else v}
                                      for k, v in res.items() if k not in ("ok", "calculation")], ["name", "value"])
        rows += self.gen_rows()
        self.panel("calculate", rows)

    # ------------------------------------------------------------------ requests
    def poll(self):
        reqs = sorted((self.bridge / "requests").glob("*.json"), key=lambda p: p.stat().st_mtime)
        for f in reqs:
            try:
                r = json.loads(f.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                continue
            shutil.move(str(f), str(self.bridge / "requests" / "done" / f.name))
            try:
                self.handle(r)
            except Exception as e:
                log("request failed:", r.get("entry"), e, traceback.format_exc())
            self.write_all()
            self.save()
            if self.app:
                threading.Thread(target=self.app.refresh, daemon=True).start()
        done = sorted((self.bridge / "requests" / "done").glob("*.json"))
        for old in done[:-200]:
            old.unlink(missing_ok=True)

    def handle(self, r: dict):
        e, p = r.get("entry", ""), r.get("params") or {}
        ev = p.get("ui_event", p) if isinstance(p, dict) else {}
        path, value, row = ev.get("path", ""), val(ev.get("value")), ev.get("row")
        log("request", e, path, value, row)
        if e == "sync":
            self.read_design()
            return
        panel = ev.get("panel", "")
        legacy_set = {"sim-set": "simulate", "elec-set": "electronics", "fw-set": "firmware", "calc-set": "calculate"}
        if e == "set" or e in legacy_set:
            panel = legacy_set.get(e, panel)
            key = path.rstrip("/").split("/")[-1]
            if panel == "calculate" and path.startswith("/gen/"):
                self.s["gen"][key] = value or ""
                return
            if panel == "electronics" and path.startswith("/csim/"):
                self.s["csim"][key] = value or ""
                return
            if panel == "calculate":
                self.s["calc_inputs"] = value or ""
                return
            if panel == "wiring":
                self.wiring_set(path, key, value)
                return
            if hasattr(self, f"{panel}_set"):
                getattr(self, f"{panel}_set")(path, key, value)
                return
            target = {"simulate": self.s["setup"], "electronics": self.s["board"], "firmware": self.s["fw"], "parts": self.s["find"]}.get(panel)
            if target is not None and key in target:
                target[key] = value
            return
        if e == "pick":
            route = {("simulate", "/bodies"): "sim-body", ("simulate", "/runs"): "sim-pick", ("electronics", "/boards"): "elec-pick",
                     ("electronics", "/docs"): "doc-open", ("firmware", "/ports"): "fw-port", ("project", "/projects"): "proj-pick",
                     ("calculate", "/catalog"): "calc-pick", ("parts", "/results"): "parts-pick",
                     ("wiring", "/wires"): "wire-pick", ("wiring", "/connectors"): "conn-pick",
                     ("calculate", "/generators"): "gen-pick", ("electronics", "/circuits"): "csim-pick"}
            e = route.get((panel, path.rstrip("/")), "")
            if not e and hasattr(self, f"on_{panel}_pick"):
                r["_table"] = path.rstrip("/")
                e = f"{panel}-pick"
            if not e:
                log("pick from an unknown table", panel, path)
                return
        getattr(self, "on_" + e.replace("-", "_"), lambda *_: log("no handler for", e))(r, row, value)

    def read_design(self):
        f = self.bridge / "design.json"
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
            res = d.get("result") or {}
            self.bodies = [b["name"] for b in res.get("bodies", []) if b.get("visible", True) and not b["name"].startswith("band ")]
        except Exception:
            self.bodies = []

    # ------------------------------------------------------------------ simulation
    def on_sim_body(self, r, row, value):
        self.s["body"] = row
        self.status["simulate"] = ("Ready", f"{row} selected. Set the loads, then press Analyse.")

    def on_sim_pick(self, r, row, value):
        self.s["run"] = row

    def on_sim_run(self, r, row, value):
        step = self.bridge / "outbox" / "sim-run.step"
        if not self.s.get("body"):
            self.status["simulate"] = ("Needs a part", "Press Refresh, then pick the part to analyse in the Body list.")
            return
        if not step.exists():
            self.status["simulate"] = ("No geometry", "The part was not exported. Press Refresh, pick the part again, then Analyse.")
            return
        job = r.get("job", str(int(time.time())))
        proj = self.board.root if self.board.name else self.bridge / "results"
        wd = proj / "exports" / f"fea_{re.sub(r'[^A-Za-z0-9_-]+', '_', self.s['body'])}_{job.split('-')[0]}"
        wd.mkdir(parents=True, exist_ok=True)
        shutil.move(str(step), str(wd / "part.step"))
        su = dict(self.s["setup"])
        self.status["simulate"] = ("Running", f"Analysing {self.s['body']} in {su['material']}…")
        body = self.s["body"]

        def work():
            try:
                res = fea.fea_static(str(wd / "part.step"), su["material"], su["fixed"], su["load_side"],
                                     [float(su["fx"] or 0), float(su["fy"] or 0), float(su["fz"] or 0)],
                                     mesh_size_mm=float(su["mesh"]) or None, workdir=str(wd),
                                     safety_factor_target=float(su["sf"] or 2))
                with self.lock:
                    if not res.get("ok"):
                        self.status["simulate"] = ("Failed", res.get("error", "") + (" — " + res["install"] if res.get("install") else ""))
                    else:
                        field = json.loads((wd / "field.json").read_text())
                        legend = stress_glb(field, self.bridge / "results" / f"{job}.glb")
                        self.s["runs"].append({"job": job, "part": body, "verdict": res["verdict"], "vm": res["max_von_mises_MPa"],
                                               "sf": res["safety_factor"], "u": res["max_displacement_mm"], "material": su["material"],
                                               "glb": True, "dir": str(wd), "legend": legend})
                        self.s["run"] = job
                        self.status["simulate"] = (res["verdict"].title(), f"{body}: peak {res['max_von_mises_MPa']} MPa, safety factor "
                                                   f"{res['safety_factor']}, deflection {res['max_displacement_mm']} mm. Press Show stress in model.")
                    self.write_all()
                    self.save()
            except Exception as ex:
                log(traceback.format_exc())
                self.status["simulate"] = ("Failed", str(ex))
                self.write_all()
            if self.app:
                self.app.refresh()
        threading.Thread(target=work, daemon=True).start()

    def on_sim_show(self, r, row, value):
        for res in r.get("pre") or []:
            if res.get("ok") and isinstance(res.get("result"), dict):
                comp = res["result"].get("component_name") or res["result"].get("component")
                if comp:
                    self.s.setdefault("shown", []).append(comp)
        self.status["simulate"] = ("Shown", "Stress bands are in the model as a component; Remove results takes them out.")

    def on_sim_clear(self, r, row, value):
        self.s["shown"] = []
        self.status["simulate"] = ("Ready", "Results removed from the model.")

    # ------------------------------------------------------------------ electronics
    def _proj(self) -> Path | None:
        return self.board.root if self.board.name else None

    def on_elec_outline(self, r, row, value):
        if not self._proj():
            self.status["electronics"] = ("No project", "Open a project in the Project panel first.")
            return
        b = self.s["board"]
        res = kicad.kicad_board_outline(str(self._proj() / b["file"]), float(b["width"]), float(b["height"]), float(b["corner"]))
        self.status["electronics"] = ("Board created", f"{b['file']}: {b['width']} × {b['height']} mm with M3 mounting holes.") if res["ok"] \
            else ("Failed", res.get("error", ""))

    def on_elec_pick(self, r, row, value):
        self.s["board_pick"] = row
        step = self.bridge / "outbox" / "board.step"
        step.unlink(missing_ok=True)
        if self._proj() and row:
            res = kicad.kicad_export(str(self._proj() / row), "step", str(step))
            if not res.get("ok"):
                self.status["electronics"] = ("Selected", f"{row}. KiCad isn't installed, so Fit board in model opens it as its own design.")
            else:
                self.status["electronics"] = ("Selected", f"{row} is ready to fit into the model.")

    def _board(self) -> str | None:
        if not (self._proj() and self.s.get("board_pick")):
            self.status["electronics"] = ("Pick a board", "Select a board in the list first.")
            return None
        return str(self._proj() / self.s["board_pick"])

    def on_elec_open(self, r, row, value):
        f = self._board()
        if not f:
            return
        exe = find_program("kicad", "kicad.exe", env_var="KICAD") or next(
            (x for x in (r"C:\Program Files\KiCad\9.0\bin\kicad.exe", r"C:\Program Files\KiCad\8.0\bin\kicad.exe") if Path(x).exists()), None)
        if not exe:
            self.status["electronics"] = ("KiCad missing", "Install KiCad 9 from kicad.org.")
            return
        subprocess.Popen([exe, f], **NO_WINDOW)
        self.status["electronics"] = ("Opened", "KiCad is open. Save there, then press Refresh.")

    def on_elec_drc(self, r, row, value):
        f = self._board()
        if f:
            res = kicad.kicad_drc(f)
            ok = res.get("ok")
            self.s.setdefault("drc", {})[self.s["board_pick"]] = "passed" if ok else "problems"
            self.status["electronics"] = ("Rules check passed" if ok else "Rules check", res.get("error") or (res.get("report", "")[-400:] or "done"))

    def on_elec_gerbers(self, r, row, value):
        f = self._board()
        if f:
            a, b = kicad.kicad_export(f, "gerbers"), kicad.kicad_export(f, "drill")
            self.status["electronics"] = ("Files written", f"Gerbers and drill files in {a.get('output')}") if a.get("ok") and b.get("ok") \
                else ("Failed", a.get("error") or b.get("error") or "see engine log")

    def on_elec_fit(self, r, row, value):
        self.status["electronics"] = ("Fitted", "The board is in the model. Check clearances with Inspect › Interference.")

    def on_doc_open(self, r, row, value):
        if self._proj() and row:
            open_path(self._proj() / row)

    # ------------------------------------------------------------------ firmware
    def _fw_dir(self) -> Path | None:
        if not self._proj():
            self.status["firmware"] = ("No project", "Open a project in the Project panel first.")
            return None
        return self._proj() / self.s["fw"]["dir"]

    def _stream(self, cmd, cwd, label):
        self.status["firmware"] = ("Running", label)
        self.s["log"].append(f"$ {' '.join(cmd)}")

        def work():
            try:
                p = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                     encoding="utf-8", errors="replace", **NO_WINDOW)
                last = time.time()
                for line in p.stdout:
                    with self.lock:
                        self.s["log"] = (self.s["log"] + [line.rstrip()])[-400:]
                    if time.time() - last > 2:
                        last = time.time()
                        self.write_firmware()
                p.wait()
                self.status["firmware"] = ("Done" if p.returncode == 0 else "Failed", f"{label}: exit {p.returncode}")
            except FileNotFoundError as ex:
                self.status["firmware"] = ("Failed", str(ex))
            self.write_firmware()
            self.save()
            if self.app:
                self.app.refresh()
        threading.Thread(target=work, daemon=True).start()

    def _pio(self, args, label):
        d = self._fw_dir()
        if not d:
            return
        pio = find_program("pio", "platformio", env_var="PIO")
        if not pio:
            self.status["firmware"] = ("PlatformIO missing", "Install it once: python -m pip install platformio (the installer can do this).")
            return
        env = self.s["fw"]["env"]
        self._stream([pio, *args] + (["-e", env] if env and "test" not in args else []), d, label)

    def on_fw_new(self, r, row, value):
        d = self._fw_dir()
        if d:
            res = firmware.pio_new(str(d), "esp32-s3")
            self.status["firmware"] = ("Created", f"PlatformIO project in {self.s['fw']['dir']} (ESP32-S3).") if res["ok"] else ("Failed", str(res))

    def on_fw_build(self, r, row, value):
        self._pio(["run"], "Build")

    def on_fw_test(self, r, row, value):
        self._pio(["test", "-e", "native"], "Unit tests")

    def on_fw_upload(self, r, row, value):
        self._close_serial()
        port = self.s["fw"]["port"]
        self._pio(["run", "-t", "upload"] + (["--upload-port", port] if port else []), "Upload")

    def on_fw_port(self, r, row, value):
        self.s["fw"]["port"] = row or ""

    def on_fw_open(self, r, row, value):
        d = self._fw_dir()
        if d:
            d.mkdir(parents=True, exist_ok=True)
            code = find_program("code", "code.cmd")
            if code:
                subprocess.Popen([code, str(d)], **NO_WINDOW)
            else:
                open_path(d)
            self.status["firmware"] = ("Opened", "Edit the code, save, then Build.")

    def _close_serial(self):
        s, self.serial = self.serial, None
        if s:
            try:
                s.close()
            except Exception:
                pass

    def on_fw_monitor(self, r, row, value):
        if self.serial:
            self._close_serial()
            self.status["firmware"] = ("Monitor stopped", "")
            return
        try:
            import serial
        except ImportError:
            self.status["firmware"] = ("Monitor unavailable", "The engine needs pyserial.")
            return
        f = self.s["fw"]
        if not f["port"]:
            self.status["firmware"] = ("Pick a port", "Select the board's port in the list.")
            return
        try:
            ser = serial.Serial(f["port"], int(float(f["baud"] or 115200)), timeout=0.2)
        except Exception as ex:
            self.status["firmware"] = ("Monitor failed", str(ex))
            return
        self.serial = ser
        self.status["firmware"] = ("Monitoring", f"{f['port']} at {f['baud']} baud. Press Monitor again to stop.")

        def reader():
            buf, last = b"", time.time()
            while self.serial is ser:
                try:
                    buf += ser.read(256)
                except Exception:
                    break
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    with self.lock:
                        self.s["log"] = (self.s["log"] + [line.decode(errors="replace").rstrip("\r")])[-400:]
                if time.time() - last > 1.5:
                    last = time.time()
                    self.write_firmware()
                    if self.app:
                        self.app.refresh()
        threading.Thread(target=reader, daemon=True).start()

    def on_fw_send(self, r, row, value):
        if self.serial and value:
            self.serial.write((str(value) + "\n").encode())
            self.s["log"].append(f"> {value}")

    # ------------------------------------------------------------------ project
    def on_proj_pick(self, r, row, value):
        if row:
            self.board.open(row)
            self.s["project"] = row

    def on_proj_package(self, r, row, value):
        if self._proj():
            res = report.design_package(self._proj())
            if res.get("ok"):
                open_path(self._proj() / res["file"])

    def on_proj_folder(self, r, row, value):
        open_path(self._proj() or self.board.workspace)

    # ------------------------------------------------------------------ calculate
    def on_calc_pick(self, r, row, value):
        self.s["calc"] = row
        self.s["calc_result"] = None

    def on_calc_run(self, r, row, value):
        name = self.s.get("calc")
        if not name:
            self.s["calc_result"] = {"error": "Pick a calculation first."}
            return
        inputs = {}
        for part in re.split(r"[,;\n]+", self.s.get("calc_inputs") or ""):
            if "=" in part:
                k, v = part.split("=", 1)
                v = v.strip()
                try:
                    inputs[k.strip()] = json.loads(v)
                except json.JSONDecodeError:
                    inputs[k.strip()] = v
        self.s["calc_result"] = calcs.run(name, inputs)

    # ------------------------------------------------------------------ parts library
    def write_parts(self):
        st = self.status["parts"]
        f = self.s["find"]
        rows = [("/status/state", st[0]), ("/status/message", st[1]), ("/find/q", f.get("q") or ""), ("/find/category", f.get("category") or "All")]
        try:
            found = parts.search(f.get("q") or "", "" if (f.get("category") or "All") == "All" else f["category"], limit=150)
        except Exception as ex:
            found = []
            rows[1] = ("/status/message", f"Library search failed: {ex}")
        rows += self.rows("/results", found, ["name", "category", "size"], "id")
        cur = next((r for r in found if r["id"] == self.s.get("part")), None) or self._part_record(self.s.get("part"))
        if cur:
            rows += [("/detail/name", cur["name"]), ("/detail/size", cur.get("size") or "see model"), ("/detail/mount", cur.get("mount") or ""),
                     ("/detail/source", {"standard": "Set by its standard", "datasheet": "From the maker's drawing",
                                         "typical": "Typical module size (±1 mm between makers)"}.get(cur.get("source"), cur.get("source", ""))),
                     ("/detail/desc", cur.get("desc") or ""), ("/detail/family", cur.get("family") or "")]
        self.panel("parts", rows)
        ready = self.bridge / "outbox" / "part.step"
        self.pre("parts-insert", [("file.insert_step", {"path": "grant:bridge/outbox/part.step", "name": cur["name"] if cur else "Part"})]
                 if cur and ready.exists() else [])

    @staticmethod
    def _part_record(pid):
        if not pid:
            return None
        if pid.startswith("kicad:"):
            return next((r for r in parts.kicad_index() if r["id"] == pid), None)
        p = parts.part(pid)
        return p.record() if p else None

    def on_parts_pick(self, r, row, value):
        self.s["part"] = row
        out = self.bridge / "outbox" / "part.step"
        out.unlink(missing_ok=True)
        res = parts.step_for(row) if row else {"ok": False, "error": "nothing selected"}
        if res.get("ok"):
            shutil.copyfile(res["path"], out)
            rec = res.get("record") or {}
            self.status["parts"] = ("Ready to insert", f"{rec.get('name', row)} — press Insert into assembly.")
        else:
            self.status["parts"] = ("Could not build part", res.get("error", "")[-300:])

    def on_parts_insert(self, r, row, value):
        if not (self.bridge / "outbox" / "part.step").exists():
            self.status["parts"] = ("Pick a part", "Select a part in the list first.")
            return
        rec = self._part_record(self.s.get("part")) or {}
        self.status["parts"] = ("Inserted", f"{rec.get('name', 'Part')} is in the design at the origin; move it into place.")
        if self.board.name:   # keep a record of what went into the project
            used = self.board.root / "docs" / "parts_used.csv"
            used.parent.mkdir(parents=True, exist_ok=True)
            new = not used.exists()
            with used.open("a", encoding="utf-8") as fh:
                if new:
                    fh.write("time,part,category,id\n")
                fh.write(f"{time.strftime('%Y-%m-%d %H:%M')},\"{rec.get('name', '')}\",{rec.get('category', '')},{rec.get('id', '')}\n")

    def on_parts_kicad(self, r, row, value):
        items = parts.kicad_index(refresh=True)
        if items:
            self.status["parts"] = ("KiCad models found", f"{len(items)} KiCad 3D models added to the search (category KiCad components).")
        else:
            self.status["parts"] = ("No KiCad models", "Install KiCad from kicad.org (its 3D models are found by themselves), "
                                                       f"or copy a 3dmodels folder to {parts.library_dir() / 'kicad-3dmodels'}.")

    def on_parts_folder(self, r, row, value):
        open_path(parts.library_dir())

    # ------------------------------------------------------------------ wiring harness
    def _hroot(self) -> Path:
        return self.board.root if self.board.name else self.bridge / "scratch"

    def app_run(self, commands: list[dict], timeout: float = 20.0):
        """Ask the app to run commands on the open design (Mechatronics Studio runs an allowlist of
        route and placement commands for the engine). None when no app answered."""
        req = self.bridge / "app" / "requests"
        rep = self.bridge / "app" / "replies"
        req.mkdir(parents=True, exist_ok=True)
        rep.mkdir(parents=True, exist_ok=True)
        rid = f"r{int(time.time() * 1000)}"
        tmp = req / f".{rid}.tmp"
        tmp.write_text(json.dumps({"id": rid, "commands": commands}))
        os.replace(tmp, req / f"{rid}.json")
        end = time.time() + timeout
        while time.time() < end:
            f = rep / f"{rid}.json"
            if f.exists():
                try:
                    data = json.loads(f.read_text())
                except json.JSONDecodeError:
                    time.sleep(0.05)
                    continue
                f.unlink(missing_ok=True)
                return data.get("results", [])
            time.sleep(0.1)
        (req / f"{rid}.json").unlink(missing_ok=True)
        return None

    def wiring_set(self, path, key, value):
        root = self._hroot()
        if path.startswith("/new/"):
            self.s["wire_new"][key] = value
        elif path.startswith("/conn/"):
            self.s["conn"][key] = value
            if key in ("series", "label") and self.s["conn"].get("id"):
                res = harness.set_connector(root, self.s["conn"]["id"], self.s["conn"]["series"] if key == "series" else None,
                                            value if key == "label" else None)
                if not res["ok"]:
                    self.status["wiring"] = ("Connector not changed", res["error"])
        elif path.startswith("/settings/"):
            h = harness.load(root)
            if key in h["settings"]:
                h["settings"][key] = value if key == "insulation" else float(value or 0)
                harness.save(root, h)

    def write_wiring(self):
        root = self._hroot()
        h = harness.load(root)
        st = self.status["wiring"]
        nw, cn = self.s["wire_new"], self.s["conn"]
        rows = [("/status/state", st[0]), ("/status/message", st[1])]
        rows += [(f"/new/{k}", float(v) if k in ("current", "voltage") else str(v)) for k, v in nw.items()]
        rows += [("/conn/id", cn["id"]), ("/conn/series", cn["series"]), ("/conn/label", cn.get("label", ""))]
        rows += [(f"/settings/{k}", v if k == "insulation" else float(v)) for k, v in h["settings"].items()]
        issues = harness.check(root)
        worst = {}
        for i in issues:
            for wid in str(i["wire"]).split(", "):
                worst.setdefault(wid, i["severity"])
        s = h["settings"]
        wl = []
        for w in h["wires"]:
            L = w.get("length_mm")
            wl.append({"id": w["id"], "from": w["from"], "to": w["to"], "signal": w.get("signal", ""), "awg": str(w["awg"]), "color": w["color"],
                       "current": f"{w.get('current_a', 0):g} A", "length": "" if L is None else f"{L:.0f} mm",
                       "cut": "" if L is None else f"{L * (1 + s['slack_pct'] / 100) + 2 * s['end_allow_mm']:.0f} mm",
                       "check": worst.get(w["id"], worst.get(w.get("route", ""), "ok"))})
        rows += self.rows("/wires", wl, ["from", "to", "signal", "awg", "color", "current", "length", "cut", "check"], "id")
        rows += self.rows("/connectors", [{"id": k, **v} for k, v in sorted(h["connectors"].items())], ["series", "label", "pins"], "id")
        rows += self.rows("/checks", issues, ["severity", "wire", "message"])
        self.panel("wiring", rows)
        self.pre("wire-route", [("selection.get", {}), ("inspect.measure", {}), ("route.list", {})])
        self.pre("wire-3d", [("route.list", {})])

    def on_wire_pick(self, r, row, value):
        self.s["wire"] = row

    def on_conn_pick(self, r, row, value):
        if row:
            c = harness.load(self._hroot())["connectors"].get(row, {})
            self.s["conn"] = {"id": row, "series": c.get("series", "JST XH"), "label": c.get("label", "")}

    def on_wire_add(self, r, row, value):
        n = self.s["wire_new"]
        res = harness.add_wire(self._hroot(), n["from"], n["to"], n.get("signal", ""), int(float(n.get("awg") or 22)), n.get("color", "red"),
                               float(n.get("current") or 0), float(n.get("voltage") or 0))
        if res["ok"]:
            w = res["wire"]
            self.s["wire"] = w["id"]
            self.status["wiring"] = ("Wire added", f"{w['id']} {w['from']} → {w['to']}. Select two faces in the model, then Route wire.")
            for k in ("from", "to"):          # next pin
                c, _, p = n[k].partition(":")
                if p.isdigit():
                    n[k] = f"{c}:{int(p) + 1}"
        else:
            self.status["wiring"] = ("Not added", res["error"])

    def on_wire_del(self, r, row, value):
        if self.s.get("wire") and harness.delete_wire(self._hroot(), self.s["wire"])["ok"]:
            self.status["wiring"] = ("Deleted", f"{self.s['wire']} removed (its route stays in the model until you delete it).")
            self.s["wire"] = None

    @staticmethod
    def _pre_result(r, command):
        for x in r.get("pre") or []:
            if x.get("command") == command and x.get("ok"):
                return as_json(x.get("result"))
        return None

    def on_wire_route(self, r, row, value):
        root = self._hroot()
        h = harness.load(root)
        wid = self.s.get("wire")
        w = next((x for x in h["wires"] if x["id"] == wid), None)
        if not w:
            self.status["wiring"] = ("Pick a wire", "Select the wire to route in the Wires list (wires between the same two connectors route together).")
            return
        sel = self._pre_result(r, "selection.get") or {}
        picks = [i for i in sel.get("items", []) if i.get("point") and i.get("occurrence_path") is not None]
        if len(picks) < 2:
            self.status["wiring"] = ("Select the ends", "Click the start face (a connector), Ctrl-click the end face, then Route wire. "
                                                         "Select more faces in between to route through them.")
            return
        ca, cb = w["from"].split(":")[0], w["to"].split(":")[0]
        group = [x["id"] for x in h["wires"] if {x["from"].split(":")[0], x["to"].split(":")[0]} == {ca, cb}]
        ins = h["settings"]["insulation"]
        od = harness.bundle_od([harness.wire_od(x["awg"], ins) for x in h["wires"] if x["id"] in group])
        need = harness.MIN_BEND_X_OD.get(ins, 6) * od
        first, last = picks[0], picks[-1]
        normal = lambda it: (it.get("surface") or {}).get("normal") if (it.get("surface") or {}).get("type") == "plane" else None
        if len(picks) == 2:
            meas = self._pre_result(r, "inspect.measure") or {}
            existing = [x.get("points", []) for n, x in h["routes"].items()]
            plan = harness.plan_route(first["point"], last["point"], meas.get("bodies", []), normal(first), normal(last),
                                      h["settings"]["clearance_mm"], h["settings"]["grid_mm"], od, existing, min_radius=need)
            pts = plan["points"]
            note = "" if plan["ok"] else plan.get("note", "")
            pa, pb = first["occurrence_path"], last["occurrence_path"]
            common = [a for a, b in zip(pa, pb) if a == b] or pa
            occs = [pa] + [common] * (len(pts) - 2) + [pb]
        else:
            pts = [p["point"] for p in picks]
            occs = [p["occurrence_path"] for p in picks]
            note = ""
        radii = harness.corner_radii(pts, need)
        anchors = []
        for k, (p, o) in enumerate(zip(pts, occs)):
            a = {"occurrence": o, "point": [round(v, 4) for v in p]}
            if 0 < k < len(pts) - 1:
                a.update({"radius": round(radii[k - 1], 2), "round": True})
            anchors.append(a)
        radius_used = min(radii) if radii else 0.0
        name = f"{ca}–{cb}"
        res = self.app_run(([{"command": "route.delete", "params": {"route": name}}] if name in h["routes"] else [])
                           + [{"command": "route.create", "params": {"anchors": anchors, "name": name, "od": round(od, 2)}},
                              {"command": "route.list", "params": {}}])
        harness.record_route(root, name, pts, radius_used if len(pts) > 2 else 0.0, group)
        if res is None:
            self.status["wiring"] = ("Planned", f"{name}: {harness.polyline_length(pts, radius_used):.0f} mm. Mechatronics Studio lays it "
                                                "in the model; this Mechatronics Studio has no engine link, so only the length is recorded.")
            return
        bad = [x for x in res if not x.get("ok")]
        if bad and not (len(bad) == 1 and "route.delete" in json.dumps(res[:1])):
            self.status["wiring"] = ("Route not laid", bad[-1].get("error", "")[-300:])
            return
        listed = as_json(res[-1].get("result")) if res and res[-1].get("ok") else None
        if listed:
            harness.update_from_route_list(root, listed)
        L = next((x.get("length_mm") for x in harness.load(root)["wires"] if x["id"] == wid), None)
        self.status["wiring"] = ("Routed", f"{name}: {len(group)} wire{'s' if len(group) > 1 else ''}, {L:.0f} mm, bundle Ø{od:.1f} mm, "
                                           f"bend radius {radius_used:.1f} mm. {note}".strip())

    def on_wire_3d(self, r, row, value):
        root = self._hroot()
        listed = self._pre_result(r, "route.list")
        if listed:
            harness.update_from_route_list(root, listed)
        h = harness.load(root)
        out = self.bridge / "results" / "harness.glb"
        n = harness.tube_glb(h["routes"], h["wires"], out, h["settings"]["insulation"])
        if not n:
            self.status["wiring"] = ("Nothing to show", "Route some wires first.")
            return
        cmds = [{"command": "component.delete", "params": {"component": c}} for c in self.s.get("wire_meshes", [])]
        cmds.append({"command": "file.insert_mesh", "params": {"path": str(out), "name": "Harness wires", "up": "z"}})
        res = self.app_run(cmds)
        if res is None:
            self.status["wiring"] = ("Wires made", f"{out} (insert it with Insert › Mesh; this Mechatronics Studio has no engine link).")
            return
        last = res[-1] if res else {}
        if last.get("ok"):
            got = as_json(last.get("result")) or {}
            comp = got.get("component_name") if isinstance(got, dict) else None
            self.s["wire_meshes"] = [comp] if comp else []
            self.status["wiring"] = ("Wires shown", f"{n} wires/bundles drawn in their colours as component 'Harness wires'.")
        else:
            self.status["wiring"] = ("Wires not shown", last.get("error", "")[-300:])

    def on_wire_docs(self, r, row, value):
        res = harness.documents(self._hroot())
        open_path(Path(res["folder"]) / "harness.html")
        self.status["wiring"] = ("Documents written", f"Cut list, BOM, connection diagram and checks in {res['folder']} ({res['issues']} issues).")

    # ------------------------------------------------------------------ loop
    def serve(self, interval: float = 0.3, parent: int = 0):
        """Answer the panels; with `parent` (the app's process id) only as long as that runs."""
        log(f"engine watching {self.bridge}")
        lock = self.bridge / "engine.lock"
        lock.write_text(str(os.getpid()))
        gone = parent_gone(parent) if parent else (lambda: False)
        while True:
            if gone():
                log("engine stops: the app has closed")
                try:
                    if lock.read_text().strip() == str(os.getpid()):
                        lock.unlink()
                except OSError:
                    pass
                return
            try:
                self.poll()
            except Exception:
                log(traceback.format_exc())
            time.sleep(interval)


def open_path(p: Path):
    try:
        if platform.system() == "Windows":
            os.startfile(str(p))  # type: ignore[attr-defined]
        elif platform.system() == "Darwin":
            subprocess.Popen(["open", str(p)])
        else:
            subprocess.Popen(["xdg-open", str(p)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception as e:
        log("could not open", p, e)


def parent_gone(pid: int):
    """A function that says whether process `pid` has ended. It holds the process itself, so a later
    program with the same id is not mistaken for it."""
    if os.name != "nt":
        return lambda: os.getppid() != pid
    import ctypes
    from ctypes import wintypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.argtypes, k.OpenProcess.restype = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD], wintypes.HANDLE
    k.WaitForSingleObject.argtypes, k.WaitForSingleObject.restype = [wintypes.HANDLE, wintypes.DWORD], wintypes.DWORD
    handle = k.OpenProcess(0x00100000, False, pid)      # SYNCHRONIZE: only to see it end
    if not handle:
        return lambda: True
    return lambda: k.WaitForSingleObject(handle, 0) == 0


def claim_bridge(bridge: Path, wait: float = 3.0):
    """The open file that makes this process the bridge's only engine, or None when another engine has
    it. The app and the Assistant both start an engine, often at the same moment, and two would carry
    out every request twice. The system frees the claim when the process ends, also after a crash;
    `wait` covers an engine that is just ending."""
    bridge.mkdir(parents=True, exist_ok=True)
    f = (bridge / "engine.claim").open("a+b")
    end = time.monotonic() + wait
    while True:
        try:
            if os.name == "nt":
                import msvcrt
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return f
        except OSError:
            if time.monotonic() >= end:
                f.close()
                return None
            time.sleep(0.2)


def engine_running(bridge: Path) -> bool:
    lock = bridge / "engine.lock"
    if not lock.exists():
        return False
    try:
        pid = int(lock.read_text())
    except ValueError:
        return False
    if platform.system() == "Windows":
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}"], capture_output=True, text=True, **NO_WINDOW).stdout
        return str(pid) in out
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def ensure_engine(cfg: dict | None = None, parent: int = 0):
    """Start the engine in the background if it isn't running (used by the Assistant agent). With
    `parent` it ends when that process does."""
    cfg = cfg or load_config()
    bridge = Path(os.path.expanduser(cfg.get("bridge", "~/mstudio-team/bridge")))
    if engine_running(bridge):
        return
    py = Path(sys.executable)
    if py.name.lower() == "python.exe" and (py.parent / "pythonw.exe").exists():
        py = py.parent / "pythonw.exe"
    kw = {"creationflags": 0x00000008 | 0x08000000} if os.name == "nt" else {"start_new_session": True}
    subprocess.Popen([str(py), "-m", "team_agent", "engine", *(["--parent", str(parent)] if parent else [])], cwd=str(ROOT), stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, **kw)


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(prog="mstudio-agent engine")
    ap.add_argument("--bridge", default=None)
    ap.add_argument("--no-app-refresh", action="store_true")
    ap.add_argument("--parent", type=int, default=0)
    a = ap.parse_args(argv)
    bridge = Path(os.path.expanduser(a.bridge or load_config().get("bridge", "~/mstudio-team/bridge")))
    claim = claim_bridge(bridge)
    if claim is None:
        log("another engine already serves", bridge)
        return
    with claim:
        Engine(bridge, app_refresh=not a.no_app_refresh).serve(parent=a.parent)
