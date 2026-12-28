"""Workbench tool registry: every engineering tool the team can call, grouped for per-agent access.

Paths given by agents are relative to the active project folder (absolute paths must lie inside it).
"""
from __future__ import annotations

import re
import json
import shlex
import subprocess
import os
import sys
from pathlib import Path
from typing import Callable

from . import calcs, circuits, fasteners, generators, harness, parts, preproc, cfd, cost, fea, firmware, kicad, materials, quality, report, ros2, spice
from .common import ToolSpec, clip, obj, resolve_in

HERE = Path(__file__).resolve().parent
LIBRARY = HERE.parent / "hardware_library"

S = {"type": "string"}
N = {"type": "number"}
B = {"type": "boolean"}
I = {"type": "integer"}
SEL = {"description": "'x_min'|'x_max'|'y_min'|'y_max'|'z_min'|'z_max' or [xmin,ymin,zmin,xmax,ymax,zmax] mm",
       "anyOf": [{"type": "string"}, {"type": "array", "items": N, "minItems": 6, "maxItems": 6}]}
VEC3 = {"type": "array", "items": N, "minItems": 3, "maxItems": 3}


def ratings(query: str, limit: int = 3) -> list[dict]:
    """The rows of the hardware sheets for the part numbers in `query` ("MG996R servo"): torque, voltage, current."""
    wanted = [w for w in re.findall(r"[a-z0-9]{4,}", query.lower()) if re.search(r"\d", w) and re.search(r"[a-z]", w)]
    found = []
    for sheet in sorted(LIBRARY.glob("*.md")) if wanted else []:
        head: list[str] = []
        for line in sheet.read_text(encoding="utf-8").splitlines():
            if not line.startswith("|"):
                head = []
                continue
            cells = [c.strip(" *") for c in line.strip().strip("|").split("|")]
            if not head:
                head = cells
            elif any(w in re.sub(r"[^a-z0-9]", "", cells[0].lower()) for w in wanted):
                found.append({k: v for k, v in zip(head, cells) if v} | {"sheet": sheet.name})
    return found[:limit]


def parts_search(query: str = "", category: str = "", limit: int = 25) -> dict:
    found, left_out = parts.nearest(query, category, int(limit or 25))
    out = {"ok": True, "parts": [{k: r.get(k) for k in ("id", "name", "category", "size", "mount", "source", "desc", "pins")}
                                 for r in found]}
    known = ratings(str(query))
    if known:
        out["ratings"] = known
    if left_out:
        out["note"] = "No part matches every word; nearest matches, without: " + ", ".join(left_out)
    elif not found:
        out["note"] = "The library has no such part. Try one or two words, such as 'buck converter'."
    return out


