"""PCB workbench: KiCad 8/9 via kicad-cli, plus board-outline generation for the Mechatronics Studio <-> KiCad loop.

Loop: Mechatronics Studio enclosure -> kicad_board_outline (.kicad_pcb with Edge.Cuts + mounting holes)
      -> PCB designer lays out in KiCad -> kicad_drc / exports -> Mechatronics Studio `open`/import of the
      .kicad_pcb (linked component; Update Links after each board revision).
"""
from __future__ import annotations

import csv
import io
import uuid
from pathlib import Path

from .common import find_program, missing, run

INSTALL = "Install KiCad 8 or 9 (kicad.org); kicad-cli ships with it. Windows: set KICAD_CLI=C:\\Program Files\\KiCad\\9.0\\bin\\kicad-cli.exe"


def _cli():
    return find_program("kicad-cli", "kicad-cli.exe", env_var="KICAD_CLI")


def kicad_erc(schematic: str) -> dict:
    cli = _cli()
    if not cli:
        return missing("kicad-cli", INSTALL)
    out = str(Path(schematic).with_suffix(".erc.rpt"))
    r = run([cli, "sch", "erc", "--severity-all", "-o", out, schematic])
    r["report"] = Path(out).read_text(errors="replace")[-6000:] if Path(out).exists() else ""
    return r


def kicad_drc(board: str) -> dict:
    cli = _cli()
    if not cli:
        return missing("kicad-cli", INSTALL)
    out = str(Path(board).with_suffix(".drc.rpt"))
    r = run([cli, "pcb", "drc", "--severity-all", "--schematic-parity", "-o", out, board])
    r["report"] = Path(out).read_text(errors="replace")[-6000:] if Path(out).exists() else ""
    return r


def kicad_export(source: str, what: str, output: str = "") -> dict:
    """what: netlist | bom (schematic) | gerbers | drill | step | pos | svg (board)."""
    cli = _cli()
    if not cli:
        return missing("kicad-cli", INSTALL)
    src = Path(source)
    out = output or str(src.parent / {"netlist": f"{src.stem}.net", "bom": f"{src.stem}_bom.csv",
                                      "gerbers": "gerbers", "drill": "gerbers", "step": f"{src.stem}.step",
                                      "pos": f"{src.stem}_pos.csv", "svg": f"{src.stem}.svg"}[what])
    cmds = {
        "netlist": ["sch", "export", "netlist", "-o", out],
        "bom": ["sch", "export", "bom", "-o", out],
        "gerbers": ["pcb", "export", "gerbers", "-o", out + "/"],
        "drill": ["pcb", "export", "drill", "-o", out + "/"],
        "step": ["pcb", "export", "step", "--subst-models", "-o", out],
        "pos": ["pcb", "export", "pos", "--format", "csv", "--units", "mm", "-o", out],
        "svg": ["pcb", "export", "svg", "--layers", "F.Cu,B.Cu,Edge.Cuts", "-o", out],
    }
    if what not in cmds:
        return {"ok": False, "error": f"unknown export '{what}'"}
    if what in ("gerbers", "drill"):
        Path(out).mkdir(parents=True, exist_ok=True)
    r = run([cli, *cmds[what], str(src)], timeout=900)
    r["output"] = out
    return r


def _u():
    return str(uuid.uuid4())


