"""Checks of an agent's work in code, not by asking a model: what the tools returned against what the answer says,
and whether each CAD step did what it was for. Each check gives one plain sentence about what is wrong, or nothing."""
from __future__ import annotations

import json
import math
import re
from typing import Any

from .estimate import has_numbers

SAFETY_FACTOR = 2.0
_WEAK = re.compile(r"^\W*no\b|\b(?:(?:not|isn'?t|won'?t|doesn'?t|never|cannot|can't) (?:be |the )?(?:enough|sufficient|suitable|strong|safe|work|hold|meet|"
                   r"adequate|acceptable|reach|recommended|ok)|fails?|insufficient|inadequate|too (?:weak|small|thin|low|hot|high|soft|flexible|long)|"
                   r"below|exceed\w*|overload\w*|overheat\w*|unsafe|undersized|marginal|instead|thicker|stronger|larger|bigger|increase|upgrade)\b", re.I)
_BACKED = re.compile(r"\bestimate|from memory|https?://", re.I)
_ASKED_SF = re.compile(r"safety factor[^.\d\n]{0,25}(\d+(?:\.\d+)?)|factor of safety[^.\d\n]{0,25}(\d+(?:\.\d+)?)", re.I)
_SAID_SF = re.compile(r"(?:safety factor|factor of safety|\bSF\b|\bFoS\b)[^.\d\n]{0,25}?(\d+(?:\.\d+)?)", re.I)

# Units as they end a result's name ("max_stress_MPa") and as people write them, with the size in the first one of a kind.
_UNITS = {"mm": ("length", 1e-3), "cm": ("length", 1e-2), "um": ("length", 1e-6), "µm": ("length", 1e-6), "m": ("length", 1.0),
          "N": ("force", 1.0), "kN": ("force", 1e3), "MPa": ("pressure", 1e6), "GPa": ("pressure", 1e9), "kPa": ("pressure", 1e3), "Pa": ("pressure", 1.0),
          "Nm": ("torque", 1.0), "Nmm": ("torque", 1e-3), "Ncm": ("torque", 1e-2), "kgcm": ("torque", 0.0980665), "mNm": ("torque", 1e-3),
          "A": ("current", 1.0), "mA": ("current", 1e-3), "V": ("voltage", 1.0), "mV": ("voltage", 1e-3), "W": ("power", 1.0), "mW": ("power", 1e-3),
          "kg": ("mass", 1.0), "g": ("mass", 1e-3), "Hz": ("frequency", 1.0), "kHz": ("frequency", 1e3),
          "h": ("time", 3600.0), "hour": ("time", 3600.0), "hours": ("time", 3600.0)}
_WRITTEN = re.compile(r"(?<![\w.,])(\d+(?:\.\d+)?)\s*(N[·.\s*]?mm|N[·.\s*]?cm|mN[·.\s*]?m|N[·.\s*]?m|kg[·.\s*]?cm|MPa|GPa|kPa|Pa|kN|N|mm|cm|µm|um|"
                      r"mA|A|mV|V|mW|W|kg|g|kHz|Hz|hours?|h|m)(?![\w²³^/·*])")


def _key(unit: str) -> str:
    return re.sub(r"[·.\s*_]", "", unit)


def _results(value: Any, name: str = "") -> list[tuple[str, float]]:
    """Every number in a tool's result with the name it stands under."""
    if isinstance(value, dict):
        return [x for k, v in value.items() for x in _results(v, str(k))]
    if isinstance(value, list):
        return [x for v in value for x in _results(v, name)]
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return [(name, float(value))]
    return []


def _unit_of(name: str) -> tuple[str, float] | None:
    m = re.search(r"_(N_mm|N_cm|N_m|kg_cm|[A-Za-zµ]+)$", name)
    return _UNITS.get(_key(m.group(1))) if m else None


def _parsed(text: str) -> Any:
    try:
        return json.loads(text)
    except (TypeError, ValueError):
        return None


