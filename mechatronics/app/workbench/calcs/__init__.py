"""Engineering calculation library.

Each calculation is a plain function registered with @calc. Agents reach all of them through two
tools — `eng_calc_catalog` (what exists, inputs, units) and `eng_calc` (run one) — so the library
can grow without flooding a local model with hundreds of tool schemas.

Conventions: SI-ish engineering units stated in every input name (mm, N, N_m, MPa, rpm, V, A, ohm,
uF, kHz, C). Every result carries `formula` and `assumptions` so a reviewer can check it.
"""
from __future__ import annotations

import ast
import math
import operator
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


def guide() -> str:
    """Every calculation on its own line: name, what it is for, inputs ("?": may be left out)."""
    return "\n".join(f"- {c['name']}: {c['summary']} Inputs: "
                     + ", ".join(k + ("" if "(required)" in v else "?") for k, v in c["inputs"].items())
                     for rows in catalog()["calculations"].values() for c in rows)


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
    name = {"cantilever_frequency": "natural_frequency"}.get(name, name)      # its name before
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
    for k, v in list(inputs.items()):  # "0.3, 0.2" or "[0.3, 0.2]" for a list
        if isinstance(v, str) and k in params and str(params[k].annotation).startswith("list"):
            try:
                inputs[k] = json.loads(v if v.strip().startswith("[") else f"[{v}]")
            except ValueError:
                return {"ok": False, "error": f"{k} must be a list, like [350, 175]", "inputs": c.inputs}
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


_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.USub: operator.neg, ast.UAdd: operator.pos}
_NAMES = {"pi": math.pi, "sqrt": math.sqrt, "sin": math.sin, "cos": math.cos, "tan": math.tan}


def evaluate(text: str) -> float:
    """The value of a plain arithmetic expression. Nothing else runs: no names but those above, no attributes."""
    def val(n):
        if isinstance(n, ast.Constant) and type(n.value) in (int, float):
            return float(n.value)
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Pow):
            a, b = val(n.left), val(n.right)
            if abs(b) > 20 or a < 0 and b != int(b):
                raise ValueError("power out of range")
            return a ** b
        if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](val(n.left), val(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](val(n.operand))
        if isinstance(n, ast.Name) and n.id == "pi":
            return math.pi
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in _NAMES and n.func.id != "pi" and len(n.args) == 1:
            return _NAMES[n.func.id](val(n.args[0]))
        raise ValueError("only numbers, + - * / ** ( ), sqrt, sin, cos, tan and pi, without units")
    text = str(text).replace("^", "**").replace("×", "*").replace("÷", "/").replace("−", "-")
    if len(text) > 500:
        raise ValueError("expression too long")
    try:
        return val(ast.parse(text.strip(), mode="eval").body)
    except (SyntaxError, OverflowError, RecursionError) as e:
        raise ValueError(f"cannot read the expression: {e}") from e


def r(x, n=4):
    """Round to n significant figures for readable output."""
    if isinstance(x, (int,)) or x == 0:
        return x
    from math import floor, log10
    return round(x, -int(floor(log10(abs(x)))) + (n - 1))
