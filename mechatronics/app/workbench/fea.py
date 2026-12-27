"""FEA workbench: STEP (exported from Mechatronics Studio) -> Gmsh 2nd-order tet mesh -> CalculiX linear static.

Boundary conditions are picked geometrically so an LLM can state them without face ids:
  selector string  "x_min" | "x_max" | "y_min" | "y_max" | "z_min" | "z_max"  (nodes on that side
                   of the part's bounding box, within `tol_mm`)
  or a box         [xmin, ymin, zmin, xmax, ymax, zmax] in mm.
Units: mm, N, MPa, tonne/mm^3.
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path

from .common import find_program, missing, run
from .materials import get_material

INSTALL_CCX = "Linux: apt install calculix-ccx | Windows: CalculiX from bConverged or calculix.de, set CCX=path\\ccx.exe"
INSTALL_GMSH = "Install Gmsh (gmsh.info) and put gmsh.exe on PATH or set GMSH; developers can also `pip install gmsh`"

# gmsh 10-node tet ordering -> CalculiX/Abaqus C3D10 ordering (swap last two mid-edge nodes)
_TET10 = [0, 1, 2, 3, 4, 5, 6, 7, 9, 8]


def _select(nodes: dict[int, tuple], sel, bbox, tol):
    if isinstance(sel, str):
        m = re.fullmatch(r"([xyz])_(min|max)", sel.strip().lower())
        if not m:
            raise ValueError(f"bad selector '{sel}': use x_min..z_max or a 6-number box")
        ax = "xyz".index(m.group(1))
        target = bbox[0][ax] if m.group(2) == "min" else bbox[1][ax]
        return [n for n, c in nodes.items() if abs(c[ax] - target) <= tol]
    if isinstance(sel, (list, tuple)) and len(sel) == 6:
        x0, y0, z0, x1, y1, z1 = sel
        return [n for n, (x, y, z) in nodes.items()
                if x0 - tol <= x <= x1 + tol and y0 - tol <= y <= y1 + tol and z0 - tol <= z <= z1 + tol]
    raise ValueError("selector must be a string like 'x_min' or [xmin,ymin,zmin,xmax,ymax,zmax]")


def _step_bbox(step: Path):
    """Approximate part bounding box from the STEP file's points (for default mesh sizing)."""
    pts = re.findall(r"CARTESIAN_POINT\s*\(\s*'[^']*'\s*,\s*\(\s*([-+0-9.eE]+)\s*,\s*([-+0-9.eE]+)\s*,\s*([-+0-9.eE]+)", step.read_text(errors="replace"))
    if not pts:
        return None
    xs, ys, zs = zip(*((float(a), float(b), float(c)) for a, b, c in pts))
    return (min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs))


def _mesh_cli(gmsh_exe: str, step: Path, size: float | None, wd: Path):
    """Mesh with the gmsh program as a separate process (keeps GPL gmsh out of this process)."""
    bb = _step_bbox(step)
    diag = math.dist(*bb) if bb else 100.0
    h = size or max(diag / 25.0, 0.5)
    out = wd / "mesh.inp"
    r = run([gmsh_exe, str(step), "-3", "-order", "2", "-clmax", f"{h}", "-clmin", f"{h / 4}",
             "-setnumber", "Mesh.HighOrderOptimize", "1", "-setstring", "Geometry.OCCTargetUnit", "MM",
             "-format", "inp", "-o", str(out), "-v", "2"], cwd=wd, timeout=1800)
    if not out.exists():
        raise RuntimeError("gmsh failed: " + (r.get("stdout", "") + r.get("stderr", ""))[-800:])
    nodes, elems, mode = {}, [], None
    for line in out.read_text().splitlines():
        if line.startswith("*"):
            low = line.lower().replace(" ", "")
            mode = "n" if low.startswith("*node") else ("e" if "type=c3d10" in low else None)
            continue
        if mode == "n":
            p = line.split(",")
            nodes[int(p[0])] = (float(p[1]), float(p[2]), float(p[3]))
        elif mode == "e":
            p = [int(x) for x in line.replace(",", " ").split()]
            elems.append((p[0], p[1:11]))  # gmsh writes C3D10 already in Abaqus/CalculiX node order
    used = {n for _, c in elems for n in c}
    nodes = {k: v for k, v in nodes.items() if k in used}
    xs, ys, zs = zip(*nodes.values()) if nodes else ((0,), (0,), (0,))
    return nodes, elems, ((min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs))), h