_NUM = r"\d+(?:\.\d+)?"
_UNIT = r"(?:\s?(?:[A-Za-zµΩ°%]+(?:[·][A-Za-z]+)*[²³]?(?:/[A-Za-z]+[²³]?)?))?"
_ATOM = rf"\(*\s*{_NUM}[²³]?{_UNIT}\s*\)*[²³]?"
_SUM = rf"{_ATOM}(?:\s*(?:[*×÷/+]|\s[-−·]\s)\s*{_ATOM})+"
_EQUALS = re.compile(rf"(?<![\w.)*×÷/+^·√])(?P<sum>{_SUM})\s*[=≈]\s*(?:~\s?)?(?P<n>{_NUM})(?![\d.]*\s?[A-Za-z·²³/]*\s*[*×÷/+^(])")
_BEHIND = re.compile(rf"(?<![\w.])(?P<n>{_NUM}){_UNIT}\s*\((?P<sum>{_SUM})\)")


def wrong_sum(answer: str) -> str:
    """A calculation written in the answer whose result is not what it says ("5 / (12 × 0.9) = 0.74"). Units are
    left out, so a result that is off by a power of ten only (mm for m) passes."""
    from workbench.calcs import evaluate
    plain = re.sub(r"(?<=\d),(?=\d{3}\b)", "", answer.replace("**", "").replace("`", ""))
    for m in [*_EQUALS.finditer(plain), *_BEHIND.finditer(plain)]:
        if plain[:m.start()].rstrip()[-1:] in tuple("*×÷/+·^-−√"):
            continue                             # the end of a longer sum
        said = float(m.group("n"))
        text = re.sub(r"(?<=[\d)])\s*([²³])", lambda x: "^2" if x[1] == "²" else "^3", m.group("sum"))
        text = re.sub(r"(?<=\d)\s?[A-Za-zµΩ°%]+(?:·[A-Za-z]+)*[²³]?(?:/[A-Za-z]+[²³]?)?", "", text).replace("·", "*")
        try:
            real = evaluate(text)
        except (ValueError, ZeroDivisionError):
            continue
        if real <= 0 or said <= 0:
            continue
        scale = 10.0 ** round(math.log10(said / real))
        half = 0.5 * 10 ** -len(m.group("n").partition(".")[2]) / said
        if abs(said / scale / real - 1) > max(0.03, 1.2 * half):
            return f"{m.group('sum').strip()} is {real:.4g}, not {m.group('n')}."
    return ""


def first_number(answer: str, facts: list[dict], asked: str) -> str:
    """The number an answer opens with, when the tools ran but none returned it: a value from memory put above
    the tool's. Rough, so it is worth one question and no more."""
    start = _WRITTEN.search(answer[:250].replace("**", ""))
    good = [f for f in facts if f["ok"]]
    if not good or not start or start.group(1) in asked:
        return ""
    value, unit = float(start.group(1)), _UNITS.get(_key(start.group(2)))
    raw = [float(x) for f in good for x in re.findall(_NUM, json.dumps([f["out"], f["args"]], default=str))]
    raw += [v * u[1] / unit[1] for f in good for n, v in _results(f["out"]) if (u := _unit_of(n)) and unit and u[0] == unit[0]]
    if any(x and abs(x - value) <= 0.06 * value or x and abs(x * 1000 - value) <= 0.06 * value or x and abs(x / 1000 - value) <= 0.06 * value for x in raw):
        return ""
    return (f"your answer starts with {start.group(0)}, but no tool returned that. A tool's value comes before your memory: use it, "
            "or calculate yours with eng_calc (arithmetic).")


_STALL = re.compile(rf"stall(?:ing)? torque[^.\d\n]{{0,40}}({_NUM})\s*(N[·.\s*]?mm|N[·.\s*]?cm|mN[·.\s*]?m|N[·.\s*]?m|kg[·.\s*]?cm)(?![A-Za-z])", re.I)


