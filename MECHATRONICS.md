# Mechatronics Studio

Mechatronics Studio is a CAD program for mechatronics, built from SolidCraft's source code
(MIT OR Apache-2.0). Besides SolidCraft's part, assembly and drawing modelling, it has:

- **Engineering workspace**: panels for stress analysis (Gmsh + CalculiX, results drawn on the
  model), electronics and PCB (KiCad), firmware (PlatformIO) and engineering calculations.
- **Parts library**: 1,200+ built-in parametric parts (controller boards, single-board computers,
  sensors, displays, drivers, power, steppers, servos, DC and BLDC motors, fans, bearings,
  standoffs, batteries, connectors, passives, IC packages, switches), plus every KiCad 3D model when
  KiCad is installed. Search, pick, and insert it into the assembly. The AI team uses the same library.
- **Wiring**: a wire list with connectors (JST, Molex, Dupont, XT, screw terminals, Wago…), routing
  in 3D (pick two connector faces: the wire is routed around the parts, or through the faces you
  pick), routes laid as SolidCraft cable routes that follow the parts as they move, coloured 3D wires,
  checks (ampacity with bundle derating, voltage drop, contact ratings and gauge fit, bend radius)
  and the build documents: cut list, BOM, connection diagram.
- **Project workspace**: requirements and traceability, design reviews (SRR/PDR/CDR/PRR),
  failure modes (FMEA), risks and decisions.
- **AI engineering team** in the Assistant panel: a chief engineer, mechanical, electronics and
  communication leads and their engineers, and a design review board, running on your own
  model server.

All of it ships with the app and is set up the first time it starts.

## How it fits together

| Part | Where | What it does |
| --- | --- | --- |
| Engineering and Project workspaces | `mechatronics/app/plugin` (WebAssembly, built by `build.sh`) | the panels and ribbons, sandboxed like any SolidCraft plugin |
| Parts library | `mechatronics/app/workbench/parts` | part families; each part is built as STEP by solidcraft-cli the first time it is used, then kept in `%USERPROFILE%\sc-eng-team\library` |
| Engine | `mechatronics/app/team_agent/bridge.py` | runs the analysis, KiCad and PlatformIO jobs and fills the panels |
| Engineering team | `mechatronics/app/team_agent`, `agents/` | the Assistant's default agent (ACP) |
| Built-in setup | `crates/ui-egui/src/mechatronics.rs` | installs the workspaces with their folder approved, adds the team, starts and stops the engine, refreshes the panels when a job ends |

The engine and the workspaces exchange files in `%USERPROFILE%\sc-eng-team\bridge`. That folder
is the only one the workspaces may read or write.

## Building

Push to `main` or run **Actions → Mechatronics Studio (Windows) → Run workflow**. The installer,
`Mechatronics-Studio-Setup-<version>.exe`, is attached to the run. A `v*` tag also publishes it as
a release. SolidCraft's own workflows are kept, switched off, in `.github/workflows-upstream`.

## Own name, own data, no calls home

The app's name is Mechatronics Studio in every language and message. Settings and data live in
`%LOCALAPPDATA%\MechatronicsStudio`. It sends no usage statistics and no problem reports, does not
check for SolidCraft updates, and does not add itself to other AI apps unless the user turns that on.
File-format markers (STEP exporter name, clipboard tags) stay as they are so files keep working.

## Name and icon

The SolidCraft name, logo and app icon are covered by SolidCraft's brand licence
(`LICENSE-BRAND`). This build replaces the app icon and the English interface name with its own.
SolidCraft's interface icon artwork, also covered by that licence, is still used. Before you
distribute this build to other people, ask the SolidCraft maintainers for written permission or
replace that artwork.
