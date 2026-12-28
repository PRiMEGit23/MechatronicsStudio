"""How much work a request gets, and from whom: rules first, one short call to the model only when they do not settle it.

  fast    one question with one answer: no plan, no thinking
  normal  a calculation or a choice in one or two fields: a short plan, tools, a check
  deep    a design, a comparison or a review: a plan with thinking, the departments it needs, a check

The user picks the level by starting a message with "fast:", "normal:" or "deep:" (or /fast, /normal, /deep);
a message of just "/deep" sets it for the whole chat, "/auto" gives the choice back.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

LEVELS = ("fast", "normal", "deep")
DEPARTMENTS = ("mechanical", "electronics", "communication")
MAX_DEPARTMENTS = {"fast": 1, "normal": 2, "deep": 3}

_KEYWORDS = {
    "mechanical": r"brackets?|mount\w*|frames?|housings?|enclosures?|gears?|gearbox|shafts?|bearings?|arms?|links?|joints?|torques?|stiff\w*|"
                  r"stress\w*|materials?|print\w*|cad|fasteners?|screws?|bolts?|welds?|sheet|cnc|mechanisms?|loads?|payload|deflect\w*|bend\w*|"
                  r"thermal|heat\w*|plates?|walls?|holes?|springs?|belts?|pulleys?|petg|pla|abs|alumini?um|steel|cantilever|tolerance|fit",
    "electronics": r"servos?|motors?|drivers?|power|batter(?:y|ies)|voltage|volts?|currents?|amps?|pcb|circuits?|sensors?|wir(?:e|es|ing)|harness|"
                   r"connectors?|regulators?|esc|relays?|leds?|suppl(?:y|ies)|resistors?|capacitors?|fuses?|mosfets?|diodes?|converters?|lipo|"
                   r"steppers?|solenoids?|ground|echo|divider|pull-?ups?",
    "communication": r"firmware|code|sketch|arduino|esp32\S*|pico|raspberry|uart|i2c|spi|can bus|wi-?fi|bluetooth|ble|ros ?2?|control(?:ler)?|pid|"
                     r"kinematics?|pwm|protocols?|network|mqtt|serial|gpio\d*|interrupts?|library|python|c\+\+",
}
_WORDS = {d: re.compile(rf"\b(?:{w})\b", re.I) for d, w in _KEYWORDS.items()}
_QUANTITY = re.compile(r"\b\d+(?:[.,]\d+)?\s*(?:mm|cm|m|kg|g|n|nm|n.m|v|a|ma|w|mw|ah|mah|wh|hz|khz|rpm|°c?|deg|%|ohms?|Ω|mpa|gpa|bar|s|min|h|hours?)\b", re.I)
_DESIGN = re.compile(r"\b(?:design|develop|architect\w*|build|create|invent|finish this|complete (?:the|this|my)|from scratch|come up with)\b", re.I)
_MAKE = re.compile(r"\b(?:make|model|draw|cad|export|step file)\b", re.I)
_SYSTEM = re.compile(r"\b(?:robots?|arm|machine|drone|rover|gripper|vehicle|product|system|printer|conveyor|turret|gimbal)\b", re.I)
_WIDE = re.compile(r"\b(?:review|trade-?offs?|parts list|bill of materials|bom|whole (?:design|system|robot|machine)|architecture|"
                   r"pros and cons|root cause|failure modes?|fmea)\b", re.I)
_BUILD = re.compile(r"^\W*(?:(?:please|now|then|can you|could you|i want you to|let'?s)\s+)*(?:build|make|model|create|draw|develop)\b|\bwrite the spec\b", re.I)
_WORK = re.compile(r"\b(?:calculate|compute|siz(?:e|ing)|dimension|how thick|strong enough|hold|safety factor|deflection|run ?time|how long|choose|"
                   r"which .{3,60}\bor\b|compare|check)\b", re.I)
_ASKS = re.compile(r"\?\s*$|^\s*(?:what|which|who|when|where|why|how|is|are|can|could|do|does|should|will|convert|explain|tell me|name)\b", re.I | re.M)
_CHOSEN = re.compile(r"^\s*(?:/(fast|normal|deep|auto)\b[:,]?|(fast|normal|deep)\s*:)\s*", re.I)
_SAID = ((re.compile(r"\b(?:think (?:hard|harder|deeply|carefully|it through)|take your time|in depth|thorough(?:ly)?)\b", re.I), "deep"),
         (re.compile(r"\b(?:quick(?:ly)?(?: answer| question)?|short answer|just the (?:number|value|answer))\b", re.I), "fast"))


@dataclass
class Route:
    level: str = "normal"
    departments: list[str] = field(default_factory=list)
    why: str = ""
    sure: bool = True
    build: bool = False                  # it asks for a thing to be built, not for an answer


def small_job(text: str) -> bool:
    """One part or one small task, not a system: it needs no reviews, requirements or risk papers."""
    return not (_SYSTEM.search(text) or needs_process(text))


def needs_process(text: str) -> bool:
    return bool(_WIDE.search(text) or re.search(r"\brequirements?\b|\brisk|\b(?:PDR|CDR|PRR)\b", text, re.I))


def chosen_level(text: str) -> tuple[str, str]:
    """The level the user asks for ("" for none), and the message without that word."""
    m = _CHOSEN.match(text or "")
    if m:
        return (m.group(1) or m.group(2)).lower(), text[m.end():].strip()
    for pat, level in _SAID:
        if pat.search(text or ""):
            return level, text
    return "", text


def departments(text: str) -> dict[str, int]:
    """How often each department's words come up in a request, most first."""
    n = {d: len({w.lower() for w in p.findall(text or "")}) for d, p in _WORDS.items()}
    return dict(sorted(((d, s) for d, s in n.items() if s), key=lambda x: -x[1]))


