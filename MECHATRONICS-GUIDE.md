# Mechatronics Studio — project guide and roadmap (for Claude Code)

Read with MECHATRONICS-DEV.md (layout, commands, conventions). This file says **what the product is,
how its parts fit together, what state each part is in, and what to work on next**, in order.

---

## 1. What this is

A desktop CAD + engineering workspace for a mechatronics design engineer, built on Mechatronics Studio
(clean-room Rust parametric CAD). One app covers the work of several tools:

| Area | Inspired by | Where |
|---|---|---|
| Part/assembly CAD | Mechatronics Studio itself | upstream crates |
| Class-A surfacing, surface checks, concept sketching, design reviews | Autodesk Alias | `mech_studio.rs` |
| Knowledge rules, design tables, templates, tubing, composites, DMU | CATIA | `mech_systems.rs` |
| Meshing, mesh quality, connections, load cases, solver decks, morphing | ANSA | `mech_prep.rs`, `workbench/preproc.py`, `team_agent/bridge_prep.py` |
| Schematic, PCB, ERC/DRC, Gerbers, BOM, ECAD–MCAD | Altium / KiCad | `mech_ecad.rs`, `mech_ecad_model.rs`; its circuit simulator: `crates/circuit`, `mech_ecad_sim.rs`, `mech_ecad_sim_ui.rs` |
| Wiring harness | — | Wiring panel, `workbench/harness.py` |
| Parts library (~2,900 parts, real pinouts, board LEDs) | McMaster/Misumi/KiCad libs | `workbench/parts/`, `parts_library.rs` |
| Fasteners (64 families, holes, torque, BOM) | Fusion/SolidWorks Toolbox | `workbench/fasteners/`, `mech_fasteners.rs` |
| Live simulation: powered boards, running firmware, working LEDs | Wokwi / Tinkercad Circuits | `mech_live.rs`, `workbench/live/` |
| AI engineering team (mechanical, electronics, communication, systems, review) | — | `mechatronics/app/mstudio_team/` (core), `team_agent/` (chat panel), `agents/` |

Owner: a mechatronics design engineer (Arduino, ESP32, Pico, 3D printing, CAD) working alone or with
2–3 people. Runs on Windows 11, AMD RX 9070 XT (16 GB), local LLMs through LM Studio (Qwen3.6
35B-A3B with expert weights on the CPU, or gpt-oss-20b), OpenRouter possible. **Git remote: public `github.com/PRiMEGit23/MechatronicsStudio` (branch
`mechatronics-studio`); push after commits, no PRs or CI.**

## 2. How the pieces talk

```
egui app (Rust)                                Python engine (bundled CPython 3.12)
 ├─ department rail (mech_rail.rs)              mechatronics/app/
 ├─ native panels (mech_*.rs) ──control::execute──▶ CAD commands (same as CLI / MCP)
 ├─ engine panels (TSV/JSON) ◀──bridge.py────────── team_agent/bridge*.py  on_<entry>() handlers
 ├─ prompt bar (mech_prompt.rs) ──ACP────────────▶ team_agent/acp_server.py → mstudio_team.core → mstudio_team/llm.py
 LM Studio chat ──MCP (stdio)──▶ mstudio_team/mcp_server.py → mstudio_team.core (same team, same model)
 ├─ agent chat (agent_chat/) ──MCP (gate.rs)──────▶ mstudio MCP server (tool calls into the app)
 └─ Live panel ──spawns──▶ python -m workbench.live <program> --board <json>  (JSON lines in/out)
mstudio-cli.exe: headless kernel; builds every library part from a JSON command script.
```

Key facts:
- **Everything that changes the model is a command** (`mstudio-cli commands` lists them all).
  Native panels call `crate::control::execute(app, cmd, params)`; agents call the same commands.
