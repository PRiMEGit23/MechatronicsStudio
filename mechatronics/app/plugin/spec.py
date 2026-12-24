"""Single source of truth for the Mechatronics plugin's UI.

Generates:
  build/plugin.json   the manifest (shown on Mechatronics Studio's install review)
  build/describe.c    the C code that returns the identical declarations from ui-provider.describe

Every panel shows data the engine writes to <bridge>/panels/<panel>.tsv; every action entry writes a
request to <bridge>/requests/ for the engine and first runs the Mechatronics Studio commands the engine queued
in <bridge>/pre/<entry>.tsv (export a body for FEA, insert a result mesh, …).
"""
import json
from pathlib import Path

PLUGIN_ID = "mechatronics"
VERSION = "0.1.0"

# ---------------------------------------------------------------------------------------- widgets
def group(*ch): return ("group", list(ch))
def tabs(*t): return ("tabs", list(t))                 # t = (label, node)
def toolbar(*b): return ("toolbar", list(b))           # b = (label, entry)
def button(label, entry): return ("button", (label, entry))
def form(bind, *fields): return ("form", (bind, list(fields)))
def field(key, label, kind, choices=(), on_change=None): return (key, label, kind, list(choices), on_change)
def table(bind, cols, select="none", on_select=None, row_id="id"): return ("table", (bind, row_id, cols, select, on_select))
def text(s): return ("text", s)
def progress(bind): return ("progress", bind)
def empty(s): return ("empty_state", s)

SIDES = ["x_min", "x_max", "y_min", "y_max", "z_min", "z_max"]
PART_CATEGORIES = ['All', 'Controller boards', 'Single-board computers', 'Sensors', 'Motor drivers', 'Power and switching', 'Communication and I/O', 'Displays', 'Prototyping', 'Motors', 'Cooling', 'Bearings and mounting', 'Batteries', 'Connectors', 'Passives', 'Audio', 'LEDs', 'ICs and packages', 'Switches and controls', 'KiCad components']
WIRE_AWG = ['30', '28', '26', '24', '22', '20', '18', '16', '14', '12', '10', '8']
WIRE_COLORS = ['red', 'black', 'white', 'blue', 'green', 'yellow', 'orange', 'brown', 'violet', 'grey', 'pink', 'green-yellow']
CONN_SERIES = ['JST XH', 'JST PH', 'JST SH', 'JST ZH', 'JST GH', 'JST VH', 'Molex KK 254', 'Molex Micro-Fit 3.0', 'Molex Mini-Fit Jr', 'Molex Pico-Blade', 'Dupont 2.54', 'XT30', 'XT60', 'XT90', 'Screw terminal 5.08', 'Screw terminal 3.5', 'Wago 221', 'Solder']
INSULATIONS = ['PVC', 'Silicone', 'PTFE', 'XLPE']
MATERIALS = ["petg", "pla", "asa", "pa12", "pa-cf", "petg-cf", "pc", "pom", "al6061-t6", "al7075-t6", "steel-1018", "ss304"]

