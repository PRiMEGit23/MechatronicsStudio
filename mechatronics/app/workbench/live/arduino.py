"""Turn an Arduino sketch (the C++ that beginners and most projects write) into Python that the Live
runtime runs against simulated pins, in real time.

Handles: setup()/loop() and other functions; global and local variables of the usual types,
arrays with initialisers, `const`, `#define NAME value`; if / else if / else, for, while,
do-while, switch-case, break/continue/return; ++/--, compound assignment, the ternary operator,
casts, `sizeof(a)/sizeof(a[0])`, numeric suffixes; library objects (Servo, Adafruit_NeoPixel, and
any other class as a stub that answers 0). Not handled (reported with the line): pointers and
references used as such, structs and classes defined in the sketch, templates, goto, `++` inside
an expression.

    py, lines = transpile(source)      # lines[i] = the sketch line of Python line i + 1
"""
from __future__ import annotations

import re

TYPES = (r"(?:const\s+|static\s+|volatile\s+|unsigned\s+|signed\s+|long\s+|short\s+)*"
         r"(?:int|long|short|float|double|bool|boolean|byte|char|word|String|size_t|uint8_t|uint16_t|uint32_t|uint64_t|"
         r"int8_t|int16_t|int32_t|int64_t|unsigned|auto|void)\b")
DECL = re.compile(rf"^\s*{TYPES}[\s\*&]*(.*)$")
FUNC = re.compile(rf"^\s*(?:static\s+|inline\s+)*(?:{TYPES}|[A-Za-z_]\w*)[\s\*&]+([A-Za-z_]\w*)\s*\((.*)\)\s*$", re.S)
OBJ = re.compile(r"^\s*([A-Z_][A-Za-z_0-9]*)\s+([A-Za-z_]\w*)\s*(\((.*)\))?\s*$", re.S)
CTRL = ("if", "for", "while", "switch", "else", "do")


class SketchError(Exception):
    def __init__(self, line, text):
        super().__init__(text)
        self.line, self.text = line, text


# ------------------------------------------------------------------------------------------ lexing
def _strip_comments(src: str) -> str:
    out, i, n = [], 0, len(src)
    while i < n:
        c = src[i]
        if c in "\"'":
            j = i + 1
            while j < n and src[j] != c:
                j += 2 if src[j] == "\\" else 1
            out.append(src[i:j + 1])
            i = j + 1
        elif src.startswith("//", i):
            j = src.find("\n", i)
            i = n if j < 0 else j
        elif src.startswith("/*", i):
            j = src.find("*/", i + 2)
            seg = src[i:(n if j < 0 else j + 2)]
            out.append("\n" * seg.count("\n"))
            i = n if j < 0 else j + 2
        else:
            out.append(c)
            i += 1
    return "".join(out)


def _items(src: str):
    """Split into ('stmt', text, line), ('open', header, line), ('close', '', line); preprocessor lines
    come as ('pre', text, line)."""
    items, buf, line, start_line, depth = [], [], 1, 1, 0
    i, n = 0, len(src)

    def flush(kind):
        nonlocal buf
        text = "".join(buf).strip()
        if kind == "stmt" and not text:
            buf = []
            return
        items.append((kind, text, start_line))
        buf = []

    while i < n:
        c = src[i]
        if not "".join(buf).strip():
            start_line = line
        if c == "#" and not "".join(buf).strip():
            j = src.find("\n", i)
            j = n if j < 0 else j
            items.append(("pre", src[i:j].strip(), line))
            i = j
            continue
        if c in "\"'":
            j = i + 1
            while j < n and src[j] != c:
                j += 2 if src[j] == "\\" else 1
            buf.append(src[i:j + 1])
            line += src[i:j + 1].count("\n")
            i = j + 1
            continue
        if c == "\n":
            line += 1
        if c == "(" or c == "[":
            depth += 1
        elif c == ")" or c == "]":
            depth -= 1
        if depth == 0 and c == ";":
            flush("stmt")
        elif depth == 0 and c == "{":
            pre = "".join(buf).rstrip()
            if pre.endswith("=") or pre.endswith("[]") or re.search(r"\]\s*$", pre) and "=" in pre:
                # an initialiser list: keep it inside the statement
                k, d = i, 0
                while k < n:
                    if src[k] == "{":
                        d += 1
                    elif src[k] == "}":
                        d -= 1
                        if d == 0:
                            break
                    elif src[k] == "\n":
                        line += 1
                    k += 1
                buf.append(src[i:k + 1])
                i = k + 1
                continue
            flush("open")
        elif depth == 0 and c == "}":
            flush("stmt")
            items.append(("close", "", line))
        else:
            buf.append(c)
        i += 1
    if "".join(buf).strip():
        flush("stmt")
    return items