def kicad_board_outline(path: str, width_mm: float, height_mm: float, corner_radius_mm: float = 3.0,
                        holes: list[list[float]] | None = None, hole_diameter_mm: float = 3.2,
                        thickness_mm: float = 1.6, title: str = "mstudio-agent board") -> dict:
    """Write a new KiCad board with a rounded-rectangle Edge.Cuts outline and M3 mounting holes.
    holes: [[x, y], ...] in mm from the lower-left corner (default: 4 corners inset 4 mm)."""
    w, h, r = float(width_mm), float(height_mm), max(0.0, min(corner_radius_mm, width_mm / 2, height_mm / 2))
    if holes is None:
        i = 4.0
        holes = [[i, i], [w - i, i], [w - i, h - i], [i, h - i]]
    # KiCad Y axis points down; put the board's lower-left at (0, h) so Mechatronics Studio import lands it at origin.
    def P(x, y):
        return f"{x:.4f} {h - y:.4f}"
    g = []
    lines = [((r, 0), (w - r, 0)), ((w, r), (w, h - r)), ((w - r, h), (r, h)), ((0, h - r), (0, r))]
    for (a, b) in lines:
        g.append(f'  (gr_line (start {P(*a)}) (end {P(*b)}) (stroke (width 0.1) (type default)) (layer "Edge.Cuts") (uuid "{_u()}"))')
    if r > 0:
        import math
        k = r * (1 - math.cos(math.pi / 4))
        arcs = [((0, r), (k, k), (r, 0)), ((w - r, 0), (w - k, k), (w, r)),
                ((w, h - r), (w - k, h - k), (w - r, h)), ((r, h), (k, h - k), (0, h - r))]
        for s, m, e in arcs:
            g.append(f'  (gr_arc (start {P(*s)}) (mid {P(*m)}) (end {P(*e)}) (stroke (width 0.1) (type default)) (layer "Edge.Cuts") (uuid "{_u()}"))')
    fps = []
    pad = hole_diameter_mm + 2.8
    for n, (x, y) in enumerate(holes, 1):
        fps.append(f'''  (footprint "MountingHole:MountingHole_3.2mm_M3_Pad" (layer "F.Cu") (uuid "{_u()}")
    (at {P(x, y)})
    (property "Reference" "H{n}" (at 0 -3.2 0) (layer "F.SilkS") (uuid "{_u()}") (effects (font (size 1 1) (thickness 0.15))))
    (property "Value" "MountingHole_M3" (at 0 3.2 0) (layer "F.Fab") (uuid "{_u()}") (effects (font (size 1 1) (thickness 0.15))))
    (attr exclude_from_pos_files exclude_from_bom)
    (pad "1" thru_hole circle (at 0 0) (size {pad:.2f} {pad:.2f}) (drill {hole_diameter_mm:.2f}) (layers "*.Cu" "*.Mask") (uuid "{_u()}"))
  )''')
    text = f'''(kicad_pcb (version 20240108) (generator "mstudio-agent") (generator_version "0.1")
  (general (thickness {thickness_mm}) (legacy_teardrops no))
  (paper "A4")
  (title_block (title "{title}"))
  (layers
    (0 "F.Cu" signal) (31 "B.Cu" signal)
    (36 "B.SilkS" user "B.Silkscreen") (37 "F.SilkS" user "F.Silkscreen")
    (38 "B.Mask" user) (39 "F.Mask" user) (44 "Edge.Cuts" user)
    (46 "B.CrtYd" user "B.Courtyard") (47 "F.CrtYd" user "F.Courtyard")
    (48 "B.Fab" user) (49 "F.Fab" user))
  (setup (pad_to_mask_clearance 0))
  (net 0 "")
{chr(10).join(fps)}
{chr(10).join(g)}
)
'''
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return {"ok": True, "board": str(p), "outline_mm": [w, h], "corner_radius_mm": r,
            "holes_mm": holes, "next": "Open in KiCad to place parts and route; import the board into "
                                         "Mechatronics Studio with the `open` tool (it stays linked; use Update Links)."}


def netlist_csv_check(csv_text: str) -> dict:
    """Lint the agent's netlist CSV (net,ref,pin,...): single-pin nets, pins on two nets, unnamed nets."""
    rows = list(csv.DictReader(io.StringIO(csv_text)))
    if not rows or not {"net", "ref", "pin"} <= set(rows[0].keys()):
        return {"ok": False, "error": "CSV needs header columns net,ref,pin"}
    nets: dict[str, list[str]] = {}
    pin_net: dict[str, str] = {}
    issues = []
    for r in rows:
        pin = f"{r['ref']}.{r['pin']}"
        nets.setdefault(r["net"], []).append(pin)
        if pin in pin_net and pin_net[pin] != r["net"]:
            issues.append(f"{pin} is on both {pin_net[pin]} and {r['net']}")
        pin_net[pin] = r["net"]
    for n, pins in nets.items():
        if not n.strip():
            issues.append(f"unnamed net on {pins}")
        elif len(pins) == 1:
            issues.append(f"net {n} has a single pin ({pins[0]}) - unconnected?")
    return {"ok": not issues, "nets": len(nets), "pins": len(pin_net), "issues": issues}
