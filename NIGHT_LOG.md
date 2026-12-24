# Night log

Morning report goes here at the end of the run.

## Log

Builds use 2 jobs (`CARGO_BUILD_JOBS=2`). Each task: build + tests green, commit, push, then a line here.

| # | Task | Status | Commit | Notes |
|---|---|---|---|---|
| 1b | Rename b: exe and release names | done (before the night) | c079f969 | |
| 1c | Rename c: env vars, registry, data folders + first-start move | done (before the night) | 9ddd2bac | |

## Decisions

- Extensions: `.mstudio-drawing` is not possible (browser file pickers refuse `-`), so `.mstudiopart`, `.mstudioasm`, `.mstudiodwg`, `.mstudiodwgt`.
- Option B (owner): `crates/format` has an empty hook; the old-name table lives only in `crates/io/src/legacy_import/`.
- Phase g, unclear `sc_` names (owner): rename only user-visible uses (settings keys, config files, log/error text, shipped asset file names, crash reports); internal shader/render identifiers stay ("internal, kept").

## To do, found along the way

- Phase d: `.sc-` in translated strings (da, fi, nb, nl, sv, `pending/da-interface-catch-up.json`) missed by the extension sweep.
- Phase d: `mstudio-cli`'s and the docs' `.scd` temp names: check they are not a design extension.
- Phase g: GPU labels (`sc_glass_*`, `sc_trans_*`, `sc_canvas_*`): wgpu can quote them in errors, so check whether they reach the log or a crash report before marking "internal, kept".
- Phase g: `sc_encode`, `sc_backdrop`, `sc_clamp`, `sc_repeat`, `sc_state*` are names plugin authors use in their shaders. Kept (renaming breaks existing plugins). NEEDS REVIEW.
- Phase g, clear old names: `sc-eng-team` / `sc-eng-studio` / `sc-eng-workbench-mcp` (scripts, pyproject, `~/sc-eng-team`), `sc-plugin`, `sc-agent`, `SC_TEAM`.
- Phase e: `python/` tests need `cargo xtask python` first (generated bindings); pytest is not installed here.
- Hash seeds stay frozen: `solidcraft-mesh-reconstruction-v6`, `solidcraft-mesh-untessellate-v1` (`crates/doc/src/lineage.rs`) and `solidcraft-plugin-approval-v1` (`crates/engine/src/plugin.rs`). Renaming the first two would break face references in saved designs. They are old names outside `legacy_import`. NEEDS REVIEW.

## Bugs the rename would have caused, fixed in phase d

- Preferences and panel layouts would have been reset (`solidcraft.prefs` and the panel ids inside it).
- Old container designs opened as "saved by a newer version", without their point clouds.
- Relink, New from design, Replace sketch and drawing-template pickers, the parts library and crash recovery ignored old extensions.
- Sheet rule files, DXF export profiles and signed provenance of earlier releases were refused.
