"""Build the Fasteners catalogue's own parts as STEP and write its catalogue file.

    python -m workbench.fasteners.export <dest> [--cli PATH] [--jobs N]

Writes <dest>/<Category>/<Family>/<Part>.step for every built family's size and length, and
<dest>/catalog.json: every family (kernel ones too) with its sizes, dimensions, recommended holes
and, for built families, the STEP file of each size and length. Parts already built are kept
unless their model changed (hashes.json).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ..parts import solidcraft_cli
from ..parts.export_tree import build_one, clean, prune, script_hash
from . import catalog, families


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
    dest.mkdir(parents=True, exist_ok=True)
    try:
        old = json.loads((dest / "hashes.json").read_text())
    except (OSError, ValueError):
        old = {}
    cat = catalog()
    jobs, files = [], {}
    for f in families():
        if f.kernel:
            continue
        for s, dims, L in f.items():
            p = f.make(s, L)
            rel = Path(clean(f.category)) / clean(f.name) / f"{clean(p.name)}.step"
            out = dest / rel
            jobs.append((p, out, old.get(p.id, "unknown") if out.exists() else None))
            files[(f.key, s, L)] = rel.as_posix()
    failed = []
    with ThreadPoolExecutor(a.jobs) as pool:
        for i, err in enumerate(pool.map(lambda j: build_one(cli, *j), jobs), 1):
            if err:
                failed.append(err)
            if i % 100 == 0 or i == len(jobs):
                print(f"  fasteners: {i}/{len(jobs)}", flush=True)
    for e in failed:
        print("  failed:", e, file=sys.stderr)
    prune(dest, {(dest / rel).resolve() for rel in files.values()}, (".step",))
    for fam in cat["families"]:
        for size in fam["sizes"]:
            steps = {}
            for L in size["lengths"] or [None]:
                rel = files.get((fam["key"], size["size"], L))
                if rel and (dest / rel).exists():
                    steps["" if L is None else f"{L:g}"] = rel
            if steps:
                size["steps"] = steps
    (dest / "catalog.json").write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
    (dest / "hashes.json").write_text(json.dumps({p.id: script_hash(p) for p, out, _ in jobs if out.exists()}))
    print(f"  {len(jobs) - len(failed)} fastener parts in {dest} ({len(failed)} failed), {len(cat['families'])} families")
    return 0 if len(failed) <= len(jobs) // 50 else 1


if __name__ == "__main__":
    sys.exit(main())
