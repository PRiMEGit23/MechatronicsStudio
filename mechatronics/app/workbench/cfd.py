"""CFD workbench (experimental): OpenFOAM external/internal incompressible flow from an STL.

Writes a complete simpleFoam case (blockMesh background box + snappyHexMesh around the STL,
k-omega SST, inlet velocity along +X), and runs it when OpenFOAM is on PATH. Without OpenFOAM it
still writes the case so it can be run on another machine (e.g. WSL / Docker `openfoam/openfoam*`).
Export the STL from Mechatronics Studio first (export tool, format stl, units mm -> scaled to m here).
"""
from __future__ import annotations

import shutil
from pathlib import Path

from .common import find_program, run

HDR = """FoamFile {{ version 2.0; format ascii; class {cls}; object {obj}; }}
"""


def _w(case: Path, rel: str, cls: str, body: str):
    p = case / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(HDR.format(cls=cls, obj=p.name) + body, encoding="utf-8")


def cfd_case(stl_path: str, case_dir: str, velocity_m_s: float = 5.0, domain_scale: float = 4.0,
             bbox_mm: list[float] | None = None, cell_size_mm: float | None = None,
             refine_level: int = 2, iterations: int = 500, run_solver: bool = True) -> dict:
    """bbox_mm: the part's [xmin,ymin,zmin,xmax,ymax,zmax] from Mechatronics Studio `measure` (needed to size the domain)."""
    stl = Path(stl_path)
    if not stl.exists():
        return {"ok": False, "error": f"STL not found: {stl}"}
    if not bbox_mm or len(bbox_mm) != 6:
        return {"ok": False, "error": "pass bbox_mm from Mechatronics Studio measure (part bounding box in mm)"}
    case = Path(case_dir)
    (case / "constant" / "triSurface").mkdir(parents=True, exist_ok=True)
    shutil.copy(stl, case / "constant" / "triSurface" / "part.stl")
    s = 0.001
    x0, y0, z0, x1, y1, z1 = [v * s for v in bbox_mm]
    L = max(x1 - x0, y1 - y0, z1 - z0)
    cx, cy, cz = (x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2
    d = domain_scale * L
    bx0, bx1 = cx - d, cx + 2 * d
    by0, by1, bz0, bz1 = cy - d, cy + d, cz - d, cz + d
    h = (cell_size_mm * s) if cell_size_mm else L / 8
    nx, ny, nz = (max(4, int((bx1 - bx0) / h)), max(4, int((by1 - by0) / h)), max(4, int((bz1 - bz0) / h)))
    loc = (bx0 + 0.05 * (bx1 - bx0), by0 + 0.05 * (by1 - by0), bz0 + 0.05 * (bz1 - bz0))
    _w(case, "system/controlDict", "dictionary", f"""application simpleFoam; startFrom latestTime; startTime 0;
stopAt endTime; endTime {iterations}; deltaT 1; writeControl timeStep; writeInterval {iterations};
purgeWrite 1; writeFormat ascii; writePrecision 6; runTimeModifiable true;
functions {{ forces {{ type forceCoeffs; libs (forces); patches (part); rho rhoInf; rhoInf 1.225;
  liftDir (0 0 1); dragDir (1 0 0); CofR ({cx} {cy} {cz}); pitchAxis (0 1 0); magUInf {velocity_m_s};
  lRef {L}; Aref {L * L}; writeControl timeStep; writeInterval 1; }} }}
""")
    _w(case, "system/blockMeshDict", "dictionary", f"""scale 1;
vertices ( ({bx0} {by0} {bz0}) ({bx1} {by0} {bz0}) ({bx1} {by1} {bz0}) ({bx0} {by1} {bz0})
           ({bx0} {by0} {bz1}) ({bx1} {by0} {bz1}) ({bx1} {by1} {bz1}) ({bx0} {by1} {bz1}) );
blocks ( hex (0 1 2 3 4 5 6 7) ({nx} {ny} {nz}) simpleGrading (1 1 1) );
boundary ( inlet {{ type patch; faces ((0 4 7 3)); }} outlet {{ type patch; faces ((1 2 6 5)); }}
  walls {{ type patch; faces ((0 1 5 4) (3 7 6 2) (0 3 2 1) (4 5 6 7)); }} );
""")
    _w(case, "system/snappyHexMeshDict", "dictionary", f"""castellatedMesh true; snap true; addLayers false;
geometry {{ part.stl {{ type triSurfaceMesh; name part; }} }}
castellatedMeshControls {{ maxLocalCells 2000000; maxGlobalCells 8000000; minRefinementCells 10;
  nCellsBetweenLevels 3; features (); refinementSurfaces {{ part {{ level ({refine_level} {refine_level + 1}); }} }}
  resolveFeatureAngle 30; refinementRegions {{}}; locationInMesh ({loc[0]} {loc[1]} {loc[2]}); allowFreeStandingZoneFaces true; }}
snapControls {{ nSmoothPatch 3; tolerance 2.0; nSolveIter 50; nRelaxIter 5; }}
addLayersControls {{ relativeSizes true; layers {{}}; expansionRatio 1.2; finalLayerThickness 0.3; minThickness 0.1;
  nGrow 0; featureAngle 60; nRelaxIter 3; nSmoothSurfaceNormals 1; nSmoothNormals 3; nSmoothThickness 10;
  maxFaceThicknessRatio 0.5; maxThicknessToMedialRatio 0.3; minMedianAxisAngle 90; nBufferCellsNoExtrude 0; nLayerIter 50; }}
meshQualityControls {{ #includeEtc "caseDicts/meshQualityDict" }}
mergeTolerance 1e-6;
""")
    _w(case, "system/fvSchemes", "dictionary", """ddtSchemes { default steadyState; } gradSchemes { default Gauss linear; }
divSchemes { default none; div(phi,U) bounded Gauss linearUpwind grad(U); div(phi,k) bounded Gauss upwind;
  div(phi,omega) bounded Gauss upwind; div((nuEff*dev2(T(grad(U))))) Gauss linear; }
laplacianSchemes { default Gauss linear corrected; } interpolationSchemes { default linear; }
snGradSchemes { default corrected; } wallDist { method meshWave; }
""")
    _w(case, "system/fvSolution", "dictionary", """solvers { p { solver GAMG; smoother GaussSeidel; tolerance 1e-6; relTol 0.1; }
  "(U|k|omega)" { solver smoothSolver; smoother symGaussSeidel; tolerance 1e-6; relTol 0.1; } }
SIMPLE { nNonOrthogonalCorrectors 0; consistent yes; residualControl { p 1e-4; U 1e-5; "(k|omega)" 1e-5; } }
relaxationFactors { equations { U 0.9; ".*" 0.9; } }
""")
    _w(case, "constant/transportProperties", "dictionary", "transportModel Newtonian; nu 1.5e-05;\n")
    _w(case, "constant/momentumTransport", "dictionary", "simulationType RAS; RAS { model kOmegaSST; turbulence on; printCoeffs on; }\n")
    _w(case, "constant/turbulenceProperties", "dictionary", "simulationType RAS; RAS { RASModel kOmegaSST; model kOmegaSST; turbulence on; printCoeffs on; }\n")
    k = 1.5 * (0.05 * velocity_m_s) ** 2
    om = k ** 0.5 / (0.09 ** 0.25 * 0.07 * L)
    fields = {
        "U": ("volVectorField", "[0 1 -1 0 0 0 0]", f"uniform ({velocity_m_s} 0 0)",
              f"inlet {{ type fixedValue; value uniform ({velocity_m_s} 0 0); }} outlet {{ type zeroGradient; }} walls {{ type slip; }} part {{ type noSlip; }}"),
        "p": ("volScalarField", "[0 2 -2 0 0 0 0]", "uniform 0",
              "inlet { type zeroGradient; } outlet { type fixedValue; value uniform 0; } walls { type slip; } part { type zeroGradient; }"),
        "k": ("volScalarField", "[0 2 -2 0 0 0 0]", f"uniform {k}",
              f"inlet {{ type fixedValue; value uniform {k}; }} outlet {{ type zeroGradient; }} walls {{ type slip; }} part {{ type kqRWallFunction; value uniform {k}; }}"),
        "omega": ("volScalarField", "[0 0 -1 0 0 0 0]", f"uniform {om}",
                  f"inlet {{ type fixedValue; value uniform {om}; }} outlet {{ type zeroGradient; }} walls {{ type slip; }} part {{ type omegaWallFunction; value uniform {om}; }}"),
        "nut": ("volScalarField", "[0 2 -1 0 0 0 0]", "uniform 0",
                "inlet { type calculated; value uniform 0; } outlet { type calculated; value uniform 0; } walls { type calculated; value uniform 0; } part { type nutkWallFunction; value uniform 0; }"),
    }
    for name, (cls, dim, internal, bcs) in fields.items():
        _w(case, f"0/{name}", cls, f"dimensions {dim}; internalField {internal}; boundaryField {{ {bcs} }}\n")
    (case / "Allrun").write_text("""#!/bin/sh
cd "${0%/*}" || exit 1
surfaceTransformPoints -scale '(0.001 0.001 0.001)' constant/triSurface/part.stl constant/triSurface/part.stl
blockMesh && snappyHexMesh -overwrite && checkMesh && simpleFoam
""", encoding="utf-8")
    (case / "Allrun").chmod(0o755)
    res = {"ok": True, "case": str(case), "cells_background": nx * ny * nz, "domain_m": [bx0, bx1, by0, by1, bz0, bz1],
           "reference": {"L_m": L, "A_m2": L * L, "U_m_s": velocity_m_s}}
    if run_solver:
        if not find_program("simpleFoam"):
            res["ran"] = False
            res["note"] = ("OpenFOAM not on PATH: case written. Run ./Allrun in an OpenFOAM shell "
                           "(Linux/WSL or `docker run -it -v <case>:/case openfoam/openfoam12-paraview510`).")
        else:
            r = run(["sh", "Allrun"], cwd=case, timeout=7200)
            res["ran"] = True
            res["solver_ok"] = r["ok"]
            res["log_tail"] = r.get("stdout", "")[-2500:]
            coeff = sorted(case.glob("postProcessing/forces/*/*.dat"))
            if coeff:
                last = [l for l in coeff[-1].read_text().splitlines() if l and not l.startswith("#")][-1].split()
                res["last_coefficients_row"] = last
    return res
