"""Take out of the bundled Python what the app never uses, before it is packed.

    python mechatronics/tools/trim_python.py <bundled python folder>

pywin32 comes with an LGPL database module (adodbapi), an editor (Pythonwin) and a web server
extension; only its Win32 calls are needed, by the `mcp` package. Debug symbols (.pdb) go too.
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

UNUSED = ["adodbapi", "pythonwin", "isapi", "PyWin32.chm", "win32/Demos", "win32com/demos"]


def main() -> int:
    python = Path(sys.argv[1]) if len(sys.argv) == 2 else None
    if python is None or not (python / "python.exe").is_file():
        print(__doc__)
        return 2
    site = python / "Lib" / "site-packages"
    gone = 0
    for name in UNUSED:
        for p in [site / name, *site.glob(f"pywin32-*.dist-info/licenses/{name}")]:
            if p.is_dir():
                shutil.rmtree(p)
                gone += 1
            elif p.is_file():
                p.unlink()
                gone += 1
    for p in python.rglob("*.pdb"):
        p.unlink()
        gone += 1
    print(f"took out {gone} unused files and folders")
    return 0


if __name__ == "__main__":
    sys.exit(main())
