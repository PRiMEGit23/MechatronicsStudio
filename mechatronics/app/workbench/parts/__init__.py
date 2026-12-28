"""The electronics and mechatronics parts library.

Two sources, one search:
  * the built-in library: parametric parts (boards, modules, motors, connectors, packages, …)
    built by Mechatronics Studio from a command script the first time they are used, then kept as STEP;
  * KiCad's 3D models (about 10 000 STEP files that come with a KiCad install), indexed in place.

    catalog()                      every built-in part's record
    search(q, category, limit)     ranked matches from both sources
    step_for(part_id)              the part's STEP file, built if needed
"""
from __future__ import annotations

import json
import os
import platform
import re
import shutil
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path

from . import (families_boards, families_components, families_electronics, families_hardware, families_mechanical, families_motion, families_robotics, families_sbc,
               families_transmission, packages)

LIB_VERSION = 5


def library_dir() -> Path:
    d = Path(os.path.expanduser(os.environ.get("MSTUDIO_PARTS_DIR", "~/mstudio-team/library")))
    (d / "parts").mkdir(parents=True, exist_ok=True)
    return d


@lru_cache(maxsize=1)
def _parts():
    builders = [families_boards.boards, families_boards.modules, families_sbc.sbcs, families_motion.steppers, families_motion.servos,
                families_motion.dc_motors, families_motion.fans, families_motion.bearings, families_motion.batteries,
                families_components.headers, families_components.passives, families_components.leds,
                families_components.packages, families_components.switches,
                families_hardware.springs, families_hardware.magnets,
                families_hardware.extrusion, families_hardware.misc_hardware,
                families_transmission.gears, families_transmission.pulleys_belts, families_transmission.couplings_collars,
                families_transmission.screws_rails, families_transmission.bearings_more,
                families_robotics.wheels, families_robotics.servo_hardware, families_robotics.grippers_pneumatics,
                families_robotics.actuators_motors,
                families_electronics.sensors, families_electronics.connectors, families_electronics.switches,
                families_electronics.boards_more,
                families_mechanical.gears_more, families_mechanical.bearings_extra, families_mechanical.joints,
                families_mechanical.handles_clamps, families_mechanical.locating, families_mechanical.springs_more,
                families_mechanical.seals, families_mechanical.cables, families_mechanical.stock, families_mechanical.fluid,
                families_mechanical.rigging]
    parts = {}
    for b in builders:
        for p in b():
            pid, k = p.id, 2
            while pid in parts:          # same name twice: keep both
                pid, k = f"{p.id}-{k}", k + 1
            p.id = pid
            parts[pid] = p
    # the electronic packages of the PCB panel replace the plain envelopes of the same name
    parts.update((m.id, m) for m in packages.models())
    from .pinouts import apply
    from . import indicators
    for p in parts.values():
        apply(p)
        indicators.apply(p)
    return parts


def catalog() -> list[dict]:
    return [p.record() for p in _parts().values()]


def categories() -> list[str]:
    seen = []
    for p in _parts().values():
        if p.category not in seen:
            seen.append(p.category)
    return seen + ["KiCad components"]


def part(pid: str):
    return _parts().get(pid)


# ------------------------------------------------------------------------------------- search
def _tokens(s: str) -> list[str]:
    return [t for t in re.split(r"[^a-z0-9.]+", s.lower()) if t]


def _score(rec: dict, words: list[str]) -> int:
    hay = f"{rec['name']} {rec.get('tags', '')} {rec.get('family', '')} {rec.get('category', '')}".lower()
    name = rec["name"].lower()
    s = 0
    for w in words:
        if w in name:
            s += 3 if re.search(rf"\b{re.escape(w)}", name) else 2
        elif w in hay:
            s += 1
        else:
            return 0
    return s


