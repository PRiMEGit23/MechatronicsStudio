# Mechatronics Studio 0.1.0-beta.3

The third public pre-release, for Windows. It replaces 0.1.0-beta.2.

> **This is a beta.** Save often, keep copies of designs that matter, and check every result before
> you build something from it. AI suggestions can be wrong: verify calculations before manufacturing.

## Changes since 0.1.0-beta.2

- The AI team no longer stays on "thinking" for ever. A symbol such as → or Ω in its text ended the answer without telling the app.
- Design specs, requirements, FMEA, cost reports and analysis scripts can hold such symbols too. Projects from earlier versions still open.
- An error in the AI team now always ends the answer, so you can ask again.
- Much less thinking in circles with Qwen models, and an empty or cut-off answer is asked for again by itself.
- LOCK locks the saved spec at once. The team no longer says a part was modelled when nothing in the design changed.
- The team keeps to what you ask: a single part goes straight to the CAD agent, without a full project's paperwork.
- Design reviews check every critical finding a second time, so a sound design is no longer failed for a made-up fault.
- New calculations: beam bending, LED resistor, stepper steps. The parts, materials and fastener searches understand everyday names.
- Formulas in the chat are plain text, and long chats no longer overrun the model's context.

To update, close the app and run the new setup. Your designs and settings stay.

## Changes in 0.1.0-beta.2

- The engineering engine starts with the app again. In 0.1.0-beta.1 the message "The engineering engine stopped (exit code: 1)" appeared at every start, and the Engineering panels only worked once the AI team's chat had started.

## What it is

A desktop workspace for mechatronics design: 3D CAD, a parts library, fasteners, wiring, PCB,
firmware, simulation and an AI engineering team in one program. It runs locally. Nothing is sent
online unless you add an API key.

## Features

- **Design**: constrained sketches, a parametric timeline, assemblies with joints, sheet metal, drawings
- **Parts and fasteners**: about 2,900 parts, 1,219 of them with pinouts, and 64 fastener families with hole sizes and torque
- **Electronics**: schematic, PCB layout, rule checks, Gerbers, wiring harness, circuit simulation
- **Live**: boards in the model run your Arduino, MicroPython or Raspberry Pi program and light their LEDs
- **Simulate and Prep**: meshing, load cases and stress analysis
- **Studio and Systems**: surfacing and surface checks; rules, design tables, tubing, composites
- **AI team (beta)**: mechanical, electronics, communication, systems and review agents on your own model in LM Studio. Answers with numbers that no tool or source backs are marked "estimate"; 👍 and 👎 are kept on your computer
- **Files**: `.mstudio` designs; STEP, IGES, 3MF, STL, OBJ and glTF in and out; designs from earlier releases (`.sc` and the others) still open

## System requirements

| | |
|---|---|
| Windows | 10 or 11, 64-bit |
| Graphics | Direct3D 12 or Vulkan with a current driver. Without one a slower software renderer is used |
| Memory | 8 GB; 16 GB or more for large assemblies |
| Disk | about 3 GB |
| AI team (optional) | [LM Studio](https://lmstudio.ai) with a model that can call tools. Suggested: Qwen3.6-35B-A3B, Q4_K_M, with expert offload to the CPU on 16 GB graphics cards. No model is included |
| Optional programs | Gmsh and CalculiX (stress analysis), KiCad (footprints and 3D models), ngspice (circuits), PlatformIO (firmware) |

## Install

1. Download `Mechatronics-Studio-Setup-0.1.0-beta.3.exe` and compare its SHA-256 with `SHA256SUMS.txt`:
   `Get-FileHash .\Mechatronics-Studio-Setup-0.1.0-beta.3.exe`
2. Run it. **Windows SmartScreen will warn that it is from an unknown publisher**, because this beta is
   not code-signed. If the checksum matches, choose **More info**, then **Run anyway**.
3. It installs for your Windows account only and needs no administrator rights.
4. At the first start a window checks LM Studio, the loaded model and the AI team, and says how to fix
   what is missing. Everything except the AI team works without it.

Setup also adds the AI team to LM Studio's list of tool servers (`~/.lmstudio/mcp.json`). It keeps a
backup, leaves your other entries alone, and uninstalling removes the entry.

Uninstall it from Windows Settings › Apps. Your designs, `%USERPROFILE%\mstudio-team` and your settings stay.

The app does not check for updates. Look at the release page for new versions.

## Known issues

- Many panels have automated tests but have not all been tried by hand on Windows: PCB, Studio, Systems and Prep most of all.
- Local models can lose track in long tasks with many tools. Ask for one step at a time.
- "Estimate" marks answers where no tool ran and no source is linked. An answer without the mark can still be wrong.
- **Live**: every board counts as powered, wired or not; servo angles do not move joints; Arduino support is a subset (no classes, structs or pointers).
- **Parts**: positions of LEDs and connectors on less common boards are typical, not measured. Check the maker's drawing before you cut an enclosure.
- **Fasteners**: parts built by the app are several bodies, not one solid.
- Moving a board outline between PCB and the 3D model is a manual push or pull.
- Some geometry operations fail on unusual shapes; the feature then shows an error and the design stays as it was.
- Plugins made for earlier releases keep working; a few internal shader names still start with `sc_`.
- A few of the sample designs in the source code still use the older file format. They open normally and are not part of the installer.
- The Arabic, Hebrew, Japanese, Vietnamese and Chinese texts of the setup window and the privacy page have not been checked by a native speaker. Other languages show some of these texts in English.

## Licence

MIT or Apache-2.0, at your choice. The licences of everything it includes are in the install folder
and in **Help › About › Third-party licences**.