def build_workbench_tools(project_root: Callable[[], Path]) -> list[ToolSpec]:
    def P(rel: str) -> str:
        return str(resolve_in(project_root(), rel))

    def systems_calc(args: str) -> dict:
        import contextlib
        import io as _io
        from . import systems_calc as sc
        argv = shlex.split(args)
        if "--json" not in argv and "-h" not in argv and "--help" not in argv:
            argv.append("--json")
        buf = _io.StringIO()
        try:
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
                sc.main(argv)
        except SystemExit:
            pass
        out = buf.getvalue().strip()
        try:
            return json.loads(out)
        except json.JSONDecodeError:
            if argv and argv[0][:1] != "-" and "-h" not in argv and "--help" not in argv:
                return {"ok": False, "error": clip(out), "options": systems_calc(argv[0] + " --help").get("output", "")}
            return {"ok": "usage:" in out and ("-h" in argv or "--help" in argv), "output": clip(out)}

    def library_list() -> dict:
        return {"sheets": sorted(f.name for f in LIBRARY.glob("*.md"))}

    def library_read(name: str) -> dict:
        f = LIBRARY / Path(name).name
        return {"text": clip(f.read_text(encoding="utf-8"), 20000)} if f.exists() else \
            {"ok": False, "error": f"no sheet '{name}'", **library_list()}

    def run_python(code: str, timeout_s: int = 120) -> dict:
        wd = project_root() / "analysis"
        wd.mkdir(parents=True, exist_ok=True)
        py = sys.executable if not getattr(sys, "frozen", False) else (
            __import__("workbench.common", fromlist=["find_program"]).find_program("python", "py", env_var="MSTUDIO_PYTHON"))
        if not py:
            return {"ok": False, "error": "No Python found for analysis scripts. Install Python 3 (python.org) or set MSTUDIO_PYTHON."}
        try:
            from .common import NO_WINDOW
            p = subprocess.run([py, "-c", code], cwd=wd, capture_output=True, text=True,
                               encoding="utf-8", errors="replace", env={**os.environ, "PYTHONUTF8": "1"},
                               timeout=max(1, min(timeout_s, 900)), **NO_WINDOW)
        except subprocess.TimeoutExpired:
            return {"ok": False, "error": f"timeout {timeout_s}s"}
        return {"ok": p.returncode == 0, "stdout": clip(p.stdout), "stderr": clip(p.stderr, 4000), "cwd": str(wd)}

    def _generate(kind: str, inputs: dict) -> dict:
        res = generators.generate(kind, {k: float(v) for k, v in inputs.items()})
        cli = parts.mstudio_cli()
        out = resolve_in(project_root(), f"mechanisms/{kind}.step")
        out.parent.mkdir(parents=True, exist_ok=True)
        built = None
        if cli:
            import tempfile
            from .common import NO_WINDOW
            with tempfile.TemporaryDirectory() as td:
                script = Path(td) / "gen.json"
                script.write_text(json.dumps(res["part"].script()))
                p = subprocess.run([cli, "run", str(script), "--out", str(out), "--quiet"], capture_output=True, text=True,
                                   encoding="utf-8", errors="replace", timeout=240, **NO_WINDOW)
                built = out.exists() and p.returncode == 0
        return {"ok": True, "summary": dict(res["summary"]), "warnings": res["warnings"],
                "step": str(out) if built else None, "name": res["part"].name,
                "note": None if built else "mstudio-cli not found: numbers only"}

    def _csim(template: str, values: str) -> dict:
        r = circuits.simulate(template, values)
        n = len(r["x"])
        idx = [round(i * (n - 1) / 39) for i in range(40)]
        return {"ok": True, "summary": dict(r["summary"]), "x_label": r["xlabel"], "y_label": r["ylabel"],
                "x": [round(r["x"][i], 6) for i in idx], "series": {k: [round(v[i], 6) for i in idx] for k, v in r["series"].items()}}

    T = ToolSpec
    return [
        # ---- calculations / data ----
        T("systems_calc", "Mechatronics calculator. args = CLI string, e.g. 'arm-torque --links 0.16,0.14 "
          "--link-masses 0.18,0.14 --payload 0.3 --base-yaw'. Subcommands: arm-torque, gear, beam, power, "
          "awg, trace, pcb-score. Pass 'gear --help' to see flags.", obj({"args": S}, ["args"]),
          systems_calc, "calc", kind="other"),
        T("material_get", "Full property card for one material (E, yield, density, service temp, notes).",
          obj({"name": S}, ["name"]), materials.material_get, "materials", kind="read"),
        T("material_list", "List materials; category: polymer-printed|polymer-machined|metal|composite|elastomer-printed.",
          obj({"category": S, "printable_only": B}), materials.material_list, "materials", kind="read"),
        T("material_compare", "Rank materials by criterion: specific_stiffness|specific_strength|E_MPa|yield_MPa|cost_rel.",
          obj({"names": {"type": "array", "items": S}, "criterion": S}, ["names"]),
          materials.material_compare, "materials", kind="read"),
        T("library_list", "List hardware reference sheets (MCUs/SBCs, actuators, sensors/drivers/connectors, PCB DFM).",
          obj({}), library_list, "library", kind="read"),
        T("library_read", "Read one hardware reference sheet by file name.", obj({"name": S}, ["name"]),
          library_read, "library", kind="read"),
        T("run_python", "Run a Python snippet in <project>/analysis (numpy/scipy if installed). For FK/IK "
          "verification, plots (save PNG), CSV generation. Print results.",
          obj({"code": S, "timeout_s": I}, ["code"]), run_python, "python", needs_approval=True),
        # ---- engineering calculation library ----
        T("eng_calc_catalog", "List the engineering calculation library (bolts, bearings, shafts, gears, belts, springs, "
          "fatigue, buckling, vibration, ISO 286 fits, ISO 2768, tolerance stack-up, inertia, divider, RC, buck, MOSFET, "
          "I2C, CAN, NTC, battery, stepper speed, resolution, heatsink, enclosure, motor heating). domain: mech|fits|elec|thermal.",
          obj({"domain": S}), lambda domain="": calcs.catalog(domain), "calc", kind="read"),
        T("eng_calc", "Run one engineering calculation: name + inputs object (units are in the input names, ? may be left out). "
          "Use it before stating any such number; for a plain sum use arithmetic. Give the inputs in the first call. Calculations: " + calcs.signatures(),
          obj({"name": S, "inputs": {"type": "object"}}, ["name"]),
          lambda name, inputs=None: calcs.run(name, inputs or {}), "calc", kind="other"),
        # ---- parts library ----
        T("parts_search", "Search the parts library (2,700+ built-in parametric parts: Arduino, ESP32, "
          "Raspberry Pi and Pico boards, sensors, cameras, LiDARs, displays, motor drivers, power modules, NEMA steppers, servos, "
          "DC/BLDC motors, planetary gearboxes, encoders, fans, bearings, batteries, connectors, switches, relays; springs, "
          "magnets, aluminium extrusion and brackets; machine elements: bevel, worm and ring gears, V-belt and round-belt pulleys, "
          "DIN 6885 keys, D-shafts, cam followers, V-wheels, drawer slides; needle, one-way, tapered, angular contact and "
          "spherical plain bearings, bronze and polymer bushings, turntables, ball transfer units; rod ends, angle joints, "
          "clevises, universal joints, gas springs, shock absorbers, rotary dampers; knobs, clamping levers, pull handles, "
          "handwheels, toggle clamps, latches, cam locks, hinges; spring and indexing plungers, ball lock pins, locating pins; "
          "extension, torsion, disc, wave and constant-force springs; O-rings, shaft seals, grommets, anti-vibration mounts, "
          "levelling feet; cable chains and clips; aluminium, steel and carbon tube, angle and flat stock; hose barbs, clamps, "
          "pumps, valves, pneumatic silencers and flow controls; turnbuckles and sheaves; gears, racks, GT2/HTD pulleys and "
          "belts, couplings, lead and ball screws, linear rails and carriages, shaft supports, pillow blocks; wheels (omni, mecanum), "
          "casters, servo horns and brackets, grippers, pneumatic cylinders, valves and fittings, linear actuators, solenoids; plus "
          "KiCad's 3D models "
          "when KiCad is installed). Returns id, name, size, mounting, and whether dimensions are standard/datasheet/typical.",
          obj({"query": S, "category": S, "limit": {"type": "integer"}}),
          parts_search,
          "library", kind="read"),
        T("parts_get", "Get a library part as a STEP file to insert into the design: returns its path. Then insert it with the CAD "
          "tool: call_command file.insert_step {path, name}, and place it with occurrence.move {occurrence, translate}. "
          "Convention: boards' lower-left corner at the origin, component side up; motors' mounting face at z = 0, shaft up +Z.",
          obj({"part_id": S}, ["part_id"]), lambda part_id: parts.step_for(part_id), "parts", kind="read"),
        T("parts_pinout", "The named connections of a library part: every pin's connector, number, name (GPIO2 SDA, VMOT, A+ black …), "
          "kind (male_down, castellated, screw, jst_xh, lead …) and position in the part's own coordinates (mm, board lower-left corner "
          "at the origin), plus how sure the data is (maker pinout / typical clone). Use it to wire boards together, route harness "
          "wires to the right pin (add the part's placement to the position) and write firmware pin maps.",
          obj({"part_id": S}, ["part_id"]),
          lambda part_id: parts.pinout(part_id), "library", kind="read"),
        # ---- live simulation ----
        T("live_check_program", "Check that a program will run in the Live simulation (the panel that powers the design's boards, "
          "runs their firmware at real speed and lights their LEDs): an Arduino sketch (.ino/.cpp) is translated and every "
          "construct the simulator cannot run is reported with its line; a .py file is checked for Python syntax. Returns ok, "
          "or the line and the reason.",
          obj({"path": S}, ["path"]), _live_check, "firmware", kind="read"),
        # ---- fasteners ----
        T("fasteners_search", "Search the Fasteners section (kept apart from the parts library): screws and bolts (ISO 4762, "
          "7380, 10642, 4017, pan/Torx ISO 7045/14583, self-tapping DIN 7981, screws for plastics, thumb screws, eye bolts, "
          "set and shoulder screws, inch), nuts (ISO 4032, nyloc DIN 985/ISO 7040, flange DIN 6923, thin, wing, square, "
          "acorn, coupling, thumb, T-nuts for 2020/3030/4040 extrusion), washers (plain, large, spring, serrated, "
          "wedge-lock, nylon), inserts (heat-set brass, rivet nuts, wire thread inserts), standoffs (brass, nylon), pins and "
          "clips (dowel, spring pin, circlips DIN 471/472, E-clips, cotter pins), blind rivets, threaded rod. Words can "
          "include a size (\"nyloc m4\", \"brass insert m3\"). Returns family keys, sizes and lengths.",
          obj({"query": S, "category": S}), lambda query="", category="": fasteners.search(query, category), "library", kind="read"),
        T("fasteners_info", "A fastener's dimensions and the holes for it: clearance (ISO 273 fine/medium/coarse), tap drill, "
          "heat-set insert hole and depth, rivet-nut sheet hole, circlip groove, pin fits, tightening torque for 8.8.",
          obj({"family": S, "size": S}, ["family", "size"]), lambda family, size: fasteners.info(
              "socket_head_cap_screw" if re.fullmatch(r"(?i)\W*(?:metric )?(?:bolts?|screws?|clearance(?: holes?)?|holes?|iso ?273.*|tap(?:ping)?(?: drill)?)\W*",
                                                      str(family)) else family, size), "library", kind="read"),
        T("fasteners_get", "How to put a fastener in the design. Kernel families (cap/button/countersunk screws, hex bolts and "
          "nuts, washers, set and shoulder screws, dowels) return a parts.insert command: add `at` (points on hole rims) and it "
          "seats itself with a joint and picks its length from the hole stack. Other families return a STEP path for "
          "file.insert_step (seating plane z = 0, +Z toward the head).",
          obj({"family": S, "size": S, "length": {"type": "number"}}, ["family", "size"]),
          lambda family, size, length=None: fasteners.get(family, size, length), "parts", kind="read"),
        # ---- mechanism generators ----
        T("mechanism_list", "List the mechanism generators (gear_pair, belt_drive, spring, cam, four_bar, rack_pinion) and their "
          "inputs with defaults (mm, N, degrees).", obj({}),
          lambda: {"ok": True, "generators": {k: v for k, v in generators.GENERATORS.items()}}, "mechanisms", kind="read"),
        T("mechanism_generate", "Size and build a mechanism: kind + inputs (see mechanism_list). Returns the numbers (ratio, centre "
          "distance, stock belt and the centre for it, spring rate and stress, cam pressure angle, Grashof type, transmission "
          "angle…), warnings, and a STEP file in the project's mechanisms/ folder. Insert it with the CAD tool: call_command "
          "file.insert_step {path, name}. Lies on the XY plane, shafts along Z, the first gear/pulley at the origin.",
          obj({"kind": S, "inputs": {"type": "object"}}, ["kind"]),
          lambda kind, inputs=None: _generate(kind, inputs or {}), "mechanisms", kind="edit"),
        # ---- circuit simulator ----
        T("circuit_templates", "List the built-in circuit simulations (RC/RL/RLC step, RC Bode, buck ripple, 555, divider under "
          "load, LED resistor, PWM on a winding) with default values.", obj({}),
          lambda: {"ok": True, "circuits": circuits.TEMPLATES}, "spice", kind="read"),
        T("circuit_simulate", "Simulate a built-in circuit: template + values string ('R=4k7, C=10u, Vin=5'; suffixes p n u m k M). "
          "Returns the key numbers and the response sampled at 40 points.",
          obj({"template": S, "values": S}, ["template"]),
          lambda template, values="": _csim(template, values), "spice", kind="other"),
        # ---- wiring harness ----
        T("harness_add_wire", "Add a wire to the project's harness: from/to as connector:pin (J1:1), signal name, awg, colour "
          f"({', '.join(harness.COLORS)}), current_a, voltage_v (circuit voltage, for the voltage-drop check).",
          obj({"frm": S, "to": S, "signal": S, "awg": {"type": "integer"}, "color": S, "current_a": {"type": "number"}, "voltage_v": {"type": "number"}},
              ["frm", "to"]),
          lambda frm, to, signal="", awg=22, color="red", current_a=0.5, voltage_v=5.0: harness.add_wire(project_root(), frm, to, signal, awg, color, current_a, voltage_v),
          "harness", kind="edit"),
        T("harness_set_connector", f"Set a connector's series ({', '.join(harness.SERIES)}) and label.",
          obj({"connector": S, "series": S, "label": S}, ["connector"]),
          lambda connector, series=None, label=None: harness.set_connector(project_root(), connector, series, label), "harness", kind="edit"),
        T("harness_list", "The harness: connectors, wires (with routed lengths) and routes.", obj({}),
          lambda: harness.load(project_root()), "harness", kind="read"),
        T("harness_check", "Check the harness: wire ampacity with bundle derating, voltage drop, contact current and gauge fit per "
          "connector series, two wires on one contact, bend radius against insulation.", obj({}),
          lambda: {"ok": True, "issues": harness.check(project_root())}, "harness", kind="read"),
        T("harness_plan_route", "Plan a wire path from start to end around parts (along the axes, hugging surfaces, joining routes "
          "already laid). obstacles: the `bodies` list from CAD inspect.measure. Returns corner points; lay them with CAD "
          "route.create {anchors: [{occurrence, point, radius, round}], name, od} (start/end anchors on their parts' occurrence paths), "
          "then call harness_record_route.",
          obj({"start": {"type": "array"}, "end": {"type": "array"}, "obstacles": {"type": "array"}, "start_normal": {"type": "array"},
               "end_normal": {"type": "array"}, "od_mm": {"type": "number"}}, ["start", "end", "obstacles"]),
          lambda start, end, obstacles, start_normal=None, end_normal=None, od_mm=3.0: harness.plan_route(
              start, end, obstacles, start_normal, end_normal, 4.0, 5.0, od_mm, min_radius=6 * od_mm), "harness", kind="read"),
        T("harness_record_route", "Record a laid route's points and the wires in it (sets their lengths).",
          obj({"name": S, "points": {"type": "array"}, "radius": {"type": "number"}, "wires": {"type": "array"}}, ["name", "points", "wires"]),
          lambda name, points, wires, radius=0.0: harness.record_route(project_root(), name, points, radius, wires), "harness", kind="edit"),
        T("harness_documents", "Write the harness documents: cut list (lengths with slack, terminals, strip lengths), BOM (wire per "
          "gauge/colour, housings, contacts, sleeve, ties, heat shrink), connection diagram SVG and an HTML report with the checks.",
          obj({}), lambda: harness.documents(project_root()), "harness", kind="edit"),
        # ---- systems engineering & quality ----
        T("req_add", "Add a requirement (gets an ID like MECH-003). category: system|mechanical|electrical|software|safety|"
          "manufacturing|interface|regulatory|performance|environment; verification: analysis|test|inspection|demonstration. "
          "Make it measurable: put the number in target (e.g. '>= 0.3 kg at 370 mm').",
          obj({"text": S, "category": S, "verification": S, "priority": S, "source": S, "rationale": S, "parent": S, "target": S},
              ["text", "category", "verification"]),
          lambda **k: quality.req_add(project_root(), **k), "quality", kind="edit"),
        T("req_update", "Update a requirement's text/target/priority/status/verification.",
          obj({"req_id": S, "text": S, "target": S, "priority": S, "status": S, "verification": S}, ["req_id"]),
          lambda req_id, **k: quality.req_update(project_root(), req_id, **k), "quality", kind="edit"),
        T("req_list", "List requirements (optionally one category).", obj({"category": S}),
          lambda category="": quality.req_list(project_root(), category), "quality", kind="read"),
        T("trace_link", "Link a requirement to where it is designed (kind=design, artifact e.g. 'CAD Link1', "
          "'03_electronics_bom.md#PSU') or how it is verified (kind=verification, artifact e.g. 'fea_static Link1'), "
          "status planned|pass|fail|waived, with evidence. Returns coverage.",
          obj({"req_id": S, "artifact": S, "kind": S, "status": S, "evidence": S}, ["req_id", "artifact"]),
          lambda req_id, artifact, **k: quality.trace_link(project_root(), req_id, artifact, **k), "quality", kind="edit"),
        T("trace_matrix", "Rebuild TRACEABILITY.md and return design/verification coverage and gaps.", obj({}),
          lambda: quality.trace_matrix(project_root()), "quality", kind="read"),
        T("fmea_add", "Add a DFMEA line (S, O, D 1-10). Returns RPN and action priority ranking.",
          obj({"item": S, "function": S, "failure_mode": S, "effect": S, "severity": I, "cause": S, "occurrence": I,
               "controls": S, "detection": I, "action": S, "owner": S},
              ["item", "failure_mode", "effect", "severity", "cause", "occurrence", "controls", "detection"]),
          lambda **k: quality.fmea_add(project_root(), **k), "quality", kind="edit"),
        T("fmea_report", "Rebuild FMEA.md; list high-priority items and those without actions.", obj({}),
          lambda: quality.fmea_report(project_root()), "quality", kind="read"),
        T("risk_add", "Add a project risk (likelihood, impact 1-5) with mitigation and trigger.",
          obj({"title": S, "category": S, "likelihood": I, "impact": I, "mitigation": S, "owner": S, "trigger": S},
              ["title", "category", "likelihood", "impact", "mitigation"]),
          lambda **k: quality.risk_add(project_root(), **k), "quality", kind="edit"),
        T("trade_study", "Weighted decision matrix with ±20 % weight sensitivity. criteria [{name, weight}], "
          "scores {option: [1-10 per criterion]}. Writes trade_studies/<title>.md.",
          obj({"title": S, "options": {"type": "array", "items": S}, "criteria": {"type": "array", "items": {"type": "object"}},
               "scores": {"type": "object"}}, ["title", "options", "criteria", "scores"]),
          lambda **k: quality.trade_study(project_root(), **k), "quality", kind="edit"),
        T("bom_rollup", "Cost roll-up of a BOM CSV (ref,description,part_number,qty,unit_cost,currency,supplier,category). "
          "Give csv text or a project path. Writes BOM_COST.md.",
          obj({"bom_csv": S, "path": S, "build_qty": I, "usd_inr": N}),
          lambda **k: cost.bom_rollup(project_root(), **k), "cost", kind="edit"),
        T("design_package", "Compile spec, requirements, traceability, stage reports, reviews, FMEA, risks, BOM cost, "
          "trade studies and decisions into docs/Design_Package.html.", obj({"title": S}),
          lambda title="": report.design_package(project_root(), title), "docs", kind="edit"),
        # ---- FEA / CFD ----
        T("fea_static", "Linear static FEA (Gmsh C3D10 + CalculiX) of a STEP exported from Mechatronics Studio. "
          "fixed/load_region pick nodes by bounding-box side or box. force_n is the TOTAL force [Fx,Fy,Fz] N. "
          "Returns max von Mises MPa, max displacement mm, safety factor vs yield.",
          obj({"step_path": S, "material": S, "fixed": SEL, "load_region": SEL, "force_n": VEC3,
               "gravity_g": VEC3, "mesh_size_mm": N, "max_deflection_mm": N, "safety_factor_target": N},
              ["step_path", "material", "fixed"]),
          lambda step_path, **k: fea.fea_static(P(step_path), **k), "fea", needs_approval=True),
        T("fea_convergence", "Re-run fea_static at decreasing mesh sizes to confirm results converge.",
          obj({"step_path": S, "material": S, "fixed": SEL, "load_region": SEL, "force_n": VEC3,
               "sizes_mm": {"type": "array", "items": N}}, ["step_path", "material", "fixed", "load_region", "force_n"]),
          lambda step_path, **k: fea.fea_convergence(P(step_path), **k), "fea", needs_approval=True),
        # ---- simulation prep (ANSA-style) ----
        T("prep_mesh", "Mesh a STEP with Gmsh. kind: solid_tet10 (default), solid_tet4, solid_hex (hex-dominant), shell_quad, shell_tri. "
          "size_mm 0 = part size / 20. Saves the mesh as JSON next to the STEP (mesh_json) and returns counts and a quality report "
          "(aspect, angles, skew, warp, Jacobian, tet gamma; failures and the worst elements with their positions).",
          obj({"step_path": S, "kind": S, "size_mm": N, "min_size_mm": N, "limits": {"type": "object"}}, ["step_path"]),
          lambda step_path, **k: _prep_mesh(P(step_path), **k), "fea", kind="other"),
        T("prep_deck", "Write a solver deck from a prep_mesh mesh: format inp (CalculiX/Abaqus), bdf (Nastran SOL 101) or k (LS-DYNA). "
          "bcs [{on, fix}] and loads [{on, type force|pressure|gravity, value, case}] where on is a side (x_min..z_max), a box "
          "[x0,y0,z0,x1,y1,z1], {point:[x,y,z], radius} or {plane:[x,y,z], normal:[nx,ny,nz]}. connections: {type bolt, head, nut, "
          "diameter} | {type spot, points:[[x,y,z]..], diameter} | {type contact, master, slave, friction}. solve=true runs CalculiX "
          "and returns per-case peak displacement, von Mises and safety factor.",
          obj({"mesh_json": S, "format": S, "material": S, "thickness_mm": N, "bcs": {"type": "array"}, "loads": {"type": "array"},
               "connections": {"type": "array"}, "out": S, "solve": {"type": "boolean"}}, ["mesh_json", "bcs", "loads"]),
          lambda mesh_json, **k: _prep_deck(P(mesh_json), **k), "fea", needs_approval=True),
        T("prep_morph", "Morph a prep_mesh mesh with radial basis functions: handles [{on: selector, move: [dx,dy,dz]}], fixed [selectors], "
          "radius_mm (reach). Writes a new mesh JSON and re-checks quality.",
          obj({"mesh_json": S, "handles": {"type": "array"}, "fixed": {"type": "array"}, "radius_mm": N}, ["mesh_json", "handles"]),
          lambda mesh_json, **k: _prep_morph(P(mesh_json), **k), "fea", kind="other"),
        T("cfd_case", "OpenFOAM simpleFoam case around an STL exported from Mechatronics Studio (experimental). "
          "bbox_mm from Mechatronics Studio measure. Runs if OpenFOAM is installed, else writes the case.",
          obj({"stl_path": S, "case_dir": S, "velocity_m_s": N, "bbox_mm": {"type": "array", "items": N},
               "cell_size_mm": N, "refine_level": I, "iterations": I, "run_solver": B},
              ["stl_path", "case_dir", "bbox_mm"]),
          lambda stl_path, case_dir, **k: cfd.cfd_case(P(stl_path), P(case_dir), **k), "cfd", needs_approval=True),
        # ---- electronics ----
        T("spice_run", "Run a SPICE netlist in ngspice. Put results in .meas lines (parsed into measurements); "
          ".meas works with .tran/.ac/.dc (for a DC operating point use a one-point .dc sweep).",
          obj({"netlist": S, "name": S}, ["netlist"]),
          lambda netlist, name="circuit": spice.spice_run(netlist, name, P("sim")), "spice", needs_approval=True),
        T("kicad_board_outline", "Create a KiCad board (.kicad_pcb) with a rounded-rectangle outline and M3 "
          "mounting holes, sized from the Mechatronics Studio enclosure. holes [[x,y],...] mm from lower-left.",
          obj({"path": S, "width_mm": N, "height_mm": N, "corner_radius_mm": N,
               "holes": {"type": "array", "items": {"type": "array", "items": N}}, "thickness_mm": N, "title": S},
              ["path", "width_mm", "height_mm"]),
          lambda path, **k: kicad.kicad_board_outline(P(path), **k), "kicad", kind="edit"),
        T("kicad_erc", "KiCad electrical rules check of a .kicad_sch.", obj({"schematic": S}, ["schematic"]),
          lambda schematic: kicad.kicad_erc(P(schematic)), "kicad", needs_approval=True),
        T("kicad_drc", "KiCad design rules check of a .kicad_pcb.", obj({"board": S}, ["board"]),
          lambda board: kicad.kicad_drc(P(board)), "kicad", needs_approval=True),
        T("kicad_export", "Export from KiCad: what = netlist|bom (schematic) or gerbers|drill|step|pos|svg (board).",
          obj({"source": S, "what": S, "output": S}, ["source", "what"]),
          lambda source, what, output="": kicad.kicad_export(P(source), what, P(output) if output else ""),
          "kicad", needs_approval=True),
        T("netlist_check", "Lint a netlist CSV (columns net,ref,pin,...) for single-pin nets and pin conflicts.",
          obj({"csv_text": S}, ["csv_text"]), kicad.netlist_csv_check, "kicad", kind="read"),
        # ---- firmware / ROS 2 ----
        T("pio_new", "Create a PlatformIO firmware project. target: esp32-s3|esp32|rp2040|stm32g431|stm32f446|teensy41.",
          obj({"project_dir": S, "target": S, "libs": {"type": "array", "items": S}}, ["project_dir"]),
          lambda project_dir, **k: firmware.pio_new(P(project_dir), **k), "firmware", kind="edit"),
        T("pio_build", "Compile a PlatformIO project (optionally one env).", obj({"project_dir": S, "env": S}, ["project_dir"]),
          lambda project_dir, env="": firmware.pio_build(P(project_dir), env), "firmware", needs_approval=True),
        T("pio_test", "Run PlatformIO unit tests (default env 'native' on the PC).", obj({"project_dir": S, "env": S}, ["project_dir"]),
          lambda project_dir, env="native": firmware.pio_test(P(project_dir), env), "firmware", needs_approval=True),
        T("pio_check", "Static analysis (cppcheck) of a PlatformIO project.", obj({"project_dir": S, "env": S}, ["project_dir"]),
          lambda project_dir, env="": firmware.pio_check(P(project_dir), env), "firmware", needs_approval=True),
        T("pio_upload", "Flash firmware to a connected board (hardware action).",
          obj({"project_dir": S, "env": S, "port": S}, ["project_dir", "env"]),
          lambda project_dir, env, port="": firmware.pio_upload(P(project_dir), env, port), "firmware",
          needs_approval=True),
        T("urdf_check", "Check a URDF exported from Mechatronics Studio: tree, inertials, joint limits, mesh files.",
          obj({"urdf_path": S}, ["urdf_path"]), lambda urdf_path: ros2.urdf_check(P(urdf_path)), "ros2", kind="read"),
        T("colcon_build", "Build a ROS 2 workspace with colcon.", obj({"workspace": S, "packages": {"type": "array", "items": S}}, ["workspace"]),
          lambda workspace, packages=None: ros2.colcon_build(P(workspace), packages), "ros2", needs_approval=True),
    ]