- **Parts are code**: each part is a `Part` command script (`workbench/parts/build.py`) built to STEP
  at install time by `export_tree.py`. Bodies are named (pins `J2-1 D7`, LEDs `LED PWR`), so the
  app can find pins and LEDs in a placed board by name.
- **Live LEDs never touch the document**: `mech_live::State::colour(body)` is read in
  `viewport.rs::resolve_appearance`, and its generation is hashed into `scene_key_for`.
- User data lives in `~/mstudio-team/` (ecad, systems, studio, live, library caches) and
  `%APPDATA%/MechatronicsStudio/team.toml` (team model settings; old `~/.mstudio-team/config.json` still read).
- Install layout: `<install>/mechatronics/{app, python, library, fasteners}`;
  `mechatronics.rs::bundle_dir()` finds it, `python()` launches the bundled interpreter.

## 3. State of each area (honest)

Legend: ✅ works and tested · 🟡 works, known gaps · 🔴 written, never run on Windows · ⏳ not started

| Area | State | Known gaps |
|---|---|---|
| Build kit / installer | 🟡 | 2026-12-17: full Windows release build of this tree passes (22 min cold) and `cargo clippy -p mstudio -- -D warnings` is clean. 2026-12-26: installer 0.1.0-beta.1 built with makensis; 2026-12-27: it passes the scripted install test in Windows Sandbox (`packaging/mechatronics/clean-machine-test/`); 2026-12-28: 0.1.0-beta.2 (engine start fixed) passes it too; 0.1.0-beta.3 (AI team fixes) published after a hand test, the Sandbox test not run for it. Not yet done: installer via `Build from source folder.cmd`, opening every panel in the GUI. |
| Unit tests (ui-egui, theme) | 🟡 | 2026-12-21, `cargo test -p mstudio-ui-egui --lib` runs to the end: 10,335 passed, 20 failed, 99 ignored; every failure, and how the fork's were settled, in `docs/mechatronics/ui-egui-test-failures.txt` (diff it after each run). `mstudio-theme`: 23/23. `mstudio-ui-kit`: 775 passed, 2 failed (both upstream: `radial::tests::{long_radial_labels_wrap_without_losing_the_action_name, wheel_backgrounds_do_not_cover_previous_wedge_labels}`), 5 ignored (removed pills); its 10 fork failures fixed or settled the same way. ui-egui: all 20 **fail upstream on Windows** (also on the plain Mechatronics Studio base): `navigation::tests::canvas_trace_modifier_wheel_normalises_notches_and_keeps_other_events`, `input_sources::tests::unnamed_pen_mirrors_match_before_recovery_with_integer_touch_coordinates`, `prefs::pen::tests::tap_discovery_keeps_waiting_then_offers_descriptor_choices`, `browser::card_tests::browser_card_shrinks_and_scrolls_without_covering_history`, `dialogs_move::tests::a_moved_bodys_woken_points_show_where_it_is_drawn`, `shell::tests::browser_and_history_cards_block_input_while_their_gaps_and_space_below_browser_do_not`, `save_job::tests::an_agents_save_is_written_on_the_save_worker_and_answered_as_on_the_window_thread`, `sketch_dims::tests::{rectangle_boxes_sit_beside_it_between_the_panels_too, dimension_new_shapes_dimensions_every_size_only_when_on, small_rounded_rectangle_boxes_at_borders_fit_without_overlap, rectangle_boxes_stay_near_their_edges_at_window_borders}`, `sketch3d_frame_ui_tests::create3d_in_the_sketch_panel_menu_opens_a_3d_sketch_with_3d_line_and_no_plane_to_pick`, `sketch_tools::corner_ui_tests::{an_edge_center_rectangle_whose_edge_end_lost_its_curve_to_undo_keeps_its_clicked_direction, a_tangent_arc_or_blend_curve_whose_stored_end_was_undone_starts_over}`, `toolbar::fill_width_tests::toolbar_fills_its_width_from_wide_to_narrow_windows`, `viewport::overlays_tests::{frame_rate_readout_stays_beside_a_right_pane, section_only_status_modal_owners_take_first_escape_across_real_layout_repasses, analysis_status_escape_owner_survives_egui_layout_repasses}`, `viewport::tests::a_move_that_arrives_with_the_release_still_moves_the_box`, `i18n_painted_tests::no_english_is_painted_where_the_language_has_a_translation`. **No fork-caused failures.** They were real bugs fixed (placeholder icons, missing short ribbon names, white on amber, ribbon overflow, raw egui widgets in the engineering panels, missing catalog strings, light theme corners 3/4 as on dark) or tests updated for intended fork changes (a wrapped label counted by rows, as two Archivo rows are one control tall; prompt bar: `h.app.mechatronics.ui.prompt.off = true`; rail: shift by `mech_rail::WIDTH`; removed statistics/updates/pills: `#[ignore = reason]`). Known colour-vision gaps on the dark Graphite theme: protan `figure_conflict` vs `figure_face_top`; deutan `preview_new` vs `sel_face`/`preview_add`. |
| Parts library | ✅ geometry builds (CLI), 🟡 realism | Positions of LEDs/headers on less common boards are "typical"; relay bodies overlap terminals slightly; ring gear teeth ±0.25 m; worm wheel throat is a chamfer; toggle clamps/latches/pumps are blocky envelopes. 2026-12-29: 409 electronic packages (438 3D models) and 287 components in one table, with pads, silkscreen, pins and 3D body from the same numbers; all built with the CLI, 30 looked at. Each rating names its source: 14 part numbers were read against their datasheets (`SHEETS` in `components.py`, with the link); all other ratings and most pin orders are "typical" (general knowledge, not checked), and the part properties, the BOM and its exports say so. |
| Pinouts | ✅ 1,398 parts, tests pass | Generic GPIO names on boards without a maker table (marked typical). |
| Fasteners | 🟡 | 2026-12-20: the five panel materials match the kernel's `material.list` and each inserts (CLI); the BOM counts kernel fasteners and STEP-placed ones (component names matched to `catalog.json`; renamed STEP components are missed; occurrences inside a sub-assembly placed several times count once). Built parts are several bodies, not one solid. Checked in the GUI (run-dev): 2 STEP pan head screws + 1 titanium cap screw counted. |
| Live simulation | 🟡 panel, ✅ runtime | 2026-12-20 end-to-end passes in the GUI (`docs/mechatronics/live-manual-test.md`): Uno/Pi LEDs, D7→relay IN1. Drops land at the origin; new boards need Rescan; parts search not recursive. Power not traced through wiring (all boards powered); library NeoPixel rings/strips not lit; no analog slider; servo angles not driving joints; links are panel-only (not the Wiring harness); Arduino subset (no structs/classes, pointers, `++` in expressions, function macros). |
| PCB / ECAD | 🟡 GUI | 2026-12-29: the library is the 287 components (groups, search, package choice, E-series values, ratings); real silkscreen and slots; Push to 3D places the library's STEP parts (plain boxes when the installed library is older); SPICE netlist export with approximate models: 21 circuits run in ngspice as exported and agree with the simulator within 2 % (`docs/mechatronics/ngspice-comparison.md`), but for the unearthed side of a bridge rectifier, so bridges are labelled "experimental". Model tests pass (pins against pads for every component and package, Gerbers, drills, DRC). The panel was tried in the running app (2026-12-29) on a board with every symbol kind: search, placing, ERC, DRC, the PCB, 37 real parts pushed to 3D and removed again, Check fit, every export and the simulator. 2026-12-31, by hand in the app: a 2-layer board with vias (snapping, undo/redo, delete, reroute, widths, save and reopen, DRC on a deliberate short and a 0.17 mm gap), another package on a routed part (pads, nets, 3D, BOM and Check fit follow, loose tracks are flagged, undo restores all), and an ESP32 + DRV8833 board from ERC to Gerbers, whose layers, 125 holes and outline an independent reader (gerbonara) confirms. **Circuit simulator** ("Simulate" in the schematic): `crates/circuit` solves the operating point and the course over time by modified nodal analysis; tests compare it, and drawn schematics, with hand calculations (divider, RC, LED with resistor, transistor switch, rectifiers). It simulates sources, R, C, L, potentiometers, switches, fuses, diodes, LEDs, zeners, bridges, BJTs, MOSFETs, JFETs and op-amps; it warns on voltage, current, heat, a reversed electrolytic and a blown fuse; everything else (555, regulators, logic, MCUs, relays, optocouplers) is left out and named. Known gaps: approximate models at 27 °C, no junction charge (transistors switch up to 0.3 µs too early), op-amps have no input or output limits but their supply, inductor and thermistor ratings are unknown, fuses do not open, no frequency sweep, not linked to Live's firmware. The old "Tactile 6x6 THT" had its contacts wired wrongly and is corrected, so check boards that use it. ECAD↔MCAD is push/pull, not live: a mounting hole moved in the enclosure does not move the board's, and Check fit does not say that they no longer line up. Part names are not on the silkscreen Gerber. |
| Studio (Alias) | 🔴 GUI | G2 checks use kernel `inspect.continuity`; G3 never benchmarked. |
| Systems (CATIA) | 🔴 GUI | Laminate/tube maths tested standalone. |
| Sim prep (ANSA) | ✅ engine tests, 🔴 GUI | Needs Gmsh + CalculiX installed (listed in README). |
| AI team / prompt bar | 🟡 | 2026-12-22: one core (`mstudio_team`) for the chat panel and LM Studio's chat (MCP server "mechatronics-team", registered by the installer and app start); 20 tests incl. stdio MCP pass; `doctor` passes against LM Studio. Local models lose track on long tool chains; text-only models get views as notes. MCP CAD tools need the rebuilt `mstudio-cli.exe`. 2026-12-25: the bundled Python has the `mcp` package. Answers with numbers and no tool or source are marked "estimate" (`core/estimate.py`, `agent_chat/estimate.rs`); 👎 is saved in `feedback/*.jsonl` (`agent_chat/feedback.rs`). The first-start window (`mech_setup.rs`, Help › Set up the AI team…) runs `mstudio_team.cli doctor --json`. 2026-12-28: `tests/team_eval.py` asks the real model 52 questions with known answers (every role, LOCK, two reviews, two CAD builds, a chat longer than its context; about an hour, `--only` picks cases); read the transcripts too, a pass only checks the main numbers. 2026-12-29: requests run at a fast, normal or deep level (`core/router.py`; the user can name the level in the chat), calculations are planned and run by Python before the answer is written, and `core/verify.py` checks answers and CAD edits in code (at most two fix rounds, then "Not solved"). `tests/team_bench.py` measures 20 tasks: 2,791 s before, 798 s after (fast 237 to 34, normal 748 to 133, deep 1,806 to 631), 20 of 20 right, a plate from request to CAD in 3 to 5 minutes. One run each; the same code scatters by some minutes, and the checks were adjusted on these same tasks, so expect less on new questions. Known gaps: side remarks and risks are not checked (one answer gave the pan axis a gravity load), reviews of a sound design still list needless "major" findings. |
| Agent chat | ✅ fixes in | `control.subscribe` refusal hidden; image refusal → text-only. |