def by_rules(text: str, project: bool = False) -> Route:
    """The level and departments as far as simple rules tell; `sure` is False where they do not."""
    words, quantities = len(text.split()), len(_QUANTITY.findall(text))
    asks = bool(_ASKS.search(text))
    found = departments(text)
    top = max(found.values(), default=0)
    picked = [d for d, s in found.items() if s * 2 >= top]

    def route(level, why, sure=True):
        return Route(level, picked[:MAX_DEPARTMENTS[level]], why, sure, bool(_BUILD.search(text)) and not project)
    if _WIDE.search(text) and words > 6:
        return route("deep", "a review or a whole system")
    if _DESIGN.search(text):
        if len(found) > 1 or words > 60 or _SYSTEM.search(text):
            return route("deep", "a design across departments")
        return route("normal", "one part to design")
    if _MAKE.search(text) and not asks or project:
        return route("deep" if words > 150 else "normal", "work on a project" if project else "something to make")
    if asks and words <= 25 and not _WORK.search(text):
        return route("fast", "one question")
    if quantities >= 3 or (_WORK.search(text) and quantities):
        return route("normal", "a calculation")
    if words <= 45 and asks:
        return route("fast", "one question")
    if words <= 6:
        return route("fast", "a short message")
    return route("normal", "", False)


def ask_model(leads: str) -> str:
    """The instruction for the one short call that decides what the rules do not."""
    return ("You sort requests to a mechatronics team. Levels: fast = one question with one answer; normal = a calculation or a choice "
            f"in one or two fields; deep = a design, a comparison or a review across fields. Departments:\n{leads}\n"
            'Reply with JSON only: {"level": "fast|normal|deep", "departments": [...]}, naming only the departments it needs, '
            "most relevant first.")


def read_reply(text: str, rules: Route) -> Route:
    """The model's reply as a route; what it leaves out comes from the rules."""
    m = re.search(r"\{.*\}", text or "", re.S)
    try:
        v = json.loads(m.group(0)) if m else {}
    except ValueError:
        v = {}
    level = str(v.get("level", "")).lower() if isinstance(v, dict) else ""
    level = level if level in LEVELS else rules.level
    named = parse_departments(text)
    return Route(level, (named or rules.departments)[:MAX_DEPARTMENTS[level]], "sorted by the model")


def parse_departments(text: str) -> list[str]:
    m = re.search(r"\{.*\}", text or "", re.S)
    names: list[str] = []
    if m:
        try:
            v = json.loads(m.group(0)).get("departments", [])
            names = [str(x).lower().strip() for x in v] if isinstance(v, list) else []
        except (ValueError, AttributeError):
            names = []
    if not names:
        names = [d for d in DEPARTMENTS if d in (text or "").lower()]
    out = []
    for n in names:
        for d in DEPARTMENTS:
            if n.startswith(d[:4]) and d not in out:
                out.append(d)
    return out[:3]


def keyword_route(text: str) -> list[str]:
    return list(departments(text)) or list(DEPARTMENTS)
