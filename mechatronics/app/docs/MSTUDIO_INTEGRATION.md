# Bringing more of the toolchain *into* Mechatronics Studio

Mechatronics Studio (Rust, MIT/Apache-2.0, `PRiMEGit23/MechatronicsStudio`) already gives us a lot:

| Need | Already in Mechatronics Studio | How the team uses it |
|---|---|---|
| Chat panel for agents | Assistant panel, ACP agents, per-message undo, approvals | The team **is** an ACP agent |
| CAD automation | MCP server (`find_commands`, `call_command`, `batch`, `measure`, `screenshot`, `export` …) | Design Engineer, read-only for others |
| Robot description | URDF / MJCF / SDF export, joints, dynamics, contact | ROS 2 engineer, `urdf_check` |
| PCB mechanical fit | KiCad `.kicad_pcb` import as a **linked** component (Update Links) | PCB designer ↔ design engineer loop |
| Manufacturing | STEP/IGES/3MF/STL, sheet metal, CAM features, drawings | DFM engineer |
| Plugins | WebAssembly plugins: commands, docked panels (`runtime.ui`), listeners, importers/exporters | Possible future team board (below) |

## Why the workbench runs outside Mechatronics Studio today

Mechatronics Studio plugins run as sandboxed WebAssembly components with fuel, memory and time limits. They
have **no network, process, clock or general filesystem API** (`docs/plugin-runtime.md`). File
access only goes to folders the user grants at install, and long jobs are capped at ten minutes.
That is a good security model, but it means a plugin cannot start CalculiX, ngspice, kicad-cli,
PlatformIO or OpenFOAM. So those tools live in the agent's workbench, and Mechatronics Studio stays the
source of geometry.

## Paths to deeper integration (in order of effort)

1. **Team Board plugin (WASM, no external processes).** It would be a docked panel (`runtime.ui`) that
   reads `<project>/.team/state.json`, `DECISIONS.md` and `exports/fea_*/summary.json` from a
   granted folder. It would show the stage, open issues, the FEA verdict per part and the BOM table.
   A `design.changed` listener would refresh it. Everything it needs exists in the plugin API.
2. **FEA results overlay.** Convert CalculiX `.frd` results to a coloured mesh (von Mises per vertex)
   in the workbench, export as glTF/3MF with vertex colours, and import it into Mechatronics Studio as a
   result body next to the part. It needs no Mechatronics Studio changes.
3. **Upstream proposal: a "host tools" capability.** Mechatronics Studio's RFC process (`docs/rfcs/`) is
   the place to propose a capability through which an approved plugin can ask the *host* to run a
   user-registered external program (fixed command + arguments, per-run approval, output only into
   granted folders), with job progress in the existing long-job UI. With it, FEA/SPICE/KiCad
   workbenches could become native ribbon tools with forms generated from their input schemas.
4. **Native simulation crate.** The most ambitious route is to embed a solver (for example a Rust
   FEM crate) as a Mechatronics Studio feature. That is a large contribution and should start as an RFC and a
   discussion with the maintainers.

If you work on Mechatronics Studio itself, follow its clean-room contribution rules (`CONTRIBUTING.md`).