def _mesh(step: Path, size: float | None):
    import gmsh
    gmsh.initialize(["-noenv"], interruptible=False)  # agent runs tools off the main thread
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.option.setString("Geometry.OCCTargetUnit", "MM")
        gmsh.model.add("part")
        gmsh.model.occ.importShapes(str(step))
        gmsh.model.occ.synchronize()
        xmin, ymin, zmin, xmax, ymax, zmax = gmsh.model.getBoundingBox(-1, -1)
        diag = math.dist((xmin, ymin, zmin), (xmax, ymax, zmax))
        h = size or max(diag / 25.0, 0.5)
        gmsh.option.setNumber("Mesh.MeshSizeMax", h)
        gmsh.option.setNumber("Mesh.MeshSizeMin", h / 4)
        gmsh.option.setNumber("Mesh.ElementOrder", 2)
        gmsh.option.setNumber("Mesh.HighOrderOptimize", 1)
        gmsh.model.mesh.generate(3)
        tags, coords, _ = gmsh.model.mesh.getNodes()
        nodes = {int(t): (coords[3 * i], coords[3 * i + 1], coords[3 * i + 2]) for i, t in enumerate(tags)}
        etypes, etags, enodes = gmsh.model.mesh.getElements(3)
        elems = []
        for et, tg, nd in zip(etypes, etags, enodes):
            if et != 11:  # 11 = 10-node tetrahedron
                continue
            for i, t in enumerate(tg):
                conn = [int(x) for x in nd[10 * i: 10 * i + 10]]
                elems.append((int(t), [conn[k] for k in _TET10]))
        return nodes, elems, ((xmin, ymin, zmin), (xmax, ymax, zmax)), h
    finally:
        gmsh.finalize()


def _write_inp(path: Path, nodes, elems, mat, fixed, loads, gravity):
    E, nu, rho = mat["E_MPa"], mat["poisson"], mat["density_g_cm3"] * 1e-9  # tonne/mm^3
    L = ["*HEADING", "mstudio-agent linear static", "*NODE, NSET=NALL"]
    L += [f"{n}, {x:.6f}, {y:.6f}, {z:.6f}" for n, (x, y, z) in nodes.items()]
    L.append("*ELEMENT, TYPE=C3D10, ELSET=EALL")
    L += [f"{e}, " + ", ".join(map(str, c)) for e, c in elems]
    L.append("*NSET, NSET=NFIX")
    L += [", ".join(map(str, fixed[i:i + 12])) for i in range(0, len(fixed), 12)]
    L += ["*MATERIAL, NAME=MAT", "*ELASTIC", f"{E}, {nu}", "*DENSITY", f"{rho:.4e}",
          "*SOLID SECTION, ELSET=EALL, MATERIAL=MAT", "*STEP", "*STATIC",
          "*BOUNDARY", "NFIX, 1, 3, 0.0"]
    if loads:
        L.append("*CLOAD")
        for n, (fx, fy, fz) in loads:
            for dof, f in ((1, fx), (2, fy), (3, fz)):
                if f:
                    L.append(f"{n}, {dof}, {f:.6e}")
    if gravity:
        g = [c * 9810.0 for c in gravity]  # mm/s^2 per g
        mag = math.sqrt(sum(c * c for c in g))
        L += ["*DLOAD", f"EALL, GRAV, {mag:.3f}, {g[0] / mag:.6f}, {g[1] / mag:.6f}, {g[2] / mag:.6f}"]
    L += ["*NODE PRINT, NSET=NALL", "U", "*EL PRINT, ELSET=EALL", "S",
          "*NODE FILE", "U", "*EL FILE", "S", "*END STEP"]
    path.write_text("\n".join(L) + "\n", encoding="utf-8")