PANELS = [
    ("simulate", "Simulation", ["right", "left", "bottom"], group(
        toolbar(("Analyse", "sim-run"), ("Show stress in model", "sim-show"), ("Remove results", "sim-clear"), ("Refresh", "sync")),
        form("/status", field("state", "Status", "text"), field("message", "Detail", "text")),
        text("Part to analyse — pick one, then set loads and press Analyse."),
        table("/bodies", [("name", "Body", None), ("volume", "Volume mm³", None)], "single", "pick"),
        form("/setup",
             field("material", "Material", "choice", MATERIALS, "set"),
             field("fixed", "Fixed side", "choice", SIDES, "set"),
             field("load_side", "Loaded side", "choice", SIDES, "set"),
             field("fx", "Force X (N)", "number", (), "set"),
             field("fy", "Force Y (N)", "number", (), "set"),
             field("fz", "Force Z (N)", "number", (), "set"),
             field("mesh", "Mesh size", "length", (), "set"),
             field("sf", "Target safety factor", "number", (), "set")),
        table("/runs", [("part", "Part", None), ("verdict", "Verdict", None), ("vm", "Peak stress MPa", None),
                        ("sf", "Safety factor", None), ("u", "Max deflection", "length"), ("material", "Material", None)],
              "single", "pick"),
    )),
    ("electronics", "Electronics", ["right", "left", "bottom"], group(
        toolbar(("New board", "elec-outline"), ("Open in KiCad", "elec-open"), ("Check rules", "elec-drc"),
                ("Fabrication files", "elec-gerbers"), ("Fit board in model", "elec-fit"), ("Refresh", "sync")),
        form("/status", field("state", "Status", "text"), field("message", "Detail", "text")),
        form("/board", field("file", "New board file", "text", (), "set"), field("width", "Width", "length", (), "set"),
             field("height", "Height", "length", (), "set"), field("corner", "Corner radius", "length", (), "set")),
        table("/boards", [("file", "Board", None), ("checked", "Rules check", None)], "single", "pick"),
        tabs(("Bill of materials", table("/bom", [("ref", "Ref", None), ("description", "Part", None), ("qty", "Qty", None),
                                                    ("unit_cost", "Unit cost", None), ("supplier", "Supplier", None)])),
             ("Reports", table("/docs", [("file", "Document", None)], "single", "pick"))),
    )),
    ("firmware", "Firmware", ["right", "left", "bottom"], group(
        toolbar(("Build", "fw-build"), ("Test", "fw-test"), ("Upload", "fw-upload"), ("Monitor", "fw-monitor"),
                ("Open code", "fw-open"), ("New project", "fw-new"), ("Refresh", "sync")),
        form("/status", field("state", "Status", "text"), field("message", "Detail", "text")),
        form("/fw", field("dir", "Project folder", "text", (), "set"), field("env", "Environment", "text", (), "set"),
             field("port", "Port", "text", (), "set"), field("baud", "Baud", "number", (), "set"),
             field("send", "Send line", "text", (), "fw-send")),
        table("/ports", [("device", "Port", None), ("description", "Device", None)], "single", "pick"),
        table("/log", [("line", "Output", None)]),
    )),
    ("project", "Project", ["right", "left", "bottom"], tabs(
        ("Overview", group(
            toolbar(("Design package", "proj-package"), ("Open folder", "proj-folder"), ("Refresh", "sync")),
            form("/overview", field("project", "Project", "text"), field("stage", "Stage", "text"), field("spec", "Spec", "text"),
                 field("srr", "SRR", "text"), field("pdr", "PDR", "text"), field("cdr", "CDR", "text"), field("prr", "PRR", "text"),
                 field("coverage", "Designed against", "text"), field("verified", "Verified", "text")),
            table("/projects", [("name", "Projects", None)], "single", "pick"))),
        ("Requirements", table("/requirements", [("id", "ID", None), ("text", "Requirement", None), ("target", "Target", None),
                                                  ("verification", "Verified by", None), ("vv", "V&V", None)])),
        ("Reviews", table("/findings", [("gate", "Gate", None), ("severity", "Severity", None), ("finding", "Finding", None),
                                        ("owner", "Owner", None), ("action", "Action", None)])),
        ("Failure modes", table("/fmea", [("id", "ID", None), ("item", "Item", None), ("mode", "Failure mode", None),
                                          ("rpn", "RPN", None), ("ap", "Priority", None), ("action", "Action", None)])),
        ("Risks", table("/risks", [("id", "ID", None), ("title", "Risk", None), ("level", "Level", None), ("mitigation", "Mitigation", None)])),
        ("Decisions", table("/decisions", [("t", "When", None), ("by", "By", None), ("decision", "Decision", None)])),
    )),
    ("parts", "Parts library", ["left", "right", "bottom"], group(
        toolbar(("Insert into assembly", "parts-insert"), ("Find KiCad models", "parts-kicad"), ("Library folder", "parts-folder")),
        form("/find", field("q", "Search", "text", (), "set"),
             field("category", "Category", "choice", PART_CATEGORIES, "set")),
        form("/status", field("state", "Status", "text"), field("message", "Detail", "text")),
        table("/results", [("name", "Part", None), ("category", "Category", None), ("size", "Size", None)], "single", "pick"),
        form("/detail", field("name", "Part", "text"), field("size", "Size", "text"), field("mount", "Mounting", "text"),
             field("source", "Dimensions", "text"), field("desc", "About", "text"), field("family", "Family", "text")),
    )),
    ("wiring", "Wiring", ["right", "left", "bottom"], group(
        toolbar(("Route wire", "wire-route"), ("Show 3D wires", "wire-3d"), ("Harness documents", "wire-docs"),
                ("Add wire", "wire-add"), ("Delete wire", "wire-del")),
        form("/status", field("state", "Status", "text"), field("message", "Detail", "text")),
        tabs(("Wires", group(
                form("/new", field("from", "From (connector:pin)", "text", (), "set"), field("to", "To (connector:pin)", "text", (), "set"),
                     field("signal", "Signal", "text", (), "set"), field("awg", "Gauge (AWG)", "choice", WIRE_AWG, "set"),
                     field("color", "Colour", "choice", WIRE_COLORS, "set"), field("current", "Current (A)", "number", (), "set"),
                     field("voltage", "Circuit voltage (V)", "number", (), "set")),
                table("/wires", [("from", "From", None), ("to", "To", None), ("signal", "Signal", None), ("awg", "AWG", None),
                                 ("color", "Colour", None), ("current", "Current", None), ("length", "Routed", None), ("cut", "Cut", None),
                                 ("check", "Check", None)], "single", "pick"))),
             ("Connectors", group(
                form("/conn", field("id", "Connector", "text", (), "set"), field("series", "Series", "choice", CONN_SERIES, "set"),
                     field("label", "Label", "text", (), "set")),
                table("/connectors", [("id", "Connector", None), ("series", "Series", None), ("label", "Label", None), ("pins", "Pins", None)],
                      "single", "pick"))),
             ("Checks", table("/checks", [("severity", "Severity", None), ("wire", "Wire / route", None), ("message", "Finding", None)])),
             ("Settings", form("/settings", field("slack_pct", "Slack %", "number", (), "set"), field("end_allow_mm", "Allowance per end", "length", (), "set"),
                               field("insulation", "Insulation", "choice", INSULATIONS, "set"), field("clearance_mm", "Clearance to parts", "length", (), "set"),
                               field("grid_mm", "Routing grid", "length", (), "set")))),
    )),
    ("calculate", "Calculate", ["right", "left", "bottom"], group(
        toolbar(("Calculate", "calc-run"), ("Refresh", "sync")),
        table("/catalog", [("name", "Calculation", None), ("summary", "What it does", None)], "single", "pick"),
        form("/calc", field("inputs", "Inputs (name=value, …)", "text", (), "set")),
        text("Inputs and units for the selected calculation:"),
        table("/inputs", [("name", "Input", None), ("about", "Meaning, unit and default", None)]),
        table("/result", [("name", "Result", None), ("value", "Value", None)]),
    )),
]