def _split_top(s: str, sep=","):
    parts, d, cur, q = [], 0, [], None
    for c in s:
        if q:
            cur.append(c)
            if c == q:
                q = None
            continue
        if c in "\"'":
            q = c
        elif c in "([{":
            d += 1
        elif c in ")]}":
            d -= 1
        if c == sep and d == 0:
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(c)
    parts.append("".join(cur))
    return [p.strip() for p in parts]


def _paren(s: str, start: int):
    """The index just after the ')' that closes the '(' at s[start]."""
    d = 0
    for k in range(start, len(s)):
        if s[k] == "(":
            d += 1
        elif s[k] == ")":
            d -= 1
            if d == 0:
                return k + 1
    return -1


# ------------------------------------------------------------------------------------------ expressions
CAST = re.compile(r"\(\s*(?:unsigned\s+|signed\s+)?(?:int|long|float|double|byte|char|bool|boolean|word|uint8_t|uint16_t|uint32_t|"
                  r"int8_t|int16_t|int32_t|size_t)\s*\)")


def expr(s: str) -> str:
    s = s.strip()
    if not s:
        return s
    # work outside string literals only
    parts = re.split(r"(\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*')", s)
    for k in range(0, len(parts), 2):
        t = parts[k]
        t = CAST.sub("", t)
        t = re.sub(r"sizeof\s*\(\s*(\w+)\s*\)\s*/\s*sizeof\s*\(\s*\1\s*\[\s*0\s*\]\s*\)", r"len(\1)", t)
        t = re.sub(r"sizeof\s*\(\s*(\w+)\s*\)", r"len(\1)", t)
        t = re.sub(r"\b(0[xX][0-9a-fA-F]+|\d+)(?:[uU][lL]{0,2}|[lL]{1,2}[uU]?)\b", r"\1", t)
        t = re.sub(r"\b(\d+\.\d*|\.\d+)[fF]\b", r"\1", t)
        t = re.sub(r"\b0[bB]([01]+)\b", r"0b\1", t)
        t = t.replace("&&", " and ").replace("||", " or ").replace("->", ".").replace("::", ".")
        t = re.sub(r"!(?!=)", " not ", t)
        t = re.sub(r"\btrue\b", "True", t)
        t = re.sub(r"\bfalse\b", "False", t)
        t = re.sub(r"\b(?:NULL|nullptr)\b", "None", t)
        t = re.sub(r"\bString\s*\(", "_S(", t)
        parts[k] = t
    out = "".join(parts)
    # string concatenation with numbers works in Arduino's String: make str + n work
    return _ternary(out)


def _ternary(s: str) -> str:
    """Rewrite every `c ? a : b` (at any nesting) as `(a if (c) else b)`."""
    for _ in range(50):
        q = _first_q(s)
        if q < 0:
            return s
        # the group the ? sits in: from after the opening bracket or comma at its depth
        d, start = 0, 0
        for k in range(q - 1, -1, -1):
            c = s[k]
            if c in ")]":
                d += 1
            elif c in "([":
                if d == 0:
                    start = k + 1
                    break
                d -= 1
            elif c == "," and d == 0:
                start = k + 1
                break
        d, colon, end = 0, -1, len(s)
        for k in range(q + 1, len(s)):
            c = s[k]
            if c in "([":
                d += 1
            elif c in ")]":
                if d == 0:
                    end = k
                    break
                d -= 1
            elif c == "?" and d == 0:
                d += 0
            elif c == ":" and d == 0 and colon < 0:
                colon = k
            elif c == "," and d == 0:
                end = k
                break
        if colon < 0:
            return s
        cond, a, b = s[start:q].strip(), s[q + 1:colon].strip(), s[colon + 1:end].strip()
        s = s[:start] + f" ({a} if ({cond}) else {b})" + s[end:]
    return s


def _first_q(s):
    qch = None
    for k, c in enumerate(s):
        if qch:
            if c == qch:
                qch = None
            continue
        if c in "\"'":
            qch = c
        elif c == "?":
            return k
    return -1