## 4. What to work on next (in order)

Do one item per session. Each has a "done when".

### P0 — Make the current tree real on Windows
1. **Full build + smoke test.** `cargo build --release --locked -p mstudio -p mstudio-cli --bins`.
   Fix every compile error/warning (`cargo clippy -p mstudio -- -D warnings` too).
   Then open each department in the rail once: Parts, Fasteners, Wiring, Circuits, Firmware,
   Simulate, Live, Prep, Studio, Systems, PCB, Motion, Make. Fix any panic/blank panel.
   *Done when:* installer builds via `Build from source folder.cmd`, every panel opens without error.
2. ✅ **Live end-to-end.** Insert Arduino Uno + Relay module 4 channel + Raspberry Pi 4 from Parts,
   open Live, Power on. Check: ON/PWR lit, L blinks (demo), TX flickers, Pi ACT flickers then
   heartbeat-free, Ethernet LEDs with "Network connected". Connect Uno `D7` → relay `IN1`, run a
   sketch toggling D7 → IN1 LED follows. Fix whatever doesn't (likely: body-name matching for
   inserted components, `component.list` fields, viewport refresh).
   *Done when:* that scenario works and is written up as a manual test in `docs/mechatronics/`.
3. ✅ **Fasteners material names.** Query the kernel's accepted material names (`parts.insert` errors
   or a materials command) and fix `MATERIALS` in `mech_fasteners.rs`. Count STEP-placed fasteners
   in the BOM (component names from `catalog.json`).