def _live_check(path):
    from .live.arduino import SketchError, transpile
    f = Path(path).expanduser()
    if not f.is_file():
        return {"ok": False, "error": f"{f} is not a file"}
    src = f.read_text(encoding="utf-8", errors="replace")
    if f.suffix.lower() == ".py":
        try:
            compile(src, str(f), "exec")
        except SyntaxError as e:
            return {"ok": False, "line": e.lineno, "error": e.msg}
        return {"ok": True, "runtime": "MicroPython / CircuitPython on a microcontroller, RPi.GPIO / gpiozero on an SBC"}
    try:
        py, _ = transpile(src)
        compile(py, str(f), "exec")
    except SketchError as e:
        return {"ok": False, "line": e.line, "error": e.text}
    except SyntaxError as e:
        return {"ok": False, "error": f"a line the simulator does not understand: {e.msg}"}
    return {"ok": True, "runtime": "arduino"}


def _prep_report(m, q):
    return {"nodes": len(m.nodes), "elements": m.counts(), "size_mm": m.size, "note": m.note,
            "quality": {k: v for k, v in q.items() if k not in ("failed_ids",)}}


def _prep_mesh(step, kind="solid_tet10", size_mm=0, min_size_mm=0, limits=None):
    m = preproc.mesh(step, kind, size_mm or None, min_size_mm or None)
    out = Path(step).with_suffix(".mesh.json")
    out.write_text(json.dumps(m.to_json()))
    return {"ok": True, "mesh_json": str(out), **_prep_report(m, preproc.quality(m, limits))}


