"""Formulas as plain text. The chat shows LaTeX as it is written, and models write it even when told not to:
"$R = \\frac{8.8\\,\\text{V}}{0.015\\,\\text{A}} \\approx 587\\,\\Omega$" becomes "R = 8.8 V / 0.015 A ≈ 587 Ω"."""
from __future__ import annotations

import re

_SIGNS = {
    "times": "×", "cdot": "·", "approx": "≈", "le": "≤", "leq": "≤", "ge": "≥", "geq": "≥", "ne": "≠", "neq": "≠", "pm": "±",
    "div": "÷", "to": "→", "rightarrow": "→", "Rightarrow": "⇒", "implies": "⇒", "infty": "∞", "propto": "∝", "sim": "~", "ll": "≪", "gg": "≫",
    "circ": "°", "degree": "°", "sum": "Σ", "partial": "∂", "ldots": "…", "dots": "…", "cdots": "…", "quad": " ", "qquad": " ", "left": "", "right": "",
    "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "Delta": "Δ", "epsilon": "ε", "varepsilon": "ε", "eta": "η", "theta": "θ",
    "lambda": "λ", "mu": "µ", "nu": "ν", "pi": "π", "rho": "ρ", "sigma": "σ", "Sigma": "Σ", "tau": "τ", "phi": "φ", "varphi": "φ",
    "omega": "ω", "Omega": "Ω", "zeta": "ζ", "kappa": "κ", "Phi": "Φ", "max": "max", "min": "min", "sin": "sin", "cos": "cos", "tan": "tan",
    "ln": "ln", "log": "log", "exp": "exp",
}
_UP = str.maketrans("0123456789+-n", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻ⁿ")
_CODE = re.compile(r"(```.*?(?:```|\Z)|`[^`\n]*`)", re.S)
_MATH = re.compile(r"\$\$(.+?)\$\$|\\\[(.+?)\\\]|\\\((.+?)\\\)|(?<![\\$\w])\$(?=\S)([^$\n]+?)(?<=\S)\$(?![\d$])", re.S)
_ARG = r"\{((?:[^{}]|\{[^{}]*\})*)\}"


def _group(text: str) -> str:
    """Brackets around a sum or product that goes under or over a fraction line; "8.8 V" needs none."""
    text = text.strip()
    single = re.fullmatch(r"\S+|[\d.,]+ \S+", text) and not re.search(r"\S[+×*÷±/]", text)
    return text if single else f"({text})"


def _formula(text: str) -> str:
    text = re.sub(r"\\[,;:! ]|~|\\\\", " ", text.replace("{,}", ","))
    text = re.sub(r"\\(?:left|right)(?![a-zA-Z])\.?|\\(?:displaystyle|textstyle|limits)(?![a-zA-Z])", "", text)
    text = re.sub(r"\^\s*(?:\{\s*\\circ\s*\}|\\circ(?![a-zA-Z]))", "°", text)
    text = re.sub(r"\\([a-zA-Z]+)", lambda m: _SIGNS.get(m[1], m[0]), text)
    for _ in range(6):                       # from the inside out
        before = text
        text = re.sub(r"\\(?:text|textbf|textit|mathrm|mathbf|mathit|mathsf|boldsymbol|operatorname|boxed|bar|vec|hat|dot)\s*" + _ARG, r"\1", text)
        text = re.sub(r"\\[dt]?frac\s*" + _ARG + r"\s*" + _ARG, lambda m: f"{_group(m[1])} / {_group(m[2])}", text)
        text = re.sub(r"\\sqrt\s*" + _ARG, r"√(\1)", text)
        if text == before:
            break
    text = re.sub(r"\^\s*(?:\{([0-9n+-]+)\}|([0-9n]))", lambda m: (m[1] or m[2]).translate(_UP), text)
    text = re.sub(r"\^\s*\{([^{}]*)\}", r"^(\1)", text)
    text = re.sub(r"_\s*\{([^{}]*)\}", lambda m: "_" + m[1].strip().replace(" ", "_"), text)
    text = re.sub(r"\\([a-zA-Z]+)", lambda m: m[1], text)
    text = re.sub(r"\\([%$&#_{}])", r"\1", text)
    text = re.sub(r"(?<=\d )µ (?=[A-Za-z]\b)", "µ", text)
    return re.sub(r"[ \t]{2,}", " ", re.sub(r"(?<!\\)[{}&]", "", text)).strip()


def _is_math(text: str) -> bool:
    """A formula and not two prices ("$5 and $10")."""
    return bool(re.search(r"[\\^_=]", text) or re.fullmatch(r"[A-Za-z][\w']{0,3}|[\d.,]+\s*[A-Za-z%°Ωµ]{0,4}|\([\d., -]+\)", text.strip()))


def plain_math(text: str) -> str:
    """The text with its LaTeX formulas written as plain text; code is left alone."""
    if not text or ("$" not in text and "\\" not in text):
        return text

    def swap(m):
        body = next(g for g in m.groups() if g is not None)
        return _formula(body) if m[4] is None or _is_math(body) else m[0]
    parts = _CODE.split(text)
    return "".join(p if i % 2 else _MATH.sub(swap, p) for i, p in enumerate(parts))