def search(q: str = "", category: str = "", limit: int = 200) -> list[dict]:
    words = _tokens(q)
    pool = []
    if category in ("", "All", "KiCad components") or not category:
        pass
    recs = catalog() if category != "KiCad components" else []
    if category and category not in ("All", "KiCad components"):
        recs = [r for r in recs if r["category"] == category]
    for r in recs:
        s = _score(r, words) if words else 1
        if s:
            pool.append((s, r))
    if category in ("", "All", "KiCad components"):
        for r in kicad_index():
            s = _score(r, words) if words else (1 if category == "KiCad components" else 0)
            if s:
                pool.append((s - 0.5, r))   # built-in parts first on equal match
    pool.sort(key=lambda t: (-t[0], t[1]["name"]))
    return [r for _, r in pool[:limit]]


_FILLER = {"a", "an", "and", "for", "with", "to", "of", "or", "the", "from", "module", "board", "sensor", "motor"}


def nearest(q: str, category: str = "", limit: int = 25) -> tuple[list[dict], list[str]]:
    """(parts, words left out): `search`, and when no part has every word, the parts that have the most of them.
    General words ("sensor", "module") alone are no match."""
    found = search(q, category, limit)
    words = _tokens(q)
    if found or len(words) < 2:
        return found, []
    best: dict[str, tuple] = {}
    top = 0
    pool = [r for r in catalog() if category in ("", "All", r["category"])]
    for rec in pool:
        hit = [w for w in words if _score(rec, [w])]
        real = [w for w in hit if w not in _FILLER and len(w) > 1]
        if real and len(real) >= top:
            top = max(top, len(real))
            best[rec["id"]] = (len(real), sum(_score(rec, [w]) for w in hit), hit, rec)
    rows = sorted((v for v in best.values() if v[0] == top), key=lambda v: (-v[1], v[3]["name"]))[:limit]
    kept = {w for row in rows for w in row[2]}
    return [row[3] for row in rows], [w for w in words if w not in kept] if rows else []