WORKSPACES = [
    {"id": "engineering", "name": "Engineering", "icon": "ws_design", "applies_to": ["part", "assembly"],
     "ribbon": [{"name": "Analyse", "groups": [{"name": "Simulation", "entries": ["sim-run", "sim-show", "sim-clear"]}]},
                {"name": "Electronics", "groups": [{"name": "Board", "entries": ["elec-outline", "elec-open", "elec-drc", "elec-gerbers", "elec-fit"]}]},
                {"name": "Firmware", "groups": [{"name": "Code", "entries": ["fw-build", "fw-test", "fw-upload", "fw-monitor", "fw-open"]}]},
                {"name": "Wiring", "groups": [{"name": "Harness", "entries": ["wire-route", "wire-3d", "wire-docs", "wire-add", "wire-del"]}]},
                {"name": "Parts", "groups": [{"name": "Library", "entries": ["parts-insert", "parts-kicad", "parts-folder"]}]}],
     "panels": [["left", ["parts"]], ["right", ["wiring", "simulate", "electronics", "firmware"]], ["bottom", ["calculate"]]],
     "builtin_panels": ["browser"], "on_enter": "view", "on_exit": None},
    {"id": "program", "name": "Project", "icon": "ws_design", "applies_to": ["part", "assembly"],
     "ribbon": [{"name": "Project", "groups": [{"name": "Records", "entries": ["proj-package", "proj-folder", "sync"]}]}],
     "panels": [["right", ["project"]]], "builtin_panels": ["browser"], "on_enter": "view", "on_exit": None},
]

READ_ENTRIES = {"view"}
LABELS = {"sync": "Refresh", "view": "Show latest", "sim-run": "Analyse", "sim-show": "Show stress in model", "sim-clear": "Remove results",
          "elec-outline": "New board", "elec-open": "Open in KiCad", "elec-drc": "Check rules", "elec-gerbers": "Fabrication files",
          "elec-fit": "Fit board in model", "fw-build": "Build", "fw-test": "Test", "fw-upload": "Upload", "fw-monitor": "Monitor",
          "fw-open": "Open code", "proj-package": "Design package", "proj-folder": "Open folder",
          "parts-insert": "Insert part", "wire-route": "Route wire", "wire-3d": "Show 3D wires", "wire-docs": "Harness documents",
          "wire-add": "Add wire", "wire-del": "Delete wire", "parts-kicad": "Find KiCad models", "parts-folder": "Library folder", "pick": "Select", "set": "Change"}