def _parse_dat(dat: Path, fields: dict | None = None):
    umax, unode = 0.0, None
    vm_max, vm_elem = 0.0, None
    mode = None
    U = fields.setdefault("u", {}) if fields is not None else None
    EV = fields.setdefault("evm", {}) if fields is not None else None
    for line in dat.read_text(errors="replace").splitlines():
        s = line.strip()
        if s.startswith("displacements"):
            mode = "u"; continue
        if s.startswith("stresses"):
            mode = "s"; continue
        if not s or not s[0].isdigit():
            continue
        p = s.split()
        try:
            if mode == "u" and len(p) >= 4:
                uv = [float(v) for v in p[1:4]]
                u = math.sqrt(sum(v * v for v in uv))
                if U is not None:
                    U[int(p[0])] = uv
                if u > umax:
                    umax, unode = u, int(p[0])
            elif mode == "s" and len(p) >= 8:
                sx, sy, sz, sxy, sxz, syz = map(float, p[2:8])
                vm = math.sqrt(0.5 * ((sx - sy) ** 2 + (sy - sz) ** 2 + (sz - sx) ** 2)
                               + 3 * (sxy ** 2 + sxz ** 2 + syz ** 2))
                if EV is not None:
                    acc = EV.setdefault(int(p[0]), [0.0, 0])
                    acc[0] += vm
                    acc[1] += 1
                if vm > vm_max:
                    vm_max, vm_elem = vm, int(p[0])
        except ValueError:
            continue
    return umax, unode, vm_max, vm_elem


def _write_field(path: Path, nodes, elems, fields, yield_mpa):
    """Surface mesh (tet corner faces seen once) with nodal von Mises and displacement, for the 3D viewer."""
    faces: dict = {}
    node_vm: dict = {}
    for eid, c in elems:
        acc = fields["evm"].get(eid)
        evm = acc[0] / acc[1] if acc else 0.0
        for n in c[:4]:
            a = node_vm.setdefault(n, [0.0, 0])
            a[0] += evm
            a[1] += 1
        a0, a1, a2, a3 = c[:4]
        for tri, opp in (((a0, a1, a2), a3), ((a0, a1, a3), a2), ((a0, a2, a3), a1), ((a1, a2, a3), a0)):
            key = tuple(sorted(tri))
            if key in faces:
                faces[key] = None
                continue
            p0, p1, p2, po = nodes[tri[0]], nodes[tri[1]], nodes[tri[2]], nodes[opp]
            u = [p1[i] - p0[i] for i in range(3)]
            v = [p2[i] - p0[i] for i in range(3)]
            n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]
            inward = sum(n[i] * (po[i] - p0[i]) for i in range(3)) > 0
            faces[key] = (tri[0], tri[2], tri[1]) if inward else tri  # outward winding
    tris = [t for t in faces.values() if t is not None]
    idx, pos, vm, disp = {}, [], [], []
    for t in tris:
        for n in t:
            if n not in idx:
                idx[n] = len(idx)
                pos.extend(round(v, 4) for v in nodes[n])
                a = node_vm.get(n, [0.0, 1])
                vm.append(round(a[0] / max(a[1], 1), 4))
                disp.extend(round(v, 7) for v in fields["u"].get(n, [0.0, 0.0, 0.0]))
    out = {"units": {"length": "mm", "stress": "MPa"}, "positions": pos,
           "indices": [idx[n] for t in tris for n in t], "von_mises": vm, "displacement": disp,
           "vm_min": min(vm) if vm else 0, "vm_max": max(vm) if vm else 0, "yield_MPa": yield_mpa}
    path.write_text(json.dumps(out, separators=(",", ":")), encoding="utf-8")