### P1 — The three engineering hurdles (agreed order)
4. **Semantic selectors (topological naming).** Probe showed persistent naming survives parameter
   changes, but features anchored by absolute coordinates don't follow design intent. Add selectors
   like "hole on the top face 10 mm from the left edge", "face normal +Z farthest" resolved at
   rebuild time, used by agents and the fastener/hole tools. *Done when:* doubling a box length keeps
   a hole at its relative position and its fillet/fastener attached.
5. **Live ECAD–MCAD sync.** One project tree: moving a mounting hole or connector cutout in the
   enclosure updates the PCB outline/holes (and back) without manual export/import. Start with
   board outline + mounting holes + connector positions between `mech_ecad` and the 3D board body.
   *Done when:* moving an enclosure hole moves the PCB hole within one second, and DRC re-runs.
6. **Class-A benchmark.** Build a test surface set; measure G2/G3 deviation with the kernel checks
   in Studio. Only if G3 fails meaningfully, plan a NURBS layer. *Done when:* a report with numbers.

### P2 — Make Live a real "working model on the shelf"
7. Power through wiring: a board is powered only if its VCC/GND reach a supply (USB, battery,
   bench supply part). Brown-out if the supply's current is exceeded.
8. NeoPixel rings/strips from the library light from `strip` events; MAX7219 driven by `LedControl`.
9. Servos/steppers drive motion joints (servo angle → joint rotation; stepper steps → joint).
10. Analog inputs: per-pin slider; sensor modules with values (pot, LDR, HC-SR04 distance from the
    model's geometry raycast, DHT temperature).
11. Links from the Wiring harness (use its wire list instead of the panel's own list).
12. Wider Arduino subset: structs, simple classes, `++` in expressions, function-like macros;
    common libraries (LiquidCrystal_I2C text on the LCD body, Adafruit_SSD1306 drawing on the OLED body).

### P3 — Library and UX polish
13. OpenRouter/API keys in a settings page (provider, key, model list), not just config.json.
14. Exact LED/header positions for the 30 most-used boards from maker drawings (mark "datasheet").
15. Fasteners as single solids; relay/terminal overlap; better ring-gear profile; worm-wheel throat.
16. `tests/test_calcs.py` as a real unittest so `unittest discover` passes.
17. Orange Pi 6 and any 2026 boards missing (check maker pages for exact sizes first).

## 5. How to work here (token-light)
- Before editing, read only the files the task names; use `rg` to find symbols.
- After a Rust change: `cargo check --locked -p mstudio`. After Python: the five test files.
- For a part change, build that one part with the CLI and look at it before committing.
- Commit per finished item: `git commit -m "<area>: <what changed>"`. Update section 3 of this file
  when an area's state changes, and tick the item in section 4.
- Ask the owner before: changing default UX, deleting parts, or anything touching the installer layout.
