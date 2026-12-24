# Mechatronics Studio

One Windows app for mechatronics product development. A 29-agent AI engineering team works
beside you in the right-hand panel, with CAD, simulation, electronics, firmware and project
records in the same window.

| View | What you do there | Engine underneath |
|---|---|---|
| **Design** | See the model the team builds, refresh, fit, *Edit in Mechatronics Studio* for detailed sketching | Mechatronics Studio (headless, inside the app) |
| **Simulate** | Pick an analysis, see von Mises stress colours, scale deformation, read the verdict | Gmsh + CalculiX |
| **Electronics** | Boards (open in KiCad, rules check, Gerbers, 3D fit check), BOM, wiring/PCB reports | KiCad, ngspice |
| **Firmware** | Edit code, build, run tests, upload, serial monitor | PlatformIO, pyserial |
| **Project** | Review gates, requirements coverage, failure modes, risks, decisions, one-click design package | built in |
| **Calculate** | 26 checked engineering calculations with formulas and assumptions | built in |
| **Team / Settings** | The org chart; model endpoint; which tools are installed and how to get the rest | — |

### Install (Windows)

**Installer (for users):** the GitHub Actions workflow `.github/workflows/windows-build.yml` builds
`MechatronicsStudio-Setup-<version>.exe` on GitHub's Windows machines. Push a tag like `v0.1.0`, or
run the workflow by hand, and download the installer from the run's artifacts.

**From source (for you while developing):**
```bat
pip install -r requirements.txt
bin\mechatronics-studio.cmd
```
On first start, open **Settings**. It shows which engineering programs were found and how to install
the missing ones: Mechatronics Studio, the local model server (llama.cpp), CalculiX, Gmsh, KiCad, PlatformIO,
and optionally OpenFOAM and ROS 2. The studio starts your local model automatically when
`start_brain.ps1` is configured with your model file (`MODEL=` path).

### How it's put together
`studio/server.py` is a local backend. It listens only on 127.0.0.1, checks the Host header and
requires a per-launch token, so websites can't reach it. It hosts the team runtime, a headless
Mechatronics Studio session and the workbench, and streams the team's activity to the window. `studio/web/`
is the interface (three.js viewer, CodeMirror editor; all assets bundled, works offline).
`studio/app.py` opens it in a native window (pywebview / Edge WebView2).

GPL programs (CalculiX, Gmsh, KiCad, OpenFOAM) run as separate processes and are never bundled or
linked, so the studio itself can be MIT-licensed. See `THIRD_PARTY_NOTICES.md`.

The Mechatronics Studio Assistant-panel integration below still works if you prefer to work inside Mechatronics Studio.

---

## The engineering team (also usable inside Mechatronics Studio)

One window: **Mechatronics Studio**. You talk to the **Chief Engineer** in Mechatronics Studio's Assistant panel.
Behind it sits a 29-agent product-development organisation that works the way a professional team
does: measurable requirements, hand calculations before simulation, trade studies, FMEA, independent
design reviews at stage gates, traceability from every requirement to its design and its
verification evidence, and a full design package at the end.

```
You ⇄ Chief Engineer
 ├─ Systems & Quality ─── Systems Lead · Reliability & Safety · Cost & Sourcing · Technical Writer
 ├─ Mechanical ────────── Kinematics & Dynamics · Materials · Machine Design · Design (CAD) · CAE (FEA/CFD) · Thermal · DFM
 ├─ Electronics ───────── Power · Sensors & Actuators · Circuit Simulation · Harness · PCB · EMC & Signal Integrity
 ├─ Comms & Software ──── Protocols · Firmware · Controls & Kinematics SW · ROS 2 · Test & Validation · Vision · HMI
 └─ Design Review Board (independent; holds PDR / CDR / PRR)
```

## What's built in

| Area | Built-in tools (what the agents call) | Engine |
|---|---|---|
| CAD | the live design: parameters, features, assemblies, measure, interference, export STEP/3MF/STL/URDF | Mechatronics Studio |
| Calculation library | bolts & torques, bearing L10, shafts, spur gears, timing belts, springs, Goodman fatigue, buckling, natural frequency, ISO 286 fits, ISO 2768, tolerance stack-up (WC/RSS), inertia; voltage divider (E24/E96), RC, buck design, MOSFET loss, I²C pull-ups, CAN, NTC, battery packs, stepper speed, resolution; heatsink, enclosure, motor heating — **verified against 25 textbook/standard values** | Python |
| System sizing | arm torque cascade, gear window, beam, power/PSU/battery, AWG, IPC-2221 trace, PCB need score | Python |
| FEA | linear static, convergence study, C3D10 tets | Gmsh + CalculiX |
| CFD | incompressible external flow case (k-ω SST) | OpenFOAM |
| Circuits | transient/AC/DC with .meas results | ngspice |
| PCB | board outline + mounting holes from CAD, netlist lint, ERC/DRC, Gerber/drill/STEP/BOM export; board re-imports into Mechatronics Studio | KiCad |
| Firmware | project scaffolding, build, unit tests, static check, upload | PlatformIO |
| Robotics | URDF checks, colcon builds | ROS 2 |
| Materials | 16 materials (printed polymers, metals, composites) with comparison | Python |
| Systems engineering | requirements with IDs, traceability & V&V matrix, DFMEA (RPN + action priority), risk register, weighted trade studies with sensitivity | Python |
| Cost | BOM roll-up INR/USD, category split, top cost drivers | Python |
| Documentation | one-file HTML design package (spec → requirements → stages → reviews → FMEA → risks → cost → decisions) | Python |
| References | MCUs/SBCs, actuators & gearboxes, sensors/drivers/connectors, PCB DFM, standards & processes | Markdown |