def _top_index(s, ch, start=0):
    d, q = 0, None
    for k in range(start, len(s)):
        c = s[k]
        if q:
            if c == q:
                q = None
            continue
        if c in "\"'":
            q = c
        elif c in "([{":
            d += 1
        elif c in ")]}":
            d -= 1
        elif c == ch and d == 0:
            return k
    return -1


def _init_list(s: str) -> str:
    s = s.strip()
    if s.startswith("{") and s.endswith("}"):
        inner = s[1:-1].strip()
        return "[" + ", ".join(_init_list(x) for x in _split_top(inner) if x) + "]"
    return expr(s)


# ------------------------------------------------------------------------------------------ statements
def _decl(text: str):
    """A declaration -> [(name, python value)] or None."""
    m = DECL.match(text)
    if not m:
        return None
    rest = m.group(1).strip()
    if not rest or "(" in rest.split("=")[0] and "[" not in rest.split("=")[0] and "=" not in rest:
        return None                   # a prototype like `void foo(int a)`
    out = []
    for part in _split_top(rest):
        if not part:
            continue
        part = part.lstrip("*& ")
        name, _, val = part.partition("=")
        name = name.strip()
        dims = re.findall(r"\[([^\]]*)\]", name)
        name = re.sub(r"\[.*", "", name).strip()
        if not re.fullmatch(r"[A-Za-z_]\w*", name):
            return None
        val = val.strip()
        if val:
            v = _init_list(val)
            if dims and v.startswith('"'):
                v = v                        # char buf[] = "text"
            elif dims and not v.startswith("["):
                v = f"[{v}] * ({expr(dims[0]) or 1})"
        elif dims:
            v = f"[0] * ({expr(dims[0])})" if dims[0].strip() else "[]"
            if len(dims) > 1:
                v = f"[[0] * ({expr(dims[1])}) for _ in range({expr(dims[0])})]"
        else:
            v = '""' if re.search(r"\bString\b", text.split(name)[0]) else "0"
        out.append((name, v))
    return out


def _simple(text: str) -> str:
    """One simple statement (no control keyword) -> Python."""
    t = text.strip()
    m = re.fullmatch(r"(\+\+|--)\s*([\w\.\[\]]+)|([\w\.\[\]]+)\s*(\+\+|--)", t)
    if m:
        name = m.group(2) or m.group(3)
        op = m.group(1) or m.group(4)
        return f"{expr(name)} {'+' if op == '++' else '-'}= 1"
    if t.startswith("return"):
        rest = t[6:].strip()
        return "return " + expr(rest) if rest else "return"
    if t in ("break", "continue"):
        return t
    d = _decl(t)
    if d is not None:
        return "; ".join(f"{n} = {v}" for n, v in d)
    m = OBJ.match(t)
    if m and m.group(1) not in ("Serial",) and not t.startswith(("delay", "return")) and "=" not in t:
        cls, name, args = m.group(1), m.group(2), m.group(4)
        return f"{name} = _obj({cls!r}, {expr(args) if args else ''})".replace(", )", ")")
    # compound assignment and plain expressions
    m = re.fullmatch(r"([\w\.\[\]\s]+?)\s*(<<=|>>=|\+=|-=|\*=|/=|%=|&=|\|=|\^=|(?<![=!<>])=(?!=))\s*(.+)", t, re.S)
    if m:
        return f"{expr(m.group(1))} {m.group(2)} {_init_list(m.group(3))}"
    return expr(t)


class _Out:
    def __init__(self):
        self.lines, self.src = [], []
        self.ind = 0

    def emit(self, text, line):
        for part in text.split("\n"):
            self.lines.append("    " * self.ind + part)
            self.src.append(line)


