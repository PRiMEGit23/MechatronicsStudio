# Night log

## Morning report (2026-12-25)

**Done:** all nine work items of the queue: rename d to g, README and docs, name check, old file test, first-start move test, MCP bridge, team MCP server, code health, installer. Everything is committed and pushed.

**Failed:** nothing was given up. One gap in the installer: the AI team server cannot start from an installed copy (first point under "Needs your decision").

**Installer:** `C:\Users\Admin\mstudio-overnight\Mechatronics-Studio-Setup-1.0.0.exe` (360 MB, also in `target\`). Checked by unpacking it, reading its script and running its command-line programs and Python parts from the unpacked copy. It was **not** installed on this PC, because it would replace the 1.0.0 you use.

- Folder `%LOCALAPPDATA%\Programs\MechatronicsStudio`; Start menu, uninstall entry and `mstudio://` links all say Mechatronics Studio.
- `.mstudio*` and the old extensions list the app under "Open with". Opening on double-click stays a tick box, off by default, as before.

**Name check:** the text of the tree holds the old name only in `legacy_import`, `THIRD_PARTY_LICENSES.md`, this log, copyright lines (4 files), 2 example scripts' copyright lines and the 3 frozen seeds. In the installer only `LICENSE-MIT` and the programs have it; in the programs it is licence text, the old-file import and the seeds.

**Tests** (full check, then reruns of what was fixed): 25,406 passed, 36 failed, 160 ignored in 95 test programs. 22 of the failures were known; the other 14 are fixed and pass on rerun. 49 Python engine tests pass; clippy has no warnings in our crates. The known ones are upstream failures on Windows, geometry tests that also fail on the original code, and tests that need `python3`.

### Needs your decision

1. **`mcp` package in the installer.** The bundled Python does not have it, so the team server does not start from an installed copy and LM Studio is not set up. Adding it means a download from PyPI into the bundled Python, its licences in the list, and packing again.
2. **Git history (step 4):** fresh repository or rewritten history. Nothing was touched, including the tag `solidcraft-base` and the folder `C:\Users\Admin\MechatronicsStudio-base`.
3. **15 old sample designs** still hold the old name inside the compressed files. They also test the import of old files.
4. **Upstream artwork.** `LICENSE-BRAND` is a branding licence: personal builds and forks are fine; giving a changed build to others under the old name, logo or icon, or reusing that art, needs written permission. Some upstream art is still in the tree.
5. **Shader names for plugin authors** (`sc_encode`, `sc_backdrop`, `sc_clamp`, `sc_repeat`, `sc_state*`) were kept; renaming them breaks existing plugins.

### Next steps for you

1. Save your work and close the app, then run the installer above. The first start moves the old settings and `~/sc-eng-team` to the new names. This is tested on a made-up profile only, so first copy these three folders somewhere safe (all exist on this PC): `%APPDATA%\SolidCraft`, `~\sc-eng-team`, `~\.sc-eng-team`.
2. Run `& "$env:LOCALAPPDATA\Programs\MechatronicsStudio\mstudio-mcp.exe" --setup`, then the same with `--doctor`. Claude Code still has a broken `solidcraft` entry that points at a program that is gone; if `--doctor` still shows it, remove it with `claude mcp remove solidcraft`.
3. Open each department once (P0 item 1 in the guide). This was not done.
4. Optional: delete the empty folder `solidcore\fixtures\solidcraft`.

### Good to know

- `packaging/macos` scripts no longer work without the deleted icon.
- `cargo xtask lists` fails because the fork's panel lists are in panel order, not sorted.
- The full release build took 1 h 56 min with 2 jobs.

## Log

Builds use 2 jobs (`CARGO_BUILD_JOBS=2`). Each task: build + tests green, commit, push, then a line here.

| # | Task | Status | Commit | Notes |
|---|---|---|---|---|
| 1b | Rename b: exe and release names | done (before the night) | c079f969 | |
| 1c | Rename c: env vars, registry, data folders + first-start move | done (before the night) | 9ddd2bac | |
| 1d | Rename d: link scheme, file extensions, format ids | done | 8bfae323 | 31,955 Rust lib tests pass, 36 known failures, no new ones; 49 Python tests pass |
| 1e | Rename e: MCP names, plugin keys, skills, Python package | done | df39b7b3 | About 31,950 Rust library tests pass, no new failures; 49 Python engine tests and 6 package tests pass (3 skipped); four geometry integration tests fail, and fail the same way on the original code (see below) |
| 1f, 2 | Rename f: docs, translations, branding, licences, README | done | 3d4dcc5f | Full check: 37 failures came from the rename, all fixed and rerun. Last run: clippy clean, 15,398 tests pass in the engine, doc, CLI and xtask suites; the 10 failures were known or need `python3`, which this PC does not have |
| 1g | Rename g: team folders, launchers, `SC_TEAM_*`, GPU labels | done | c4565424 | Full check over 1g to 7: 95 test programs, 25,406 passed, 36 failed: 22 known, 14 fixed and rerun (4 from the new work, 10 in the ui-egui `tests/` suite, which this fork had never run: rail and prompt bar) |
| 4 | Old file test | done | 6ad64ff2 | All five old design extensions, drawing, template and old format ids open, save under the new names, open again. Samples are real files made with the installed old CLI |
| 5 | First-start move test | done | 6ad64ff2 | On a made-up profile and its own registry key: folders, team settings, registry; old ones go only after count and size checks. Not yet run on the real profile: it runs at the first start of the new app |
| 6 | MCP bridge | done | 62e34ae0 | One bridge serves across app restarts on other ports; `--doctor` and safe setup tested |
| 7 | Team MCP server | done | c4565424 | 20 tests with a mocked LLM pass; new `mstudio-team` launcher, `mstudio-team doctor` runs (LM Studio was not running) |
| 8 | Code health | done | 62e34ae0 | `cargo clippy --workspace`: no warnings in our crates (one in vendored egui); `cargo fmt` clean |
| 3 | Final name check | done | this commit | See the morning report. 3,758 STEP files of the parts and fastener libraries had the old name in their header; built again with the new program, identical apart from the name |
| 9 | Windows installer | done, one gap | this commit | `Mechatronics-Studio-Setup-1.0.0.exe`; packed from `target/installer-stage`, a real copy without tests and Python caches (`target/mechatronics-stage/mechatronics/app` is a link to the source, so the first try shipped old caches). The `mcp` package is missing in the bundled Python: NEEDS REVIEW |

## Decisions

- Extensions: `.mstudio-drawing` is not possible (browser file pickers refuse `-`), so `.mstudiopart`, `.mstudioasm`, `.mstudiodwg`, `.mstudiodwgt`.
- Option B (owner): `crates/format` has an empty hook; the old-name table lives only in `crates/io/src/legacy_import/`.
- Phase g, unclear `sc_` names (owner): rename only user-visible uses (settings keys, config files, log/error text, shipped asset file names, crash reports); internal shader/render identifiers stay ("internal, kept").

- Frozen hash seeds (owner): values kept, commented in the code, allow-listed in the final name check (`crates/doc/src/lineage.rs`, `crates/engine/src/plugin.rs`).
- macOS icon (owner): `assets/icons/app/macos/` deleted; it held the only macOS file with the old name (`Assets.car`). The other macOS packaging files do not carry the old name and stay, but `packaging/macos/package.sh` and `mas.sh` no longer work without the icon.
- `xtask` checks adapted to this fork (owner): the skills point at `.github/workflows-upstream`, the `.claude/skills` link is back, and `ui-containers` allows three named fork files (`FORK_HOSTS`).

## To do, found along the way

- Phase d: `.sc-` in translated strings (da, fi, nb, nl, sv, `pending/da-interface-catch-up.json`) missed by the extension sweep.
- Phase d: `mstudio-cli`'s and the docs' `.scd` temp names: check they are not a design extension.
- Phase g: GPU labels (`sc_glass_*`, `sc_trans_*`, `sc_canvas_*`): wgpu can quote them in errors, so check whether they reach the log or a crash report before marking "internal, kept".
- Phase g: `sc_encode`, `sc_backdrop`, `sc_clamp`, `sc_repeat`, `sc_state*` are names plugin authors use in their shaders. Kept (renaming breaks existing plugins). NEEDS REVIEW.
- Phase g, clear old names: `sc-eng-team` / `sc-eng-studio` / `sc-eng-workbench-mcp` (scripts, pyproject, `~/sc-eng-team`), `sc-plugin`, `sc-agent`, `SC_TEAM`.
- Phase e: `python/` tests need `cargo xtask python` first (generated bindings); pytest is not installed here.
- Hash seeds stay frozen: `solidcraft-mesh-reconstruction-v6`, `solidcraft-mesh-untessellate-v1` (`crates/doc/src/lineage.rs`) and `solidcraft-plugin-approval-v1` (`crates/engine/src/plugin.rs`). Renaming the first two would break face references in saved designs. Settled by the owner: kept.

## Found in phase e

- The integration tests (`tests/` folders of the CLI, engine, io, UI text and exchange crates) had not been run during phases a to d. The check now runs them. They showed setup tests still expecting the old server names (fixed; the setup itself was right).
- Tool names in the chat panel would have shown as "Mstudio solid fillet" (`agent_label.rs` still stripped the old prefix). Fixed.
- Phase c bug: policies were moved to `Software\Policies\MechatronicsStudio` but read from `Software\Policies\Mechatronics Studio`. Fixed in phase f.
- Phase c bug: plugin storage still used the old `%APPDATA%` folder. Fixed in phase f.
- Team folders move to `~/mstudio-team` and `~/.mstudio-team`, not `~/MechatronicsStudio`: that is this source folder on the owner's PC.
- `python/tests` were run through a small stand-in for pytest, which is not installed; nothing was downloaded.

## Bugs the rename would have caused, fixed in phase d

- Preferences and panel layouts would have been reset (`solidcraft.prefs` and the panel ids inside it).
- Old container designs opened as "saved by a newer version", without their point clouds.
- Relink, New from design, Replace sketch and drawing-template pickers, the parts library and crash recovery ignored old extensions.
- Sheet rule files, DXF export profiles and signed provenance of earlier releases were refused.

## Disk space (2026-12-24)

- The target folder filled the disk during the phase e test run, so that run counted for nothing.
- `.cargo/config.toml` now sets line tables only and no incremental cache for dev builds. `CARGO_INCREMENTAL=1` turns the cache back on for daytime work.
- `target` was cleaned (99 GB freed). `target/mechatronics-stage` was kept, since `run-dev.cmd` uses it. The release program has to be built again before `run-dev.cmd` works; it was already missing before this clean.
- The check scripts now look at free space before every build: under 30 GB they clean, and if it is still low they stop and write it here. After each phase commit the changed crates are cleaned, or everything when `target` is over 40 GB.
- At about 11:36 the overnight scripts in the temp folder and the base worktree's `target` were deleted by a manual disk cleanup (owner). The scripts were rebuilt from the session transcript and now live in `C:\Users\Admin\mstudio-overnight`, the folder for all working files from now on. The project and backups were not affected.

## Found in phase f

- Real bugs, all from the rename, fixed: drawing PDF export was refused (a space in the PDF's Info keys); old recovery lock files were never cleaned up on Windows; the "app is not running" message named a command that does not exist; on Linux the app listed itself as a slicer.
- Throwaway test keys and signatures (GnuPG, minisign) were made again under the new name; the drawing symbols font carried the old name inside the file and was rewritten.
- `cargo xtask lists` still fails for a reason of the fork, not the rename: arrays in `mech_panels.rs` and `mech_rail.rs` are in panel order, not sorted.
- Slip: a cleanup command meant for the working folder ran in `C:\Users\Admin` and tried to delete a folder named `gh` there. The home folder's change time shows nothing was removed; the one stray file written there was deleted.

## Found in phase g and the final name check

- `sc_` names, internal, kept: shader entry points and plugin-author names (`sc_encode`, `sc_backdrop`, `sc_clamp`, `sc_repeat`, `sc_state*`, `sc_vertex`, `sc_fragment`, `sc_tint_main`, `sc_loop_budget`, `sc_frame*`, `sc_regions`, `sc_tints`, `sc_scene*`, `sc_panel`), egui widget ids (`sc_dim_*`, `sc_prefs*`, `sc_space_mouse_*`, `sc_pen_*`, `sc_agent_config`, `sc_preferences_panel_layout`), test folder names. GPU labels and texture names can reach logs and crash reports, so those were renamed.
- `mechatronics/app/plugin/mechatronics.zip` (shipped) had the old name in one error message inside the compiled plugin. No wasm compiler here, so it was replaced by text of the same length ("a Studio app command failed"). A rebuild from `plugin.c` will say "a Mechatronics Studio command failed".
- Text search of the tree finds the old name only in `legacy_import`, `THIRD_PARTY_LICENSES.md`, this log, copyright and attribution lines (`LICENSE-MIT`, `tests/ssi-corpus/LICENSE-MIT`, `solidcore/ATTRIBUTION.md` twice, two example scripts) and the three frozen seeds.
- Inside compressed design files the search tool can't see: 15 of upstream's sample and test designs still hold old format ids or names (SELENE demo models with "SolidCraft side badge" parts, engine and io test fixtures, two action-matrix designs, one in `docs/screenshots`). They are genuine old files that also test the import, so they were left. NEEDS REVIEW.

## Geometry tests that already failed before the rename

Run on the original SolidCraft 0.59.0 code on this PC: same tests, same messages.

- `unit::boolean_regression_tests::crossed_hollow_twisted_vanes_join`
- `unit::boolean_regression_tests::two_sided_revolve_cut_tangent_to_a_bore_matches_the_other_order`
- `unit::loft_sheet_tests::a_loft_between_sections_sharing_an_edge_on_their_planes_common_line_is_a_wedge`
- `naming_corpus` (design `regressions/fuzz_seed_158_shell`)