def unknown_rating(answer: str, facts: list[dict], asked: str) -> str:
    """A motor's stall torque that no tool result and not the question gives: models recall it wrong by ten times."""
    said = _STALL.search(answer.replace("**", ""))
    unit = _UNITS.get(_key(said.group(2))) if said else None
    if not unit:
        return ""
    value = float(said.group(1)) * unit[1]
    text = asked + " " + " ".join(json.dumps(f["out"], default=str, ensure_ascii=False) if not isinstance(f["out"], str) else f["out"] for f in facts)
    known = [float(m.group(1)) * u[1] for m in _WRITTEN.finditer(text) if (u := _UNITS.get(_key(m.group(2)))) and u[0] == "torque"]
    if any(abs(k - value) <= 0.12 * value for k in known):
        return ""
    return (f"no tool returned the stall torque {said.group(1)} {said.group(2)}: call parts_search with the exact part number and use the torque "
            "under ratings. If it gives none, mark the value as an estimate, and check that the conclusion still holds.")


def wrong_factor(answer: str, facts: list[dict], asked: str) -> str:
    """A safety factor stated beside stresses that give another one ("1.7" for 276 MPa against 14.4 MPa)."""
    plain = answer.replace("**", "")
    stresses = [float(m.group(1)) for m in _WRITTEN.finditer(plain) if _key(m.group(2)) == "MPa" and float(m.group(1))]
    known = [v for f in facts for n, v in _results(f["out"]) if "factor" in n] + [wanted_factor(asked)]
    known += [a / b for a in stresses for b in stresses if a > b]
    for m in _SAID_SF.finditer(plain):
        said = float(m.group(1))
        line = plain[plain.rfind("\n", 0, m.start()) + 1:(plain.find("\n", m.end()) + 1 or len(plain))]
        if re.search(r">|≥|\b(?:over|above|least|more than)\b", m.group(0), re.I) and max(known) >= said:
            continue
        if said and "MPa" in line and len(set(stresses)) > 1 and not any(abs(k / said - 1) <= 0.1 for k in known):
            return (f"the safety factor {m.group(1)} does not follow from the stresses you give ({max(stresses):g} / {min(stresses):g} = "
                    f"{max(stresses) / min(stresses):.3g}): divide the strength by the stress.")
    return ""


def wrong_unit(answer: str, facts: list[dict], asked: str) -> str:
    """A tool's number copied with another unit ("2.747 N·cm" for 2.747 N·m). Looks only at numbers of three
    digits or more that a tool returned, and that the question does not give."""
    known = [(n, v, _unit_of(n)) for f in facts for n, v in _results(f["out"]) if _unit_of(n)]
    for m in _WRITTEN.finditer(answer):
        digits = m.group(1)
        unit = _UNITS.get(_key(m.group(2)))
        if len(digits.replace(".", "").strip("0")) < 3 or unit is None or digits in asked:
            continue
        value, places = float(digits), len(digits.partition(".")[2])
        same = [k for k in known if round(k[1], places) == value]
        if not same:
            continue
        right = any(u[0] == unit[0] and abs(v * u[1] - value * unit[1]) <= 0.01 * abs(value * unit[1])
                    for _, v, u in known)
        if not right:
            return f"you write {m.group(0)}, but the tool returned {same[0][1]:g} as {same[0][0]}: the unit is wrong."
    return ""


def changed_value(facts: list[dict], asked: str) -> str:
    """A value of the question that a calculation replaced by a slightly different one (3.7 V for a given 3.6 V)."""
    given = {}
    for m in _WRITTEN.finditer(asked):
        u = _UNITS.get(_key(m.group(2)))
        if u:
            given.setdefault(u[0], {})[float(m.group(1)) * u[1]] = m.group(0)
    for f in facts:
        for name, v in _results((f["args"] or {}).get("inputs")):
            u = _unit_of(name)
            if not u or u[0] not in given or not v:
                continue
            x = v * u[1]
            near = [t for g, t in given[u[0]].items() if 1e-6 < abs(g - x) / abs(x) < 0.05]
            if near and not any(abs(g - x) <= 1e-6 * abs(x) for g in given[u[0]]):
                return f"the request gives {near[0]}, but you calculated with {name} = {v:g}: use the given value."
    return ""


