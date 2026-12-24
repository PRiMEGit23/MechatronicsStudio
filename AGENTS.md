# Mechatronics Studio: instructions for agents

Mechatronics Studio: clean-room Rust parametric CAD (sketch solver, timeline, B-rep, egui). Hard rules and skill router. Humans: CONTRIBUTING.md.

## Start here
Work: ROADMAP.md, CONTRIBUTING.md ("Where help is wanted most"), `help wanted`, `good first issue`, `needs-triage`. Architecture: `docs/architecture.md`.

## Hard rules (what enforces each)
- Platform integrations need maintainer approval: `.agents/skills/mstudio-packaging/SKILL.md`.
- Never copy other products' code, icons, text or templates; never drive or take data from commercial CAD. `.agents/skills/mstudio-ground-rules/SKILL.md`.
- No GPL/LGPL/AGPL code, not even reading it (OpenCASCADE, FreeCAD, SolveSpace, CadQuery, LibreCAD, QCAD): `cargo xtask licences --check`.
- Original/openly licensed assets only, with THIRD_PARTY_LICENSES.md rows; read `assets/AGENTS.md` before icon work: `cargo xtask assets`, `cargo xtask icons`.
- Never crash: no unwrap/expect/panic/unsafe outside tests; errors use `Result`; input is hostile: clippy `-D warnings`, `hostile_params_never_panic`.
- Model decisions (operations, bodies, face/edge picks and names, depths, nearness) use exact geometry; meshes only for display, export, previews, mesh bodies (`xtask/mesh-decisions/` only shrinks): `cargo xtask mesh-decisions`.
- Everything is a command; programmatic calls never open dialogs: `.agents/skills/mstudio-commands/SKILL.md`.
- All geometry maths goes in `solidcore/`, from every crate; feature crates keep only choices: `.agents/skills/mstudio-layers/SKILL.md`.
- Only `crates/kernel` uses truck; solidcore only via the adapter, except `cad-values`, `cad-mesh` and its open maths crates: `cargo xtask layers`/`app-geometry`, `solidcore/docs/layers.md`.
- One outer UI container, one camera path (`navigation::handle`), colours from theme tokens: `cargo xtask ui-containers`.
- Rust-only app code; builds for wasm: `cargo xtask wasm`, `cargo xtask web-offline-test`.
- Name: Mechatronics Studio; old name: `docs/compatibility.md`.
- Sort message catalogs, `mod` lines and languages: `cargo xtask lists`. No generated-file edits (`docs/features.md`, `THIRD-PARTY-LICENSES.txt`).
- One new file per design-format change in `crates/doc/src/format/pending/`: `scripts/test-format-pending.sh`.
- Commands need I/O schemas (soon required; `crates/engine/src/schema/unconverted.txt` only shrinks): `.agents/skills/mstudio-commands/SKILL.md`.
- New UI strings go in `assets/locales/pending/<slug>.json`, ATTRIBUTION rows in `attribution/pending/<slug>.md`: `cargo xtask lists`.
- UX defaults change only after a maintainer talk (legacy value, tool options, `Changes a default:`); "fixes" check settings: `.agents/skills/mstudio-repro-first/SKILL.md`.
- Regression tests in existing area files, never per-bug files (#3226).
- Check open PRs, claim by draft (lowest number wins), one topic, English, newcomer-readable title, own screenshots for visible UI/model changes: `.agents/skills/mstudio-contributing/SKILL.md`.
- Before pushing: `cargo xtask ci`, which runs what your change needs. `cargo xtask skills` checks router and both skill folders.

## Skills: read the one for your task
Dev: `.agents/skills/` (`.claude/skills` symlink; Windows: Developer Mode, `git config core.symlinks true`). MCP: `skills/`.

| Skill | When |
|---|---|
| `.agents/skills/mstudio-contributing/SKILL.md` | a feature, a fork, a claim, every PR's rules |
| `.agents/skills/mstudio-file-pr/SKILL.md` | opening a PR |
| `.agents/skills/mstudio-babysit-pr/SKILL.md` | after a push: CI, review |
| `.agents/skills/mstudio-full-stop/SKILL.md` | a change end to end |
| `.agents/skills/mstudio-takeover/SKILL.md` | finishing someone else's PR |
| `.agents/skills/mstudio-modernize/SKILL.md` | an old PR |
| `.agents/skills/mstudio-ground-rules/SKILL.md` | licences, assets, the name |
| `.agents/skills/mstudio-crash-safety/SKILL.md` | non-test Rust, crashes |
| `.agents/skills/mstudio-commands/SKILL.md` | a command, a crate boundary |
| `.agents/skills/mstudio-layers/SKILL.md` | Mechatronics Studio or solidcore |
| `.agents/skills/mstudio-kernel-rules/SKILL.md` | geometry, test expectations |
| `.agents/skills/mstudio-ui/SKILL.md` | a dialog, panel, camera, icon, colour |
| `.agents/skills/mstudio-shared-controls/SKILL.md` | selection, keys, tool options |
| `.agents/skills/mstudio-repro-first/SKILL.md` | behaviour, OS, graphics, updater |
| `skills/mstudio-sheetmetal/SKILL.md` | sheet metal |
| `.agents/skills/mstudio-ui-text/SKILL.md` | labels, messages, translations |
| `.agents/skills/mstudio-file-formats/SKILL.md` | design saving, import, export |
| `.agents/skills/mstudio-preferences/SKILL.md` | a changed default, a new option |
| `.agents/skills/mstudio-tests/SKILL.md` | writing or running tests |
| `.agents/skills/mstudio-performance/SKILL.md` | slow work, the window thread, wasm |
| `.agents/skills/mstudio-packaging/SKILL.md` | releases, installers, packages |
| `.agents/skills/mstudio-agent-tools/SKILL.md` | running the app, MCP |
| `skills/mstudio-modeling/SKILL.md` | building a part over MCP |
| `skills/mstudio-editing/SKILL.md` | changing an existing design |
| `skills/mstudio-plugins/SKILL.md` | plugins |
| `skills/mstudio-reporting/SKILL.md` | a bug report |
| `skills/mstudio-checking/SKILL.md` | checking, porting, designs in git |
| `skills/mstudio-mechanisms/SKILL.md` | assemblies, joints, motion |