# ------------------------------------------------------------------------------------- building
def mstudio_cli() -> str | None:
    cands = [os.environ.get("MSTUDIO_CLI")]
    here = Path(__file__).resolve()
    for up in list(here.parents)[:6]:                     # Mechatronics Studio: <install>/mechatronics/app/workbench/parts
        for n in ("mstudio-cli-full.exe", "mstudio-cli.exe", "mstudio-cli"):
            cands.append(str(up / n))
    cands += [shutil.which("mstudio-cli"), shutil.which("mstudio")]
    if platform.system() == "Windows":
        for base in (os.environ.get("ProgramFiles", r"C:\Program Files"), os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs")):
            cands.append(os.path.join(base, "Mechatronics Studio", "mstudio-cli.exe"))
            cands.append(os.path.join(base, "MechatronicsStudio", "mstudio-cli.exe"))
    return next((c for c in cands if c and Path(c).is_file()), None)


def bundled_dir() -> Path | None:
    """The STEP tree the installer ships (<install>/mechatronics/library)."""
    d = Path(__file__).resolve().parents[3] / "library"
    return d if (d / "index.json").is_file() else None


@lru_cache(maxsize=1)
def _bundled_index() -> dict:
    d = bundled_dir()
    try:
        return json.loads((d / "index.json").read_text()) if d else {}
    except (OSError, ValueError):
        return {}


def bundled_step(pid: str) -> Path | None:
    rel, d = _bundled_index().get(pid), bundled_dir()
    f = d / rel if rel and d else None
    return f if f and f.is_file() else None


def _unknown(pid: str) -> dict:
    out = {"ok": False, "error": f"no part '{pid}': search the library first"}
    near = {r["id"]: r["name"] for r in nearest(pid, limit=8)[0]}
    return {**out, "did_you_mean": near} if near else out


def pinout(pid: str) -> dict:
    """A part's named connections (see pinouts.py)."""
    p = part(pid)
    if not p:
        return _unknown(pid)
    if not p.pinout:
        return {"ok": True, "name": p.name, "pins": [], "note": "this part has no electrical connections in the library"}
    return {"ok": True, "name": p.name, "source": p.pin_source, "pins": p.pinout, "table": p.pinout_text()}


def step_for(pid: str, rebuild: bool = False) -> dict:
    """The part's STEP file: KiCad parts as they are, built-in parts built once and kept."""
    if pid.startswith("kicad:"):
        rec = next((r for r in kicad_index() if r["id"] == pid), None)
        if not rec:
            return {"ok": False, "error": f"no KiCad model {pid}"}
        return {"ok": True, "path": rec["path"], "record": rec}
    p = part(pid)
    if not p:
        return _unknown(pid)
    bundled = bundled_step(pid)
    if bundled and not rebuild:
        return {"ok": True, "path": str(bundled), "record": p.record(), "cached": True}
    out = library_dir() / "parts" / f"{pid}.step"
    meta = library_dir() / "parts" / f"{pid}.json"
    if out.exists() and not rebuild and meta.exists() and json.loads(meta.read_text()).get("v") == LIB_VERSION:
        return {"ok": True, "path": str(out), "record": p.record(), "cached": True}
    cli = mstudio_cli()
    if not cli:
        return {"ok": False, "error": "mstudio-cli was not found, so the part cannot be built"}
    with tempfile.TemporaryDirectory() as td:
        script = Path(td) / "part.json"
        script.write_text(json.dumps(p.script()))
        tmp_out = Path(td) / "part.step"
        kw = {"creationflags": 0x08000000} if os.name == "nt" else {}
        r = subprocess.run([cli, "run", str(script), "--out", str(tmp_out), "--quiet"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=180, **kw)
        if r.returncode != 0 or not tmp_out.exists():
            return {"ok": False, "error": (r.stderr or r.stdout)[-800:]}
        shutil.move(str(tmp_out), out)
    meta.write_text(json.dumps({"v": LIB_VERSION, **p.record()}))
    return {"ok": True, "path": str(out), "record": p.record(), "cached": False}


# ------------------------------------------------------------------------------------- KiCad models
def kicad_dirs() -> list[Path]:
    env = [os.environ.get(k) for k in ("KICAD9_3DMODEL_DIR", "KICAD8_3DMODEL_DIR", "KICAD7_3DMODEL_DIR", "KICAD_3DMODEL_DIR")]
    c = [Path(e) for e in env if e]
    if platform.system() == "Windows":
        for base in (os.environ.get("ProgramFiles", r"C:\Program Files"), os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs")):
            for v in ("9.0", "8.0", "7.0"):
                c.append(Path(base) / "KiCad" / v / "share" / "kicad" / "3dmodels")
    elif platform.system() == "Darwin":
        c.append(Path("/Applications/KiCad/KiCad.app/Contents/SharedSupport/3dmodels"))
    else:
        c += [Path("/usr/share/kicad/3dmodels"), Path("/usr/local/share/kicad/3dmodels")]
    c.append(library_dir() / "kicad-3dmodels")                     # a copy the user put here
    return [d for d in c if d.is_dir()]


_KICAD = {"stamp": None, "items": []}


def kicad_index(refresh: bool = False) -> list[dict]:
    dirs = kicad_dirs()
    stamp = tuple(str(d) for d in dirs)
    cache = library_dir() / "kicad_index.json"
    if not refresh and _KICAD["stamp"] == stamp:
        return _KICAD["items"]
    if not refresh and cache.exists():
        data = json.loads(cache.read_text())
        if tuple(data.get("dirs", [])) == stamp:
            _KICAD.update(stamp=stamp, items=data["items"])
            return _KICAD["items"]
    items = []
    for d in dirs:
        for f in d.rglob("*.step"):
            lib = f.parent.name.replace(".3dshapes", "")
            nice = f.stem.replace("_", " ")
            items.append({"id": f"kicad:{lib}/{f.stem}", "name": nice, "category": "KiCad components", "family": lib,
                          "desc": f"KiCad 3D model from {lib}.", "source": "KiCad library (CC-BY-SA 4.0 with design exception)",
                          "mount": "", "tags": lib.replace("_", " ").lower(), "size": "", "path": str(f)})
    _KICAD.update(stamp=stamp, items=items)
    cache.write_text(json.dumps({"dirs": list(stamp), "items": items}))
    return items
