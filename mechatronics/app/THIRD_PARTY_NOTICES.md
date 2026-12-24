# Third-party software

## Bundled with Mechatronics Studio
| Component | License | Use |
|---|---|---|
| three.js 0.170 | MIT (licenses/MIT-three.js.txt) | 3D viewer |
| CodeMirror 6 | MIT (licenses/MIT-CodeMirror.txt) | firmware editor |
| Barlow, Barlow Semi Condensed | SIL Open Font License 1.1 (licenses/OFL-Barlow.txt) | interface type |
| JetBrains Mono | SIL Open Font License 1.1 (licenses/OFL-JetBrainsMono.txt) | code type |
| pywebview | BSD-3-Clause | app window |
| pyserial | BSD-3-Clause | serial monitor |
| Python runtime (PyInstaller build) | PSF License | runtime |

## Separate programs the studio starts (not bundled; the user installs them)
These run as separate processes and talk to the studio through files, command lines or MCP. They
are not linked into the studio, and their licenses apply to them alone.

| Program | License | Role |
|---|---|---|
| Mechatronics Studio | MIT / Apache-2.0 | CAD engine and desktop CAD |
| CalculiX (ccx) | GPL-2.0 | FEA solver |
| Gmsh | GPL-2.0-or-later | meshing (run as `gmsh` program) |
| ngspice | BSD-3-Clause (+ some public-domain parts) | circuit simulation |
| KiCad / kicad-cli | GPL-3.0-or-later | PCB design |
| PlatformIO Core | Apache-2.0 | firmware builds |
| OpenFOAM | GPL-3.0 | CFD (optional) |
| ROS 2 | Apache-2.0 (mostly) | robotics (optional) |
| llama.cpp | MIT | local model server |
| Language model weights | per model card | check the license of the model you download |

If you redistribute any of the separate programs together with the studio (for example in a
bundle installer), you must comply with their licenses, including providing source for GPL programs.