def wanted_factor(asked: str) -> float:
    m = _ASKED_SF.search(asked or "")
    return float(m.group(1) or m.group(2)) if m else SAFETY_FACTOR


def check_answer(answer: str, facts: list[dict], asked: str, level: str) -> str:
    """The first thing in `answer` that the tools' results do not bear out, or "".
    `facts`: this turn's tool calls, {tool, args, ok, out}."""
    good = [f for f in facts if f["ok"]]
    if (level != "fast" or facts) and not good and has_numbers(answer) and not _BACKED.search(answer):
        failed = next((f for f in reversed(facts) if not f["ok"]), None)
        return ("your answer has numbers, but no tool call gave any" + (f" ({failed['tool']} failed)" if failed else "")
                + ": call the tool that covers them now (eng_calc, systems_calc, material_get, parts_search), or mark them as an estimate.")
    sums = [f for f in facts if f["tool"] in ("eng_calc", "systems_calc")]
    if sums and not any(f["ok"] for f in sums) and has_numbers(answer) and not _BACKED.search(answer):
        return ("every calculation you called failed, so your numbers have no source: pick the calculation that fits the question "
                "(beam_bending for deflection and stress, arithmetic for a formula) and call it with real values.")
    used = {f["tool"] for f in facts} | {str((f["args"] or {}).get("name", "")) for f in facts}
    claimed = next((n for n in re.findall(r"`([a-z]+(?:_[a-z0-9]+)+)`", answer) if n not in used and n in _calculations()), "")
    if claimed:
        return f"you name {claimed} as the source of a number, but did not call it: call it now and use its result."
    calcs = {str((f["args"] or {}).get("name", f["tool"])): f for f in good}      # the last run of each
    unit = changed_value(list(calcs.values()), asked) or wrong_sum(answer) or wrong_factor(answer, good, asked) or wrong_unit(answer, good, asked)
    if unit:
        return unit
    rating = "" if _BACKED.search(answer) else unknown_rating(answer, good, asked)
    if rating:
        return rating
    need = wanted_factor(asked)
    if _WEAK.search(answer):
        return ""
    last = {}                                    # a later run of the same calculation replaces the earlier one
    for f in good:
        if isinstance(f["out"], dict):
            last[(f["tool"], str((f["args"] or {}).get("name", "")))] = f
    for (tool, name), f in last.items():
        what = name or tool
        if f["out"].get("ok") is False:
            return f"{what} finds the limit is not met, and your answer does not say so."
        for key, v in _results(f["out"]):
            if key == "safety_factor" and 0 < v < need and "safety_factor" not in json.dumps(f["args"], default=str):
                return f"{what} gives a safety factor of {v:g}, below {need:g}, and your answer does not say so."
        for key in ("printed_mount_ok", "mesh_ok", "infinite_life", "actuator_strong_enough"):
            if _flag(f["out"], key) is False:
                return f"{what} reports {key} = false, and your answer does not say so."
    for m in _SAID_SF.finditer(answer):
        if 0 < float(m.group(1)) < min(need, SAFETY_FACTOR):
            return f"a safety factor of {m.group(1)} is below {min(need, SAFETY_FACTOR):g}, and your answer does not call it too low."
    return ""


def _calculations() -> set[str]:
    from workbench import calcs
    return {c["name"] for rows in calcs.catalog()["calculations"].values() for c in rows} | {"eng_calc", "systems_calc"}


def _flag(value: Any, key: str) -> Any:
    if isinstance(value, dict):
        if key in value:
            return value[key]
        for v in value.values():
            f = _flag(v, key)
            if f is not None:
                return f
    return None


