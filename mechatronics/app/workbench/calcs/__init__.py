"""Engineering calculation library.

Each calculation is a plain function registered with @calc. Agents reach all of them through two
tools — `eng_calc_catalog` (what exists, inputs, units) and `eng_calc` (run one) — so the library
can grow without flooding a local model with hundreds of tool schemas.

Conventions: SI-ish engineering units stated in every input name (mm, N, N_m, MPa, rpm, V, A, ohm,
uF, kHz, C). Every result carries `formula` and `assumptions` so a reviewer can check it.
"""
from __future__ import annotations

import difflib
import inspect
import json
import re
from dataclasses import dataclass
from typing import Callable


@dataclass
class Calc:
    name: str
    domain: str
    summary: str
    fn: Callable
    inputs: dict  # name -> "description [unit] (default)"


REGISTRY: dict[str, Calc] = {}


def calc(domain: str, summary: str, **inputs: str):
    def deco(fn):
        sig = inspect.signature(fn)
        docs = {}
        for p in sig.parameters.values():
            d = inputs.get(p.name, "")
            if p.default is not inspect.Parameter.empty:
                d += f" (default {p.default!r})"
            else:
                d += " (required)"
            docs[p.name] = d.strip()
        REGISTRY[fn.__name__] = Calc(fn.__name__, domain, summary, fn, docs)
        return fn
    return deco


def signatures() -> str:
    """Every calculation with its input names on one line; "?" marks the ones that may be left out."""
    return "; ".join(
        f"{c['name']}({', '.join(k + ('' if '(required)' in v else '?') for k, v in c['inputs'].items())})"
        for rows in catalog()["calculations"].values() for c in rows)


def catalog(domain: str = "") -> dict:
    _load()
    out = {}
    for c in REGISTRY.values():
        if domain and c.domain != domain:
            continue
        out.setdefault(c.domain, []).append({"name": c.name, "summary": c.summary, "inputs": c.inputs})
    return {"domains": sorted({c.domain for c in REGISTRY.values()}), "calculations": out}


def run(name: str, inputs: dict | None = None) -> dict:
    _load()
    c = REGISTRY.get(name)
    if not c:
        plain = {n.replace("_", ""): n for n in REGISTRY}
        close = [n for n in REGISTRY if name.lower() in n or n in name.lower()]
        close += [plain[m] for m in difflib.get_close_matches(re.sub(r"[^a-z0-9]", "", name.lower()), plain, 4, 0.6)
                  if plain[m] not in close]
        return {"ok": False, "error": f"unknown calculation '{name}'", "did_you_mean": close[:8],
                "hint": "call eng_calc_catalog to list calculations"}
    if isinstance(inputs, str):        # small models send the inputs as a JSON text
        try:
            inputs = json.loads(inputs)
        except ValueError:
            inputs = None
        if not isinstance(inputs, dict):
            return {"ok": False, "error": "inputs must be an object, like {\"power_W\": 10}", "inputs": c.inputs}
    inputs = dict(inputs or {})
    params = inspect.signature(c.fn).parameters
    for k, v in list(inputs.items()):  # forms send "8.8" as a number; class names etc. are strings
        if k in params and "str" in str(params[k].annotation) and "float" not in str(params[k].annotation) \
                and not isinstance(v, str) and v is not None:
            inputs[k] = str(v)
        elif isinstance(v, str) and k in params and any(t in str(params[k].annotation) for t in ("float", "int")):
            try:                           # "10" for 10
                inputs[k] = float(v) if "float" in str(params[k].annotation) else int(v)
            except ValueError:
                return {"ok": False, "error": f"{k} must be a plain number, not '{v}'", "inputs": c.inputs}
    try:
        res = c.fn(**inputs)
    except (TypeError, AttributeError) as e:
        return {"ok": False, "error": str(e), "inputs": c.inputs}
    except (ValueError, ZeroDivisionError, KeyError) as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}", "inputs": c.inputs}
    res.setdefault("ok", True)
    res["calculation"] = name
    return res


def _load():
    from . import elec, fits, mech, thermal  # noqa: F401  (registers on import)


def r(x, n=4):
    """Round to n significant figures for readable output."""
    if isinstance(x, (int,)) or x == 0:
        return x
    from math import floor, log10
    return round(x, -int(floor(log10(abs(x)))) + (n - 1))
