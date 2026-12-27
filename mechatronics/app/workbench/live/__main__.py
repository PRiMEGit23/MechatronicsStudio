"""python -m workbench.live <program> --board <board.json>  (see the package's docstring)."""
from __future__ import annotations

import argparse
import json
import runpy
import sys
import time
import traceback
from pathlib import Path

from . import runtime as rt
from .arduino import SketchError, transpile


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("program")
    ap.add_argument("--board", help="the board's indicators.json entry, as a file")
    ap.add_argument("--transpile-only", action="store_true", help="print the Python an Arduino sketch becomes")
    a = ap.parse_args()
    for stream in (sys.stdin, sys.stdout):   # JSON lines are UTF-8, whatever Windows' code page is
        stream.reconfigure(encoding="utf-8", errors="replace")
    info = json.loads(Path(a.board).read_text(encoding="utf-8")) if a.board else {"kind": "mcu", "consts": {}, "led_builtin": "13"}
    prog = Path(a.program)
    src = prog.read_text(encoding="utf-8", errors="replace")
    board = rt.Board(info)
    rt.BOARD = board
    if prog.suffix.lower() in (".ino", ".cpp", ".c", ".pde"):
        try:
            py, lines = transpile(src)
        except SketchError as e:
            rt.emit("error", line=e.line, text=e.text)
            return 1
        if a.transpile_only:
            print(py)
            return 0
        g = rt.arduino_api(board)
        try:
            code = compile(py, str(prog), "exec")
        except SyntaxError as e:
            ln = lines[e.lineno - 1] if e.lineno and e.lineno <= len(lines) else 0
            rt.emit("error", line=ln, text=f"this line is not understood by the simulator ({e.msg})")
            return 1
        rt.listen(board)
        rt.emit("ready", runtime="arduino")
        try:
            exec(code, g)
            g["setup"]()
            while True:
                t = time.monotonic()
                g["loop"]()
                if time.monotonic() - t < 0.0002:
                    time.sleep(0.0005)
        except Exception as e:                      # noqa: BLE001
            ln = 0
            for fr in traceback.extract_tb(e.__traceback__):
                if fr.filename == str(prog) and fr.lineno and fr.lineno <= len(lines):
                    ln = lines[fr.lineno - 1]
            rt.emit("error", line=ln, text=f"{type(e).__name__}: {e}")
            return 1
    # Python: MicroPython / CircuitPython on a microcontroller, RPi.GPIO / gpiozero on an SBC
    mods = rt.rpi_modules(board) if info.get("kind") == "sbc" else rt.micropython_modules(board)
    sys.modules.update(mods)
    rt.patch_print()
    rt.listen(board)
    rt.emit("ready", runtime="rpi" if info.get("kind") == "sbc" else "micropython")
    try:
        runpy.run_path(str(prog), run_name="__main__")
    except SystemExit:
        pass
    except KeyboardInterrupt:
        pass
    except Exception as e:                          # noqa: BLE001
        ln = 0
        for fr in traceback.extract_tb(e.__traceback__):
            if fr.filename == str(prog):
                ln = fr.lineno or 0
        rt.emit("error", line=ln, text=f"{type(e).__name__}: {e}")
        return 1
    # a script that set up callbacks and returned keeps running them until stopped
    rt.emit("end")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