# ---------------------------------------------------------------------------- CAD
_METALS = ((r"stainless", "Stainless Steel"), (r"alumin|\bal ?\d{4}", "Aluminum"), (r"steel|\bs235|\bs355", "Steel"), (r"brass", "Brass"),
           (r"copper", "Copper"), (r"titan", "Titanium"), (r"cast iron", "Cast Iron"), (r"\babs\b", "ABS Plastic"), (r"\bpla\b", "PLA"),
           (r"nylon|\bpa ?\d+", "Nylon"), (r"polycarb|\bpc\b", "Polycarbonate"))


def cad_material(name: str) -> str:
    """The CAD's own name for a material named by its grade ("Aluminium 6061-T6" is "Aluminum" there)."""
    return next((m for pat, m in _METALS if re.search(pat, name, re.I)), name)


def design_now(measured: str) -> str:
    """The measured design in one line, so that nobody has to measure again."""
    m = _parsed(measured)
    rows = []
    for b in (m.get("bodies") or [])[:12] if isinstance(m, dict) else []:
        box = b.get("bbox") or {}
        size = " x ".join(f"{hi - lo:.4g}" for lo, hi in zip(box.get("min") or [], box.get("max") or []))
        rows.append(f"{b.get('name')}: {size} mm, volume {b.get('volume_mm3', 0):.1f} mm3, {b.get('mass_g', 0):.2f} g as {b.get('material')}"
                    + ("" if b.get("closed", True) else ", NOT CLOSED"))
    return "MEASURED NOW: " + "; ".join(rows) if rows else ""


def check_edit(name: str, args: dict, text: str) -> str:
    """What a CAD call that reports success did not do: a hole that hits nothing, a cut that changes no body."""
    out = _parsed(text)
    if not isinstance(out, dict):
        return ""
    if name == "batch":
        steps, results = args.get("commands") or [], out.get("results") or []
        if isinstance(steps, str):
            steps = _parsed(steps) or []
    else:
        steps, results = [args], [out]
    wrong = []
    for i, r in enumerate(results):
        if not isinstance(r, dict):
            continue
        r = r.get("result") if isinstance(r.get("result"), dict) else r
        step = steps[i] if i < len(steps) and isinstance(steps[i], dict) else {}
        command = str(step.get("command") or step.get("id") or "")
        idle = command.startswith("solid.") and "changed_bodies" in r and not (r.get("changed_bodies") or r.get("created_bodies") or r.get("removed_bodies"))
        said = str(r.get("warning") or "")
        if idle or re.search(r"no material|nothing|no effect|does not (?:touch|reach|cut)", said, re.I):
            wrong.append(f"{r.get('name') or command or 'step ' + str(i + 1)} ({said or 'it changed no body'})")
    return ("These steps ran but did nothing: " + "; ".join(wrong[:4]) + ". Correct their position or size, or delete them.") if wrong else ""


def check_design(measured: str, overlaps: str) -> str:
    """What is wrong with the design as it stands: nothing in it, a body that is not closed, parts inside each other."""
    m = _parsed(measured)
    if isinstance(m, dict) and "bodies" in m:
        if not m["bodies"]:
            return "the design has no body: nothing was modelled."
        for b in m["bodies"]:
            if isinstance(b, dict) and (b.get("closed") is False or (b.get("volume_mm3") or 0) <= 0):
                return f"body {b.get('name')} is not a closed solid."
    o = _parsed(overlaps)
    if isinstance(o, dict):
        hits = [x for x in o.get("interferences") or [] if isinstance(x, dict) and (x.get("volume_mm3") or 0) > 1]
        if hits:
            return ("parts overlap: " + "; ".join(f"{x.get('a')} and {x.get('b')} share {x['volume_mm3']:.0f} mm3" for x in hits[:4])
                    + ". Move or resize them, or say why the overlap is meant.")
    return ""