def _prep_deck(mesh_json, format="inp", material="steel", thickness_mm=2.0, bcs=(), loads=(), connections=(), out="", solve=False):
    m = preproc.Mesh.from_json(json.loads(Path(mesh_json).read_text()))
    model = preproc.Model(material, thickness_mm, list(bcs), list(loads), list(connections))
    if solve:
        return {"ok": True, **preproc.solve(m, model, Path(out) if out else Path(mesh_json).parent / "solve")}
    ext = {"inp": "inp", "bdf": "bdf", "k": "k"}[format]
    path = Path(out) if out else Path(mesh_json).with_suffix("." + ext)
    w = {"inp": preproc.write_inp, "bdf": preproc.write_bdf, "k": preproc.write_k}[format]
    return {"ok": True, **w(m, model, path)}


def _prep_morph(mesh_json, handles, fixed=(), radius_mm=0):
    m = preproc.Mesh.from_json(json.loads(Path(mesh_json).read_text()))
    m2 = preproc.morph(m, list(handles), list(fixed), radius_mm or None)
    out = Path(mesh_json).with_name(Path(mesh_json).stem.replace(".mesh", "") + ".morphed.mesh.json")
    out.write_text(json.dumps(m2.to_json()))
    return {"ok": True, "mesh_json": str(out), **_prep_report(m2, preproc.quality(m2))}