## How a project runs

1. **Discovery → SRR.** The Chief asks 6–8 questions with defaults, writes `DESIGN_SPEC.md`, and waits
   for your **LOCK**. No department can start before the lock; the code enforces it.
2. **Requirements baseline.** The Systems Lead writes measurable requirements (`PERF-001`, `SAFE-002` …),
   the interface control document, budgets, the first risks and FMEA lines.
3. **Concept**: calculations, trade studies, electronics architecture → **PDR** by the review board.
4. **Detailed design**: CAD in Mechatronics Studio, FEA, thermal, harness, PCB, firmware, cost → **CDR**.
5. **Production readiness**: print/manufacturing files, assembly and bring-up docs → **PRR** →
   `docs/Design_Package.html`.

The code enforces the gates too: Stage 2 and later need PDR, Stage 7 needs CDR, and any critical
review finding fails the gate. Every hand-off and tool call appears as a card in the panel, with a
plan list. You can stop the team at any moment. **Team: pause each stage** mode stops for your
approval between steps.

## Install (once)

```bash
# 1. get this folder, then
bin/mstudio-agent setup --yes        # pip-installs gmsh + platformio, prints the rest for your OS
bin/mstudio-agent doctor             # shows what's found / missing (Windows: bin\mstudio-agent.cmd doctor)
```
Then in Mechatronics Studio:
- Preferences → AI → **Add agent… → Custom command** → the path printed by `mstudio-agent register`.
- Preferences → Assistant → **Allowed folders** → add `~/mstudio-team/projects`.

## Daily use: one click

`bin/mstudio-launch` (Windows: double-click `bin\mstudio-launch.cmd`) starts the local model if it
isn't running, waits until it answers, and opens Mechatronics Studio. Open the Assistant (Ctrl+Shift+A),
choose **mstudio-agent**, and describe what you want to build.

Terminal extras: `mstudio-agent calc` (list or run any calculation), `mstudio-agent report <project>`,
`mstudio-agent team` (org chart), `mstudio-agent doctor --probe` (checks that the model really calls tools).

## Configuration
`config/config.json` (or `~/.mstudio-team/config.json`, or env `MSTUDIO_TEAM_*`): model endpoint and name,
workspace, `approvals` (`ask` / `auto` for external programs), `vision`, step limits, and
`mstudio_app` if `studio` can't find Mechatronics Studio. Any agent can use its own `model:`. A cloud
model for the Chief and the review board plus the local Qwen for specialists works well.

## Customise
Agents are Markdown files in `agents/` (see `agents/README.md`). To add a Battery Engineer,
Industrial Designer or Compliance Engineer, copy a file and edit the front matter and prompt.
Calculations are Python functions with `@calc` in `workbench/calcs/`, and they appear in
`eng_calc_catalog` automatically.

## Tests
```bash
python tests/test_calcs.py       # 25 checks against ISO tables / textbook results
python tests/test_workbench.py   # every workbench tool (skips programs you don't have)
python tests/e2e_acp.py          # acts as Mechatronics Studio's panel: discovery → LOCK → requirements →
                                 # PDR review → gate block → CAD in Mechatronics Studio → CalculiX FEA
python tests/ui_studio.py        # drives the studio window in headless Chrome through a whole
                                 # project and screenshots every view into tests/screens/
```

## Limits
- The result is only as good as the model's planning and tool calling. Qwen-class 35B MoE models
  handle focused specialist tasks well. For long programs, use pause-each-stage mode or a stronger
  model for the Chief and the review board.
- One GPU means one agent thinks at a time.
- The PCB designer produces outlines, netlists and checks. Schematic capture and routing are still
  done by a person in KiCad.
- Compliance standards are referenced, not certified. Bring-up steps are instructions; nothing is
  claimed as tested on hardware.
- External engineering programs run in the agent's sidecar, because Mechatronics Studio plugins are
  sandboxed WebAssembly (see `docs/MSTUDIO_INTEGRATION.md` for deeper-integration paths).
