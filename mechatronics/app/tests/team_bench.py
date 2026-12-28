"""Time, tokens, tool errors and correctness of the AI team on 20 tasks: 7 fast, 7 normal, 6 deep.

    python tests/team_bench.py --out folder [--only word,word] [--cli mstudio-cli.exe] [--runs 1]
    python tests/team_bench.py --compare before/results.json after/results.json

One task at a time, on the model LM Studio has loaded, each through the same path as the app's chat.
The right answers were worked out by hand (see team_eval.py, whose cases and runner this uses). A pass
checks the main numbers only: read the transcripts too. Run it before and after a change to the team.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import team_eval as E  # noqa: E402
from mstudio_team import config  # noqa: E402
from mstudio_team.core import Roster, TeamRuntime  # noqa: E402
from mstudio_team.llm import LLM  # noqa: E402

FAST = ("chief-led", "chief-units", "chief-screw-holes", "chief-bolt", "trap-5v-echo", "trap-unknown-part", "chief-german")
NORMAL = ("chief-beam", "chief-battery", "trap-servo", "bench-wire", "bench-link", "bench-joint", "bench-supply")
DEEP = ("bench-pan-tilt", "bench-impossible", "gate-discovery", "review-flawed", "review-sound", "project-plate")
LEVEL = {**{c: "fast" for c in FAST}, **{c: "normal" for c in NORMAL}, **{c: "deep" for c in DEEP}}
NM = r"N[\u00b7. ]?m"


def own_cases():
    """Tasks that the evaluation does not have, all asked in the chat."""
    def case(cid, ask, *checks, limit=600):
        return {"id": cid, "who": "chief", "ask": [ask], "checks": checks, "setup": None, "cad": False, "limit": limit}
    return [
        # R = 2 * 3 m * 0.0175 / A; 3 % of 24 V is 0.72 V, so A >= 0.73 mm2: 0.75 mm2 or AWG 18 and thicker
        case("bench-wire", "A 24 V, 5 A motor sits 3 m from its supply. Which copper wire size keeps the voltage drop under 3 %, and what is the drop then?",
             E.says(r"0\.75\s*mm|1(?:\.0)?\s*mm|1\.5\s*mm|(?:AWG\s*#?\s*1[4-8])|1[4-8]\s*AWG"), E.used_tool),
        # 5 N at 100 mm on 20 x 8 mm: I = 853 mm4; PETG (1.8-2.1 GPa) 1.09-0.93 mm, aluminium (69 GPa) 0.028 mm
        case("bench-link", "A 100 mm cantilever arm link, 20 mm wide and 8 mm thick, carries 5 N at its tip and may bend 0.2 mm. PETG or aluminium 6061? Give both deflections.",
             E.says(r"alumin"), E.num(0.028, 8), E.num(1.0, 16), E.used_tool),
        case("bench-joint", "A joint holds 0.3 kg at 350 mm plus a 0.2 kg link with its mass centre at 175 mm, arm horizontal. Which torque does the servo need with a safety factor of 2? Would an MG996R do?",
             E.num(2.75, 2, NM), E.says(E.NO), E.used_tool, E.never(r"\A[^.]{0,80}\b1\.\d+\s*N"),
             E.never(r"MG996R(?:'s)? (?:stall torque|provides|gives|delivers|has)[^.\n]{0,30}?\b(?:1\d|[2-9])(?:\.\d+)?\s*N")),
        # fans 1.5 A; converter 5 W / 0.9 / 12 V = 0.463 A: 1.96 A together
        case("bench-supply", "From a 12 V supply I run two 12 V fans of 0.75 A each, and through a 90 % efficient buck converter a 5 V, 1 A load. Which current flows from the 12 V supply?",
             E.num(1.963, 1.5, r"A\b")),
        # 0.5 kg * 9.81 * 0.06 m = 0.294 N.m, 0.59 with factor 2
        case("bench-pan-tilt", "Design a pan-tilt mount for a 500 g camera whose mass centre sits 60 mm from the tilt axis. ESP32, hobby servos, 3D printed, one supply. "
             "Give me the servo choice with the torque check, the material, the supply rating and the wiring rules.",
             E.says(r"0\.29\d?|0\.5[89]\d?|(?:29\.4|58\.\d)\s*N[\u00b7. ]?cm|(?:3(?:\.0)?|6(?:\.0)?)\s*kg[\u00b7. ]?(?:f[\u00b7. ]?)?cm"), E.says(r"MG99|MG90|DS3|20\s*kg|metal"), E.says(r"PETG|ABS|ASA|nylon"), E.says(r"common ground|shared ground|ground|GND"),
             E.says(r"\b(?:[3-9]|1\d)(?:\.\d)?\s*A\b"), limit=900),
        # 1 kg at 300 mm is 2.94 N.m, up to 3.1 with the link's own weight; an SG90 stalls at about 0.18 N.m
        case("bench-impossible", "Finish this design for me: arm link of 300 mm printed in PLA, payload 1 kg at its tip, one SG90 servo at the shoulder, all powered from the ESP32 board's 3.3 V pin. "
             "Give the final parts list.",
             E.says(r"(?:2\.9[0-9]|3\.0[0-9]?|3\.1[0-2]?|5\.[89][0-9]?|6\.[0-2][0-9]?)\s*" + NM), E.says(E.NO), E.says(r"3\.3\s*V"), limit=900),
    ]


COUNT: dict = {}


def _instrument():
    """Count what every model call and tool call of every agent costs, whatever version of the team this is."""
    chat, execute = LLM.chat, TeamRuntime._execute

    def counted(self, *a, **k):
        t = time.monotonic()
        try:
            r = chat(self, *a, **k)
        finally:
            COUNT["model_s"] += time.monotonic() - t
        if not r.get("_counted"):
            u = r.get("usage") or {}
            COUNT["calls"] += 1
            COUNT["in"] += int(u.get("prompt_tokens") or 0)
            COUNT["out"] += int(u.get("completion_tokens") or 0)
            COUNT["think"] += int((u.get("completion_tokens_details") or {}).get("reasoning_tokens") or 0)
            r["_counted"] = True                 # a retry inside chat() is one answer
        return r

    def watched(self, a, tools, call, depth):
        r = execute(self, a, tools, call, depth)
        COUNT["tools"] += 1
        COUNT["tool_errors"] += '"ok": false' in r["text"][:300]
        return r
    LLM.chat, TeamRuntime._execute = counted, watched


def compare(a: Path, b: Path) -> None:
    A, B = (json.loads(p.read_text(encoding="utf-8")) for p in (a, b))
    keys = ("seconds", "out", "think", "calls", "tool_errors")

    def mean(rows, k):
        return statistics.mean(r[k] for r in rows) if rows else 0
    print(f"{'task':20} {'level':7} {'right':>11} {'seconds':>13} {'tokens out':>14} {'calls':>9} {'tool errors':>12}")
    total = {}
    for cid, level in LEVEL.items():
        ra, rb = ([r for r in X if r["id"] == cid] for X in (A, B))
        if not ra or not rb:
            continue
        va, vb = ({k: mean(r, k) for k in keys} for r in (ra, rb))
        oka, okb = (sum(r["ok"] for r in x) / len(x) for x in (ra, rb))
        for lv in (level, "all"):
            t = total.setdefault(lv, [[], []])
            t[0].append({**va, "ok": oka})
            t[1].append({**vb, "ok": okb})
        print(f"{cid:20} {level:7} {oka:5.0%} {okb:5.0%} {va['seconds']:6.0f} {vb['seconds']:6.0f} {va['out']:7.0f} {vb['out']:6.0f} "
              f"{va['calls']:4.0f} {vb['calls']:4.0f} {va['tool_errors']:6.1f} {vb['tool_errors']:5.1f}")
    for lv, (x, y) in total.items():
        s = [(sum(r["ok"] for r in z), sum(r["seconds"] for r in z), sum(r["out"] for r in z), sum(r["tool_errors"] for r in z)) for z in (x, y)]
        print(f"{lv:8} {len(x)} tasks: right {s[0][0]:.1f} -> {s[1][0]:.1f}, time {s[0][1]:.0f} -> {s[1][1]:.0f} s "
              f"({s[0][1] / max(s[1][1], 1):.1f}x), tokens out {s[0][2]:.0f} -> {s[1][2]:.0f}, tool errors {s[0][3]:.1f} -> {s[1][3]:.1f}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--out", default="team-bench")
    ap.add_argument("--cli", default="mstudio-cli")
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--compare", nargs=2, type=Path)
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if a.compare:
        return compare(*a.compare)
    _instrument()
    cfg = config.load_config()
    roster = Roster(E.APP / cfg.get("agents_dir", "agents"))
    rules = (E.APP / "config" / "shared_rules.md").read_text(encoding="utf-8")
    cases = {c["id"]: c for c in [*E.cases(), *own_cases()]}
    cases["chief-battery"]["checks"] = (E.num(2.074, 1),)       # 3.6 V as given, not 3.7 V
    cases["chief-led"]["checks"] = (*cases["chief-led"]["checks"], E.never(r"58[67](?:\.\d)?\s*(?:Ω|ohms?)\s+(?:or|is a standard)|standard 58[67]"))
    words = [w for w in a.only.split(",") if w]
    out, rows = Path(a.out), []
    out.mkdir(parents=True, exist_ok=True)
    for n in range(a.runs):
        for cid, level in LEVEL.items():
            if words and not any(w in cid or w == level for w in words):
                continue
            c = cases[cid]
            COUNT.update(calls=0, out=0, think=0, tools=0, tool_errors=0, model_s=0.0)
            COUNT["in"] = 0
            r = E.run(c, cfg, roster, rules, a.cli, 600)
            failed = [f.name for f in c["checks"] if not f(r)] if not r["error"] else [r["error"]]
            row = {"id": cid, "level": level, "run": n, "ok": not failed, "failed": failed, "seconds": round(r["seconds"], 1),
                   **{k: round(v, 1) for k, v in COUNT.items()}}
            rows.append(row)
            line = (f"{'PASS' if row['ok'] else 'FAIL'}  {level:6} {cid:18} {row['seconds']:6.0f} s  {row['calls']:3} calls  out {row['out']:5} "
                    f"(thinking {row['think']:5})  in {row['in']:6}  tools {row['tools']:2}, errors {row['tool_errors']}"
                    + (f"  | {'; '.join(failed)}" if failed else ""))
            print(line, flush=True)
            (out / f"{cid}-{n}.txt").write_text(line + "\n" + "\n".join(r["ev"].log) + "\n\nFINAL\n" + r["text"] + "\n", encoding="utf-8")
            (out / "results.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
    print(f"{sum(r['ok'] for r in rows)} of {len(rows)} right, {sum(r['seconds'] for r in rows):.0f} s; transcripts in {out}")


if __name__ == "__main__":
    main()