def fea_static(step_path: str, material: str, fixed: object, load_region: object | None = None,
               force_n: list[float] | None = None, gravity_g: list[float] | None = None,
               mesh_size_mm: float | None = None, tol_mm: float = 0.05, workdir: str | None = None,
               max_deflection_mm: float | None = None, safety_factor_target: float = 2.0) -> dict:
    """Linear static FEA. force_n is the TOTAL force vector [Fx,Fy,Fz] spread over load_region nodes."""
    ccx = find_program("ccx", "ccx_2.21", "ccx_2.22", "ccx.exe", env_var="CCX")
    if not ccx:
        return missing("CalculiX ccx", INSTALL_CCX)
    gmsh_exe = find_program("gmsh", "gmsh.exe", env_var="GMSH")
    if not gmsh_exe:
        try:
            import gmsh  # noqa: F401  (developer fallback: in-process module)
        except Exception as e:
            return {"ok": False, "error": f"gmsh not found: {e}", "install": INSTALL_GMSH}
    step = Path(step_path)
    if not step.exists():
        return {"ok": False, "error": f"STEP not found: {step}. Export it from Mechatronics Studio first (export tool)."}
    mat = get_material(material)
    if not mat:
        return {"ok": False, "error": f"unknown material '{material}' (use material_list)"}
    wd = Path(workdir) if workdir else step.parent / f"fea_{step.stem}"
    wd.mkdir(parents=True, exist_ok=True)

    nodes, elems, bbox, h = _mesh_cli(gmsh_exe, step, mesh_size_mm, wd) if gmsh_exe else _mesh(step, mesh_size_mm)
    if not elems:
        return {"ok": False, "error": "meshing produced no tetrahedra (is the STEP a closed solid?)"}
    fixed_nodes = _select(nodes, fixed, bbox, tol_mm)
    if not fixed_nodes:
        return {"ok": False, "error": f"fixed selector {fixed!r} matched no nodes; bbox={bbox}"}
    loads = []
    if force_n and load_region is not None:
        ln = _select(nodes, load_region, bbox, tol_mm)
        if not ln:
            return {"ok": False, "error": f"load selector {load_region!r} matched no nodes; bbox={bbox}"}
        per = [f / len(ln) for f in force_n]
        loads = [(n, per) for n in ln]
    inp = wd / "job.inp"
    _write_inp(inp, nodes, elems, mat, fixed_nodes, loads, gravity_g)
    r = run([ccx, "-i", "job"], cwd=wd, timeout=1800, env={"OMP_NUM_THREADS": "4"})
    dat = wd / "job.dat"
    if not dat.exists() or not r["ok"]:
        return {"ok": False, "error": "CalculiX failed", "log": r.get("stdout", "")[-3000:], "workdir": str(wd)}
    fields: dict = {}
    umax, unode, vm, velem = _parse_dat(dat, fields)
    try:
        _write_field(wd / "field.json", nodes, elems, fields, mat["yield_MPa"])
    except Exception as e:  # the viewer field is a convenience; never fail the analysis for it
        (wd / "field_error.txt").write_text(str(e), encoding="utf-8")
    yld = mat["yield_MPa"]
    sf = yld / vm if vm > 0 else float("inf")
    verdict = "PASS" if sf >= safety_factor_target and (max_deflection_mm is None or umax <= max_deflection_mm) else "REVISE"
    result = {
        "ok": True, "verdict": verdict, "material": mat["name"],
        "mesh": {"nodes": len(nodes), "elements_C3D10": len(elems), "size_mm": round(h, 3)},
        "bbox_mm": [list(map(lambda v: round(v, 3), bbox[0])), list(map(lambda v: round(v, 3), bbox[1]))],
        "fixed_nodes": len(fixed_nodes), "loaded_nodes": len(loads),
        "max_displacement_mm": round(umax, 5), "max_displacement_node": unode,
        "max_von_mises_MPa": round(vm, 3), "max_von_mises_element": velem,
        "yield_MPa": yld, "safety_factor": round(sf, 2), "safety_factor_target": safety_factor_target,
        "results_frd": str(wd / "job.frd"), "input_deck": str(inp), "field": str(wd / "field.json"),
        "notes": ["Peak stress at a fixed edge or point load is often a singularity: check it converges "
                  "when mesh_size_mm is halved before redesigning.",
                  "Printed parts are anisotropic: material values are XY; Z strength is ~50-70 %."],
    }
    (wd / "summary.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


def fea_convergence(step_path: str, material: str, fixed: object, load_region: object, force_n: list[float],
                    sizes_mm: list[float] | None = None) -> dict:
    """Run fea_static at decreasing mesh sizes to check that peak stress / deflection converge."""
    out = []
    for s in sizes_mm or [4.0, 2.0, 1.0]:
        r = fea_static(step_path, material, fixed, load_region, force_n, mesh_size_mm=s,
                       workdir=str(Path(step_path).parent / f"fea_conv_{s:g}"))
        if not r.get("ok"):
            return r
        out.append({"size_mm": s, "nodes": r["mesh"]["nodes"], "max_vm_MPa": r["max_von_mises_MPa"],
                    "max_u_mm": r["max_displacement_mm"]})
    change = abs(out[-1]["max_u_mm"] - out[-2]["max_u_mm"]) / max(out[-1]["max_u_mm"], 1e-12)
    return {"ok": True, "runs": out, "deflection_change_last_refinement_pct": round(100 * change, 2),
            "converged_deflection": change < 0.05}