COMMANDS = ["selection.get", "inspect.measure", "route.list", "document.inspect", "file.export", "file.insert_mesh", "file.insert_step", "appearance.assign", "solid.remove", "component.delete", "doc.open"]


def all_entries():
    names = ["sync", "view"]

    def walk(node):
        kind, val = node
        if kind == "group":
            for c in val:
                walk(c)
        elif kind == "tabs":
            for _, c in val:
                walk(c)
        elif kind == "toolbar":
            names.extend(e for _, e in val)
        elif kind == "button":
            names.append(val[1])
        elif kind == "form":
            names.extend(f[4] for f in val[1] if f[4])
        elif kind == "table":
            if val[4]:
                names.append(val[4])
    for _, _, _, layout in PANELS:
        walk(layout)
    out = []
    for n in names:
        if n not in out:
            out.append(n)
    return out


def flatten(root):
    nodes = []

    def add(node):
        kind, val = node
        idx = len(nodes)
        nodes.append(None)
        if kind == "group":
            nodes[idx] = ("group", [add(c) for c in val])
        elif kind == "tabs":
            nodes[idx] = ("tabs", [(lbl, add(c)) for lbl, c in val])
        else:
            nodes[idx] = node
        return idx
    add(root)
    return nodes


def node_json(n):
    kind, val = n
    if kind == "group":
        return {"widget": {"group": val}}
    if kind == "tabs":
        return {"widget": {"tabs": [{"label": l, "child": c} for l, c in val]}}
    if kind == "toolbar":
        return {"widget": {"toolbar": [{"label": l, "icon": None, "entry": e} for l, e in val]}}
    if kind == "button":
        return {"widget": {"button": {"label": val[0], "icon": None, "entry": val[1]}}}
    if kind == "form":
        return {"widget": {"form": {"bind": val[0], "fields": [{"key": k, "label": l, "kind": kd, "choices": ch, "on_change": oc}
                                                               for k, l, kd, ch, oc in val[1]]}}}
    if kind == "table":
        b, rid, cols, sel, onsel = val
        return {"widget": {"table": {"bind": b, "row_id": rid, "columns": [{"key": k, "label": l, "unit": u} for k, l, u in cols],
                                     "select": sel, "on_select": onsel, "on_edit": None}}}
    return {"widget": {kind: val}}


def manifest():
    entries = []
    for e in all_entries():
        entries.append({"name": e, "effect": "read" if e in READ_ENTRIES else "edit",
                        "input_schema": {"type": "object"}})
    panels = [{"id": pid, "title": title, "zones": zones,
               "layout": {"root": 0, "nodes": [node_json(n) for n in flatten(layout)]}} for pid, title, zones, layout in PANELS]
    return {
        "id": PLUGIN_ID, "name": "Mechatronics", "version": VERSION,
        "description": "Simulation, electronics, firmware and project records for mechatronics design, driven by the local engineering engine.",
        "capabilities": ["commands@0.2", "ui@0.1"],
        "runtime": {
            "module": "mechatronics.wasm",
            "entries": entries,
            "commands": COMMANDS,
            "permissions": {"files": [{"name": "bridge", "read": True, "write": True}], "clock": True, "command_groups": ["file", "doc"]},
            "limits": {"fuel": 2000000000, "memory_mib": 64, "deadline_ms": 30000, "host_calls": 256},
            "ui": {"ui_version": 1, "panels": panels, "workspaces": WORKSPACES},
        },
    }


# ---------------------------------------------------------------------------------------- C emitter
def cstr(s):
    return json.dumps(s, ensure_ascii=False)


