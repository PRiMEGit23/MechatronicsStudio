"""Build every built-in part as STEP into a folder tree for the app's Parts Library.

    python -m workbench.parts.export_tree <dest> [--cli PATH] [--jobs N]

Writes <dest>/<Category>/<Family>/<Part name>.step and <dest>/index.json (part id -> file), so the
engine can reuse the bundled files instead of building a part again. Parts already present are kept.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import _parts, solidcraft_cli

BAD = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def clean(s: str) -> str:
    s = BAD.sub("-", s).strip(" .")
    return s[:80] or "part"


def script_hash(p) -> str:
    import hashlib
    return hashlib.sha1(json.dumps(p.script(), sort_keys=True).encode()).hexdigest()[:16]


def build_one(cli: str, p, out: Path, old_hash: str | None = None) -> str | None:
    # a part already built is kept unless its model changed since (a new pinout, a corrected size)
    if out.exists() and out.stat().st_size > 0 and (old_hash is None or old_hash == script_hash(p)):
        return None
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        script = Path(td) / "part.json"
        script.write_text(json.dumps(p.script()))
        tmp = Path(td) / "part.step"
        kw = {"creationflags": 0x08000000} if os.name == "nt" else {}
        r = subprocess.run([cli, "run", str(script), "--out", str(tmp), "--quiet"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=300, **kw)
        if r.returncode != 0 or not tmp.exists():
            return f"{p.id}: {(r.stderr or r.stdout).strip()[-300:]}"
        out.write_bytes(tmp.read_bytes())
    return None


def write_pinouts(dest: Path, index: dict, jobs) -> int:
    """Each part with named connections gets "<part>.pinout.txt" beside its STEP (the Parts panel shows
    it), and pinouts.json at the top holds them all for the AI team and the editors."""
    table = {}
    for p, out, _ in jobs:
        if p.id not in index or not p.pinout:
            continue
        out.with_suffix(".pinout.txt").write_text(p.pinout_text() + "\n", encoding="utf-8")
        table[p.id] = {"name": p.name, "source": p.pin_source, "pins": p.pinout}
    (dest / "pinouts.json").write_text(json.dumps(table), encoding="utf-8")
    write_indicators(dest, index, jobs)
    return len(table)


def write_indicators(dest: Path, index: dict, jobs) -> int:
    """indicators.json: for every board, its LEDs and what drives them, its pin keys and built-in
    LED, keyed by the names a placed board's component can have (the part's name and its file's
    name), for the Live simulation."""
    from .indicators import runtime_info
    table = {}
    for p, out, _ in jobs:
        if p.id not in index or p.family != "boards":
            continue
        info = runtime_info(p)
        table[p.name] = info
        table.setdefault(out.stem, info)
    (dest / "indicators.json").write_text(json.dumps(table), encoding="utf-8")
    return len(table)


def prune(dest: Path, keep: set, suffixes: tuple) -> int:
    """Delete files a previous build left that the library no longer has (a part moved to the
    Fasteners section, renamed or dropped), and the folders that leaves empty."""
    gone = 0
    for f in dest.rglob("*"):
        if f.is_file() and f.name.endswith(suffixes):
            stem = f.with_name(f.name[: -len(".pinout.txt")] + ".step") if f.name.endswith(".pinout.txt") else f
            if stem.resolve() not in keep:
                f.unlink()
                gone += 1
    for d in sorted((d for d in dest.rglob("*") if d.is_dir()), key=lambda d: len(d.parts), reverse=True):
        if not any(d.iterdir()):
            d.rmdir()
    if gone:
        print(f"  removed {gone} files of parts no longer in the library")
    return gone


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("dest")
    ap.add_argument("--cli")
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    a = ap.parse_args()
    cli = a.cli or solidcraft_cli()
    if not cli:
        print("solidcraft-cli not found", file=sys.stderr)
        return 2
    dest = Path(a.dest)
    try:
        old_hashes = json.loads((dest / "hashes.json").read_text())
    except (OSError, ValueError):
        old_hashes = {}
    index, jobs, used = {}, [], set()
    for pid, p in _parts().items():
        name = clean(p.name)
        fam = clean(p.family or "General")
        rel = Path(clean(p.category)) / (fam[:1].upper() + fam[1:]) / f"{name}.step"
        k = 2
        while str(rel).lower() in used:
            rel = rel.with_name(f"{name} ({k}).step")
            k += 1
        used.add(str(rel).lower())
        index[pid] = rel.as_posix()
        jobs.append((p, dest / rel, old_hashes.get(pid, "") if (dest / rel).exists() else None))
    failed = []
    with ThreadPoolExecutor(a.jobs) as pool:
        for i, err in enumerate(pool.map(lambda j: build_one(cli, j[0], j[1], j[2] if j[2] != "" else "unknown"), jobs), 1):
            if err:
                failed.append(err)
            if i % 100 == 0 or i == len(jobs):
                print(f"  parts: {i}/{len(jobs)}", flush=True)
    for f in failed:
        print("  failed:", f, file=sys.stderr)
    for pid in [pid for pid, rel in index.items() if not (dest / rel).exists()]:
        index.pop(pid)
    (dest / "index.json").write_text(json.dumps(index, indent=0))
    prune(dest, {(dest / rel).resolve() for rel in index.values()}, (".step", ".pinout.txt"))
    write_pinouts(dest, index, jobs)
    (dest / "hashes.json").write_text(json.dumps({p.id: script_hash(p) for p, _, _ in jobs if p.id in index}, indent=0))
    print(f"  {len(index)} parts in {dest} ({len(failed)} failed)")
    return 0 if len(failed) <= len(jobs) // 50 else 1


if __name__ == "__main__":
    sys.exit(main())
