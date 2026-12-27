"""Circuit simulation workbench: ngspice in batch mode."""
from __future__ import annotations

import re
from pathlib import Path

from .common import find_program, missing, run

INSTALL = "Linux: apt install ngspice | Windows: ngspice.sourceforge.io (ngspice_con.exe), set NGSPICE=path"


def spice_run(netlist: str, name: str = "circuit", workdir: str = ".") -> dict:
    """Run a SPICE netlist. Put results in `.meas` statements (they are parsed into `measurements`).
    Optionally add `.control ... wrdata out.csv v(node) ... .endc` to dump waveforms to a CSV file."""
    ng = find_program("ngspice", "ngspice_con", "ngspice_con.exe", env_var="NGSPICE")
    if not ng:
        return missing("ngspice", INSTALL)
    wd = Path(workdir)
    wd.mkdir(parents=True, exist_ok=True)
    cir = wd / f"{name}.cir"
    text = netlist.strip()
    if not text.lower().rstrip().endswith(".end"):
        text += "\n.end"
    if not text.startswith("*") and not text.lower().startswith("."):
        text = f"* {name}\n" + text
    cir.write_text(text + "\n", encoding="utf-8")
    log = wd / f"{name}.log"
    r = run([ng, "-b", "-o", str(log), str(cir)], cwd=wd, timeout=600)
    out = log.read_text(errors="replace") if log.exists() else r.get("stdout", "")
    wanted = {m.group(1).lower() for m in re.finditer(r"^\s*\.meas\w*\s+\w+\s+(\w+)", text, re.I | re.M)}
    meas = {}
    for m in re.finditer(r"^\s*([A-Za-z_][\w]*)\s*=\s*([-+0-9.eE]+)", out, re.M):
        try:
            if m.group(1).lower() in wanted:
                meas[m.group(1).lower()] = float(m.group(2))
        except ValueError:
            pass
    errors = [l for l in out.splitlines() if re.search(r"\berror\b", l, re.I)][:10]
    return {"ok": r["ok"] and not errors, "measurements": meas, "errors": errors,
            "netlist": str(cir), "log": str(log), "log_tail": out[-2500:]}