def emit_c(m):
    ui = m["runtime"]["ui"]
    out = ['#include "gen/panel_plugin.h"', "#include <stdlib.h>", "#include <string.h>",
           "#define S(dst, lit) panel_plugin_string_dup(&(dst), lit)",
           "#define OPT_NONE(o) do { (o).is_some = false; } while (0)",
           "#define OPT_SOME(o, lit) do { (o).is_some = true; S((o).val, lit); } while (0)",
           "#define ARR(list, T, n) do { (list).len = (n); (list).ptr = (n) ? (T *)calloc((n), sizeof(T)) : NULL; } while (0)",
           "", "void exports_craft_plugin_ui_provider_describe(exports_craft_plugin_ui_provider_declarations_t *ret) {",
           f"  ret->ui_version = {ui['ui_version']};"]
    zone = {"left": 0, "right": 1, "bottom": 2}
    kinds = {"number": 0, "length": 1, "angle": 2, "text": 3, "toggle": 4, "choice": 5, "selection": 6}
    sel = {"none": 0, "single": 1, "multi": 2}
    dk = {"part": 0, "assembly": 1, "sketch": 2, "drawing": 3}
    W = {"group": 0, "tabs": 1, "split": 2, "toolbar": 3, "button": 4, "form": 5, "item_list": 6, "item_tree": 7, "table": 8,
         "chart": 9, "text": 10, "progress": 11, "empty_state": 12}
    out.append(f"  ARR(ret->panels, craft_plugin_ui_panel_spec_t, {len(ui['panels'])});")
    for pi, p in enumerate(ui["panels"]):
        P = f"ret->panels.ptr[{pi}]"
        out += [f"  {{ craft_plugin_ui_panel_spec_t *p = &{P};", f"    S(p->id, {cstr(p['id'])}); S(p->title, {cstr(p['title'])});",
                f"    ARR(p->zones, craft_plugin_ui_dock_zone_t, {len(p['zones'])});"]
        out += [f"    p->zones.ptr[{i}] = {zone[z]};" for i, z in enumerate(p["zones"])]
        nodes = p["layout"]["nodes"]
        out += [f"    p->layout.root = {p['layout']['root']};", f"    ARR(p->layout.nodes, craft_plugin_ui_node_t, {len(nodes)});"]
        for ni, n in enumerate(nodes):
            (kind, val), = n["widget"].items()
            w = f"p->layout.nodes.ptr[{ni}].widget"
            out.append(f"    {w}.tag = {W[kind]};")
            if kind == "group":
                out.append(f"    ARR({w}.val.group, uint32_t, {len(val)});")
                out += [f"    {w}.val.group.ptr[{i}] = {c};" for i, c in enumerate(val)]
            elif kind == "tabs":
                out.append(f"    ARR({w}.val.tabs, craft_plugin_ui_tab_t, {len(val)});")
                for i, t in enumerate(val):
                    out.append(f"    S({w}.val.tabs.ptr[{i}].label, {cstr(t['label'])}); {w}.val.tabs.ptr[{i}].child = {t['child']};")
            elif kind == "toolbar":
                out.append(f"    ARR({w}.val.toolbar, craft_plugin_ui_button_spec_t, {len(val)});")
                for i, b in enumerate(val):
                    out.append(f"    S({w}.val.toolbar.ptr[{i}].label, {cstr(b['label'])}); OPT_NONE({w}.val.toolbar.ptr[{i}].icon); "
                               f"S({w}.val.toolbar.ptr[{i}].entry, {cstr(b['entry'])});")
            elif kind == "button":
                out.append(f"    S({w}.val.button.label, {cstr(val['label'])}); OPT_NONE({w}.val.button.icon); S({w}.val.button.entry, {cstr(val['entry'])});")
            elif kind == "form":
                out += [f"    S({w}.val.form.bind, {cstr(val['bind'])});", f"    ARR({w}.val.form.fields, craft_plugin_ui_field_t, {len(val['fields'])});"]
                for i, f in enumerate(val["fields"]):
                    F = f"{w}.val.form.fields.ptr[{i}]"
                    out.append(f"    S({F}.key, {cstr(f['key'])}); S({F}.label, {cstr(f['label'])}); {F}.kind = {kinds[f['kind']]};")
                    out.append(f"    ARR({F}.choices, panel_plugin_string_t, {len(f['choices'])});")
                    out += [f"    S({F}.choices.ptr[{j}], {cstr(c)});" for j, c in enumerate(f["choices"])]
                    out.append(f"    OPT_SOME({F}.on_change, {cstr(f['on_change'])});" if f["on_change"] else f"    OPT_NONE({F}.on_change);")
            elif kind == "table":
                T = f"{w}.val.table"
                out += [f"    S({T}.bind, {cstr(val['bind'])}); S({T}.row_id, {cstr(val['row_id'])}); {T}.select = {sel[val['select']]};",
                        f"    ARR({T}.columns, craft_plugin_ui_column_t, {len(val['columns'])});"]
                for i, c in enumerate(val["columns"]):
                    C = f"{T}.columns.ptr[{i}]"
                    out.append(f"    S({C}.key, {cstr(c['key'])}); S({C}.label, {cstr(c['label'])}); "
                               + (f"OPT_SOME({C}.unit, {cstr(c['unit'])});" if c["unit"] else f"OPT_NONE({C}.unit);"))
                out.append(f"    OPT_SOME({T}.on_select, {cstr(val['on_select'])});" if val["on_select"] else f"    OPT_NONE({T}.on_select);")
                out.append(f"    OPT_NONE({T}.on_edit);")
            elif kind in ("text", "progress", "empty_state"):
                out.append(f"    S({w}.val.{kind}, {cstr(val)});")
        out.append("  }")
    ws = ui["workspaces"]
    out.append(f"  ARR(ret->workspaces, craft_plugin_ui_workspace_spec_t, {len(ws)});")
    for wi, w in enumerate(ws):
        out += [f"  {{ craft_plugin_ui_workspace_spec_t *w = &ret->workspaces.ptr[{wi}];",
                f"    S(w->id, {cstr(w['id'])}); S(w->name, {cstr(w['name'])}); S(w->icon, {cstr(w['icon'])});",
                f"    ARR(w->applies_to, craft_plugin_ui_design_kind_t, {len(w['applies_to'])});"]
        out += [f"    w->applies_to.ptr[{i}] = {dk[a]};" for i, a in enumerate(w["applies_to"])]
        out.append(f"    ARR(w->ribbon, craft_plugin_ui_ribbon_tab_t, {len(w['ribbon'])});")
        for ti, t in enumerate(w["ribbon"]):
            R = f"w->ribbon.ptr[{ti}]"
            out += [f"    S({R}.name, {cstr(t['name'])});", f"    ARR({R}.groups, craft_plugin_ui_ribbon_group_t, {len(t['groups'])});"]
            for gi, g in enumerate(t["groups"]):
                G = f"{R}.groups.ptr[{gi}]"
                out += [f"    S({G}.name, {cstr(g['name'])});", f"    ARR({G}.entries, panel_plugin_string_t, {len(g['entries'])});"]
                out += [f"    S({G}.entries.ptr[{ei}], {cstr(e)});" for ei, e in enumerate(g["entries"])]
        out.append(f"    ARR(w->panels, craft_plugin_ui_tuple2_dock_zone_list_string_t, {len(w['panels'])});")
        for pi, (z, ids) in enumerate(w["panels"]):
            Q = f"w->panels.ptr[{pi}]"
            out += [f"    {Q}.f0 = {zone[z]};", f"    ARR({Q}.f1, panel_plugin_string_t, {len(ids)});"]
            out += [f"    S({Q}.f1.ptr[{i}], {cstr(x)});" for i, x in enumerate(ids)]
        out.append(f"    ARR(w->builtin_panels, panel_plugin_string_t, {len(w['builtin_panels'])});")
        out += [f"    S(w->builtin_panels.ptr[{i}], {cstr(x)});" for i, x in enumerate(w["builtin_panels"])]
        out.append(f"    OPT_SOME(w->on_enter, {cstr(w['on_enter'])});" if w.get("on_enter") else "    OPT_NONE(w->on_enter);")
        out.append(f"    OPT_SOME(w->on_exit, {cstr(w['on_exit'])});" if w.get("on_exit") else "    OPT_NONE(w->on_exit);")
        out.append("  }")
    out.append("}")
    out.append("const char *PANEL_IDS[] = {" + ", ".join(cstr(p["id"]) for p in ui["panels"]) + "};")
    out.append(f"const int PANEL_COUNT = {len(ui['panels'])};")
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    m = manifest()
    b = Path(__file__).parent / "build"
    b.mkdir(exist_ok=True)
    # layouts go to separate files (the manifest itself is capped at 16 KiB); describe() keeps them inline
    (b / "layouts").mkdir(exist_ok=True)
    disk = json.loads(json.dumps(m))
    for p in disk["runtime"]["ui"]["panels"]:
        f = f"layouts/{p['id']}.json"
        (b / f).write_text(json.dumps(p["layout"], indent=1))
        p["layout"] = {"file": f}
    (b / "plugin.json").write_text(json.dumps(disk, indent=1))
    (b / "describe.c").write_text(emit_c(m))
    n_widgets = sum(len(p["layout"]["nodes"]) for p in m["runtime"]["ui"]["panels"])
    print(f"entries {len(m['runtime']['entries'])}, panels {len(m['runtime']['ui']['panels'])}, nodes {n_widgets}, "
          f"manifest {len((b / 'plugin.json').read_bytes())} bytes")
