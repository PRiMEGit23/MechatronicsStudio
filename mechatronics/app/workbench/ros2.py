"""ROS 2 / robot-description workbench: URDF checks (Mechatronics Studio exports URDF/MJCF/SDF), colcon builds."""
from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

from .common import find_program, missing, run


def urdf_check(urdf_path: str) -> dict:
    """Structural URDF review: single root, tree (no cycles), inertials, joint limits, mesh files."""
    p = Path(urdf_path)
    if not p.exists():
        return {"ok": False, "error": f"not found: {p}. Export from Mechatronics Studio with export(path='…/robot.urdf')"}
    try:
        root = ET.parse(p).getroot()
    except ET.ParseError as e:
        return {"ok": False, "error": f"XML error: {e}"}
    links = {l.get("name"): l for l in root.findall("link")}
    joints = root.findall("joint")
    issues, warn = [], []
    children, parents = {}, {}
    total_mass = 0.0
    for name, l in links.items():
        inert = l.find("inertial")
        if inert is None:
            warn.append(f"link '{name}' has no <inertial> (ignored by physics sims)")
        else:
            m = inert.find("mass")
            mv = float(m.get("value", 0)) if m is not None else 0
            total_mass += mv
            if mv <= 0:
                issues.append(f"link '{name}' mass <= 0")
        for mesh in l.iter("mesh"):
            fn = mesh.get("filename", "")
            if fn and not fn.startswith("package://"):
                mp = (p.parent / fn.replace("file://", "")).resolve()
                if not mp.exists():
                    issues.append(f"link '{name}' mesh missing: {fn}")
    jrows = []
    for j in joints:
        jn, jt = j.get("name"), j.get("type")
        par, ch = j.find("parent").get("link"), j.find("child").get("link")
        if par not in links or ch not in links:
            issues.append(f"joint '{jn}' references unknown link")
        if ch in parents:
            issues.append(f"link '{ch}' has two parents")
        parents[ch] = par
        children.setdefault(par, []).append(ch)
        lim = j.find("limit")
        if jt in ("revolute", "prismatic") and lim is None:
            issues.append(f"joint '{jn}' ({jt}) has no <limit>")
        if lim is not None and jt in ("revolute", "prismatic", "continuous"):
            if float(lim.get("effort", 0)) <= 0:
                warn.append(f"joint '{jn}' effort limit is 0 (set from Stage-1 torque)")
            if float(lim.get("velocity", 0)) <= 0:
                warn.append(f"joint '{jn}' velocity limit is 0")
        axis = j.find("axis")
        jrows.append({"name": jn, "type": jt, "parent": par, "child": ch,
                      "axis": axis.get("xyz") if axis is not None else None,
                      "limit": dict(lim.attrib) if lim is not None else None})
    roots = [l for l in links if l not in parents]
    if len(roots) != 1:
        issues.append(f"expected one root link, found {roots}")
    binary = find_program("check_urdf")
    ext = run([binary, str(p)]) if binary else None
    return {"ok": not issues, "robot": root.get("name"), "links": len(links), "joints": jrows,
            "root": roots[0] if len(roots) == 1 else roots, "total_mass_kg": round(total_mass, 4),
            "issues": issues, "warnings": warn,
            "check_urdf": (ext or {}).get("stdout", "check_urdf not installed (optional: ros-<distro>-urdfdom-tools)")}


def colcon_build(workspace: str, packages: list[str] | None = None) -> dict:
    colcon = find_program("colcon")
    if not colcon:
        return missing("colcon", "Install ROS 2 (Jazzy/Humble) and source its setup script before starting the agent")
    cmd = [colcon, "build", "--symlink-install"] + (["--packages-select", *packages] if packages else [])
    return run(cmd, cwd=workspace, timeout=3600)
