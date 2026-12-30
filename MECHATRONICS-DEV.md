# Mechatronics Studio: instructions for Claude Code (read first)

This folder is **Mechatronics Studio**, a fork of Mechatronics Studio 0.59.0 (base commit
`ba908dc3313d842d5fd2e65413b3d0110fb4f10b`, branch `mechatronics-studio`). It is built and used on
this Windows PC only. AGENTS.md below is upstream's guide: follow its engineering rules (no
panics/unwrap in app code, commands for everything, theme colours, no GPL code), but **ignore its
PR, claim, CI-push and GitHub workflow**. No pull requests or upstream workflow; remote
'origin' is public since 2026-12-26: never commit personal details, keys or private notes; push after each finished item. `origin` =
`https://PRiMEGit23@github.com/PRiMEGit23/MechatronicsStudio.git`.
One commit per fix, plain messages "<area>: <what>". Git Credential Manager must sign in as PRiMEGit23
(another account saved on this PC gets a permission error).

## Layout (what the fork added)
- `mechatronics/app/` Python engine and AI team (runs in the bundled Python 3.12)
  - `mstudio_team/` the AI team's one core: `core/` (roster, `router.py` fast/normal/deep
    level and departments, `runtime.py` agent loop, `verify.py` checks of answers and CAD edits in code,
    `team.py` ask_team/ask_department/design_review, blackboard memory), `llm.py` the only model client
    (settings `%APPDATA%/MechatronicsStudio/team.toml` [llm] base_url, api_key, model; empty model =
    the model LM Studio has loaded, never a second), `mcp_server.py` (the team in LM Studio's chat,
    stdio, `mcp` SDK), `studio.py` (CAD tools to the running app), `cli.py`
    (`python -m mstudio_team setup-lmstudio | doctor | ask "..."`). Tests: `tests/test_team.py`;
    with the real model: `tests/team_eval.py` (answers), `tests/team_bench.py` (time, tokens, errors, `--compare`).
  - `team_agent/` transports only: `acp_server.py` (the chat panel's ACP agent, uses the core),
    `bridge.py` (+ `bridge_ext.py`, `bridge_prep.py`) answers the native panels.
  - `agents/<department>/*.md` agent briefs. `workbench/registry.py` the agents' tools.
  - `workbench/parts/` parts library (about 2,900 parts) built as STEP by the CLI:
    `families_*.py` builders, `build.py` Part API (box, cyl, ring, hexagon, prism, revolve, side_prism,
    coil, header …), `pinouts.py` real pin layouts, `indicators.py` board LEDs and their drives,
    `families_sbc.py` ~100 SBCs, `families_mechanical.py` machine elements,
    `packages.py` electronic packages (pads, silkscreen, 3D body from one table) and `components.py`
    (287 electronic components: symbol kind, pins per package, ratings, SPICE model); after changing
    either run `python -m workbench.parts.ecad_export`, which writes `crates/ui-egui/src/mech_ecad_parts.rs`
    (never edit that file); `export_tree.py` builds
    the library folder + `index.json`, `pinouts.json`, `indicators.json`. Bump `LIB_VERSION` in
    `parts/__init__.py` when part geometry changes.
  - `workbench/fasteners/` Fasteners section (kernel ISO families via `parts.insert` + built families),
    `export.py` builds `fasteners/` + `catalog.json`.
  - `workbench/live/` Live simulation runtime: `arduino.py` sketch→Python transpiler, `runtime.py`
    simulated pins/serial/Servo/NeoPixel, MicroPython/CircuitPython/RPi.GPIO/gpiozero fakes;
    `python -m workbench.live <program> --board <json>` speaks JSON lines (see `live/__init__.py`).
  - `workbench/preproc.py` ANSA-style meshing (Gmsh) and decks (CalculiX/Nastran/LS-DYNA).
  - `tests/` unittest files: `test_pinouts`, `test_components`, `test_mechanical`, `test_fasteners`, `test_live`,
    `test_preproc` (`test_calcs` is a script: `python tests/test_calcs.py`).
- `crates/ui-egui/src/mech_*.rs` native panels: `mech_panels.rs` (Panel enum, arrays sized to the
  panel count, UiState), `mech_rail.rs` (left department rail + icons), `mech_live.rs` (Live: board
  LEDs, programs, connections; lit LEDs via `State::colour` hooked in `viewport.rs`
  `resolve_appearance`/`scene_key_for`), `mech_fasteners.rs`, `mech_ecad.rs` + `mech_ecad_model.rs`
  (PCB/schematic), `mech_ecad_sim.rs` (the drawn schematic as a circuit, ratings) + `mech_ecad_sim_ui.rs`
  (its strip, plot and readings; the solver is `crates/circuit`), `mech_studio.rs` (Alias-style surfacing), `mech_systems.rs` (CATIA-style),
  `mech_prep.rs`, `parts_library.rs`, `mechatronics.rs` (bundle paths, Python launcher, rail).
  Adding a panel: Panel variant + every match in `mech_panels.rs`, array sizes, `ALL`, UiState field,
  `panel_runtime/production.rs`, `lib.rs` mod, rail Department + icon, `assets/locales/en.json`
  key `mech.panel.<name>` (keep the file valid JSON).
- `crates/ui-egui/src/agent_chat/` the in-app AI chat (text-only models get pictures as notes).
- `packaging/mechatronics/installer.nsi`, `mechatronics/VERSION`, `MECHATRONICS.md` (user docs).

## Commands (PowerShell, from this folder)
- Compile check: `cargo check --locked -p mstudio`
- Build: `cargo build --release --locked -p mstudio -p mstudio-cli --bins`
  (the full installer: run `build.ps1 -Source <this folder>` from the build kit).
- Python tests: `cd mechatronics/app; python -m unittest tests.test_pinouts tests.test_components tests.test_mechanical tests.test_fasteners tests.test_live tests.test_preproc tests.test_team`
- Build a part to check its geometry: `python -c "..."` to dump `P._parts()['<id>'].script()` to
  JSON, then `target\release\mstudio-cli.exe run part.json --out part.step --quiet`
  (`mstudio-cli commands` lists every command and its parameters).
- Rebuild the library: `python -m workbench.parts.export_tree <dest> --cli <mstudio-cli.exe>`;
  fasteners: `python -m workbench.fasteners.export <dest> --cli <mstudio-cli.exe>`.

## Conventions
- Parts: lower-left board corner at the origin, component side up (+Z); bodies named (pins
  "J2-1 D7", LEDs "LED <label>"); `source` "datasheet"/"standard" only with real numbers, else
  "typical". Keep descriptions plain and factual.
- Windows PowerShell 5.1 reads scripts as ANSI: keep `.ps1`/`.cmd` files ASCII only.
- Keep user-facing text plain English, sentence case, no jargon.
- Work locally; keep answers and diffs short (the owner prefers low token use).
