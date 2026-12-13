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


def build_one(cli: str, p, out: Path) -> str | None:
    if out.exists() and out.stat().st_size > 0:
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
        jobs.append((p, dest / rel))
    failed = []
    with ThreadPoolExecutor(a.jobs) as pool:
        for i, err in enumerate(pool.map(lambda j: build_one(cli, *j), jobs), 1):
            if err:
                failed.append(err)
            if i % 100 == 0 or i == len(jobs):
                print(f"  parts: {i}/{len(jobs)}", flush=True)
    for f in failed:
        print("  failed:", f, file=sys.stderr)
    for pid in [pid for pid, rel in index.items() if not (dest / rel).exists()]:
        index.pop(pid)
    (dest / "index.json").write_text(json.dumps(index, indent=0))
    print(f"  {len(index)} parts in {dest} ({len(failed)} failed)")
    return 0 if len(failed) <= len(jobs) // 50 else 1


if __name__ == "__main__":
    sys.exit(main())