def transpile(source: str):
    src = _strip_comments(source)
    items = _items(src)
    out = _Out()
    globals_: list[str] = []
    stack = []                 # frames: {"kind", "step", "sw", "case_open"}
    funcs = []
    sw_n = 0
    i = 0
    # pass 1: global names
    depth = 0
    for kind, text, ln in items:
        if kind == "open":
            depth += 1
        elif kind == "close":
            depth -= 1
        elif kind == "stmt" and depth > 0 and text.strip().startswith("static "):
            d = _decl(text)
            if d:
                globals_ += [n for n, _ in d]      # a static local keeps its value: it lives as a global
        elif kind == "stmt" and depth == 0:
            d = _decl(text)
            if d:
                globals_ += [n for n, _ in d]
            m = OBJ.match(text)
            if m and not d:
                globals_.append(m.group(2))
        elif kind == "pre":
            m = re.match(r"#\s*define\s+(\w+)\s+(.+)", text)
            if m and "(" not in m.group(1):
                globals_.append(m.group(1))

    def loop_frame():
        for f in reversed(stack):
            if f["kind"] in ("for", "while", "do"):
                return f
        return None

    def control(header, ln, has_block):
        """Emit a control header; returns the frame pushed (has_block) or the frame for one body statement."""
        nonlocal sw_n
        h = header.strip()
        if h == "else" or h.startswith("else ") and not h.startswith("else if"):
            out.emit("else:", ln)
            return {"kind": "else"}
        if h.startswith("else if") or h.startswith("if"):
            kw = "elif" if h.startswith("else") else "if"
            k = h.index("(")
            e = _paren(h, k)
            cond = h[k + 1:e - 1]
            out.emit(f"{kw} {expr(cond)}:", ln)
            return {"kind": "if", "rest": h[e:].strip()}
        if h.startswith("while"):
            k = h.index("(")
            e = _paren(h, k)
            out.emit(f"while {expr(h[k + 1:e - 1]) or 'True'}:", ln)
            return {"kind": "while", "rest": h[e:].strip(), "tick": True}
        if h.startswith("for"):
            k = h.index("(")
            e = _paren(h, k)
            inner = h[k + 1:e - 1]
            parts = _split_top(inner, ";")
            if len(parts) != 3:
                raise SketchError(ln, "this for loop is not in the form for (start; condition; step)")
            init, cond, step = parts
            for piece in _split_top(init):
                if piece:
                    out.emit(_simple(piece), ln)
            out.emit(f"while {expr(cond) if cond else 'True'}:", ln)
            steps = [_simple(s) for s in _split_top(step) if s]
            return {"kind": "for", "step": steps, "rest": h[e:].strip(), "tick": True}
        if h == "do":
            out.emit("while True:", ln)
            return {"kind": "do", "tick": True}
        if h.startswith("switch"):
            k = h.index("(")
            e = _paren(h, k)
            sw_n += 1
            out.emit(f"_sw{sw_n} = {expr(h[k + 1:e - 1])}", ln)
            out.emit("if False:", ln)
            out.ind += 1
            out.emit("pass", ln)
            out.ind -= 1
            return {"kind": "switch", "sw": f"_sw{sw_n}", "case": False}
        raise SketchError(ln, f"cannot read `{h}`")

    def body_stmt(frame, text, ln):
        """A control statement with a single statement body (no braces)."""
        out.ind += 1
        if frame.get("tick"):
            out.emit("_tick()", ln)
        statement(text, ln)
        if frame["kind"] == "for":
            for s in frame["step"]:
                out.emit(s, ln)
        out.ind -= 1

    def statement(text, ln):
        t = text.strip()
        if not t:
            return
        head = re.match(r"(else\s+if|if|while|for|switch)\s*\(", t)
        if head or t == "else" or t.startswith("else "):
            if t.startswith("else") and not t.startswith("else if"):
                fr = control("else", ln, False)
                rest = t[4:].strip()
            else:
                fr = control(t, ln, False)
                rest = fr.get("rest", "")
            if not rest:
                out.ind += 1
                out.emit("pass", ln)
                out.ind -= 1
                return
            body_stmt(fr, rest, ln)
            return
        m = re.match(r"(case\s+(.+?)|default)\s*:(?!:)\s*(.*)$", t, re.S)
        if m:
            sw = next((f for f in reversed(stack) if f["kind"] == "switch"), None)
            if not sw:
                raise SketchError(ln, "`case` outside a switch")
            if sw["case"]:
                out.ind -= 1
            if m.group(1) == "default":
                out.emit("else:", ln)
            else:
                out.emit(f"elif {sw['sw']} == ({expr(m.group(2))}):", ln)
            out.ind += 1
            out.emit("pass", ln)
            sw["case"] = True
            if m.group(3).strip():
                statement(m.group(3), ln)
            return
        if t == "break" and stack and any(f["kind"] == "switch" for f in stack) and not _in_loop_inside_switch():
            out.emit("pass", ln)
            return
        if t.startswith("static ") and _decl(t):
            for n_, v in _decl(t):
                out.emit(f"if _once({n_!r}): {n_} = {v}", ln)
            return
        if t == "continue":
            lf = loop_frame()
            if lf and lf["kind"] == "for":
                for s in lf["step"]:
                    out.emit(s, ln)
        out.emit(_simple(t), ln)

    def _in_loop_inside_switch():
        for f in reversed(stack):
            if f["kind"] == "switch":
                return False
            if f["kind"] in ("for", "while", "do"):
                return True
        return False

    pending_do = None
    while i < len(items):
        kind, text, ln = items[i]
        if kind == "pre":
            m = re.match(r"#\s*define\s+(\w+)\s+(.+)", text)
            if m and "(" not in m.group(1) and not stack:
                out.emit(f"{m.group(1)} = {expr(m.group(2))}", ln)
            elif m and "(" in text.split()[1]:
                raise SketchError(ln, "function-like #define macros are not simulated: write a function instead")
            i += 1
            continue
        if pending_do is not None:
            # the `while (cond)` after a do { } block
            fr = pending_do
            pending_do = None
            m = re.match(r"while\s*\((.*)\)\s*$", text.strip(), re.S) if kind == "stmt" else None
            if m:
                out.ind += 1
                out.emit(f"if not ({expr(m.group(1))}): break", ln)
                out.ind -= 1
                i += 1
                continue
        if kind == "open":
            h = text.strip()
            if not stack or all(f["kind"] == "ns" for f in stack):
                m = FUNC.match(h)
                if m and not re.match(r"(if|for|while|switch)\b", h):
                    name, params = m.group(1), m.group(2).strip()
                    names = []
                    for prm in _split_top(params):
                        if not prm or prm == "void":
                            continue
                        prm = re.sub(r"=.*", "", prm).strip()
                        nm = re.findall(r"([A-Za-z_]\w*)\s*(?:\[\s*\])?$", prm)
                        if nm:
                            names.append(nm[0])
                    out.emit(f"def {name}({', '.join(names)}):", ln)
                    out.ind += 1
                    gl = [g for g in globals_ if g not in names]
                    if gl:
                        out.emit("global " + ", ".join(dict.fromkeys(gl)), ln)
                    out.emit("pass", ln)
                    stack.append({"kind": "func"})
                    funcs.append(name)
                    i += 1
                    continue
                if re.match(r"(struct|class|union|enum|namespace|template)\b", h):
                    raise SketchError(ln, f"`{h.split()[0]}` definitions are not simulated yet")
            if not h:
                out.emit("if True:", ln)
                out.ind += 1
                out.emit("pass", ln)
                stack.append({"kind": "block"})
                i += 1
                continue
            if re.match(r"(case\b|default\s*:)", h):
                statement(h, ln)
                out.emit("if True:", ln)
                out.ind += 1
                out.emit("pass", ln)
                stack.append({"kind": "block"})
                i += 1
                continue
            fr = control(h, ln, True)
            if fr["kind"] != "switch":
                out.ind += 1
                if fr.get("tick"):
                    out.emit("_tick()", ln)
                out.emit("pass", ln)
            stack.append(fr)
            i += 1
            continue
        if kind == "close":
            if not stack:
                raise SketchError(ln, "a } with no { before it")
            fr = stack.pop()
            if fr["kind"] == "for":
                for s in fr["step"]:
                    out.emit(s, ln)
            if fr["kind"] == "switch":
                if fr["case"]:
                    out.ind -= 1
            else:
                out.ind -= 1
            if fr["kind"] == "do":
                pending_do = fr
            i += 1
            continue
        # a statement
        if not stack:
            d = _decl(text)
            if d is not None:
                for n_, v in d:
                    out.emit(f"{n_} = {v}", ln)
            elif OBJ.match(text) and not re.match(rf"\s*{TYPES}", text):
                out.emit(_simple(text), ln)
            elif FUNC.match(text) or re.match(rf"{TYPES}", text):
                pass                                       # a prototype
            else:
                out.emit(_simple(text), ln)
        else:
            statement(text, ln)
        i += 1
    if stack:
        raise SketchError(items[-1][2] if items else 1, "a { is never closed")
    if "setup" not in funcs or "loop" not in funcs:
        raise SketchError(1, "the sketch needs both setup() and loop()")
    return "\n".join(out.lines) + "\n", out.src
