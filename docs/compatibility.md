# Compatibility with earlier names

The product had other names before Mechatronics Studio. Everything that still knows them is in one
place, `crates/io/src/legacy_import/`: the names themselves (`names.rs`), the first-start move of
settings, folders and registry keys (`mod.rs`, `dir.rs`), and the test designs. No other file may
contain an old name, apart from the credits in `THIRD_PARTY_LICENSES.md` and a few frozen hash
seeds that must not change (`crates/doc/src/lineage.rs`, `crates/engine/src/plugin.rs`).

## 1. Design files

New designs are saved as `.mstudio` (`.mstudiopart`, `.mstudioasm`, `.mstudiodwg`, `.mstudiodwgt`
for the linked kinds) with `mstudio/N` format tags. Files with an older extension open everywhere a
design opens: `is_design_ext`, `current_extension` and `with_old_exts` in `crates/io` know both.

Opening an older file and pressing **Save** writes that same file: nothing is renamed behind the
user's back. **Save As**, and every new design, autosave and crash report, uses the new extension.
Recent-files entries, autosaves and crash reports from earlier releases are still found.

## 2. Old files open by contents

The loader looks at a file's contents (the ZIP signature of a container, else JSON), not at its
extension. Old format tags are translated as they are read: `mstudio_format::legacy` is an empty
hook that `mstudio_io::legacy_import::install` fills, and every reader of a stored tag goes through
`current_tag`. A file is re-tagged when it is saved.

## 3. Environment variables, folders and registry keys

Every runtime variable is read as `MSTUDIO_<NAME>` only, through `mstudio_geom::env`; there is no
fallback to an old prefix.

| | Linux | macOS | Windows |
|---|---|---|---|
| Preferences, graphics settings | `~/.local/share/mechatronics-studio` | `~/Library/Application Support/MechatronicsStudio` | `%APPDATA%\MechatronicsStudio\data` |
| Recovery (autosave) | `…/mechatronics-studio/recovery` | `…/MechatronicsStudio/recovery` | `%LOCALAPPDATA%\MechatronicsStudio\recovery` |

The first start moves the folders and registry keys of earlier releases. An old folder is deleted
only after the copy has the same files with the same sizes.

## 4. CLI and MCP

The CLI is `mstudio-cli`. AI clients run the `mstudio-mcp` bridge under the server name
`mechatronics-studio`; client setup replaces entries earlier releases wrote.

## Package IDs

| Package | Decision | Why |
|---|---|---|
| Flatpak app ID / Linux desktop ID | changed in 0.42 from `ai.storyteller.mstudio` to `io.tangencylabs.mstudio` | The project's own reverse-DNS domain. The `.desktop`, metainfo and MIME file names, the icon name, and the Wayland `app_id` / X11 class follow it. Existing installs are moved over; see [Linux app ID](#linux-app-id). |
| macOS bundle ID | changed to `ai.storyteller.mstudio`, then to `io.tangencylabs.mstudio`; the CLI's signing identifier is `io.tangencylabs.mstudio.cli` (was `ai.storyteller.mstudio-cli`) | No updater depends on it; the app is drag-installed and replaces the old `MStudio.app`. Settings live in folders named after the product, not the bundle ID, so they stay. macOS ties privacy permissions (such as access to Documents or Downloads) to the bundle ID, so it asks for them once more after the update. |
| MSI `UpgradeCode` | **kept** (also through the `io.tangencylabs` move; the Windows build sets no AppUserModelID and its ProgIDs `MStudio.Design` / `MStudio.Model` don't carry the app ID, so nothing there changes) | So the new MSI upgrades the old install in place. Product name is Mechatronics Studio; the default folder becomes `Program Files\Mechatronics Studio` (the major upgrade removes the old folder). A custom install folder isn't remembered across this one upgrade. |

## Linux app ID

Releases before the move to Tangency Labs used `ai.storyteller.mstudio`; releases since use `io.tangencylabs.mstudio` everywhere (Flatpak,
deb, rpm, AppImage, Snap, FreeBSD, Nix, and the macOS bundle). The settings and autosave folders
(`mstudio` / `Mechatronics Studio`) are named after the product, not the app ID, so outside the Flatpak
sandbox they don't move. The shims cover the earlier ID:

| Shim | Where | What it does |
|---|---|---|
| End-of-life rebase in the Flatpak repository | `packaging/flatpak-site.sh` | Each release's Pages deploy keeps the old `app/ai.storyteller.mstudio/<arch>/stable` ref (mirrored from the previous deploy) and marks each with `flatpak build-commit-from --end-of-life-rebase=<old id>=io.tangencylabs.mstudio` (once the repository has the new ref). `flatpak update` then says the old app is end-of-life and offers to replace it with the new one; accepting installs `io.tangencylabs.mstudio`, uninstalls the old app, and Flatpak moves `~/.var/app/<old id>` to the new id's folder (leaving a symlink at the old path) on the first launch, so settings and autosaves come along unchanged. |
| AppStream `<replaces>` / `<provides>` | `assets/platforms/linux/io.tangencylabs.mstudio.metainfo.xml.in` | Software centres treat the new id as the successor of `ai.storyteller.mstudio` and of its `.desktop` ids. |
| `X-Flatpak-RenamedFrom` | `assets/platforms/linux/io.tangencylabs.mstudio.desktop` (both old `.desktop` ids) | Desktops that honour it (GNOME Shell) keep favourites and pinned launchers pointing at the renamed entry. |
| Read-only access to the old Flatpak data folders | `--filesystem=~/.var/app/ai.storyteller.mstudio:ro` in `packaging/linux/flatpak/io.tangencylabs.mstudio.bundle.yml`; `mstudio_io::legacy_flatpak_paths` (`PREVIOUS_APP_IDS`, newest first), used by `adopt_legacy_settings` and `recovery::default_dir` | When the new app was installed next to an old one (for example from a `.flatpak` bundle, which has no update feed) instead of through the rebase, its first launch copies settings and autosaves from the newest old app's folder that exists, as in section 3. The old folders are not changed. |
| Old AppImage menu entries | `packaging/linux/AppRun` | An AppImage's first run removes the `ai.storyteller.mstudio.desktop` entry and icons that an earlier AppImage installed in `~/.local/share` (only entries it wrote itself), so the menu doesn't show the app twice. Test: `packaging/tests/apprun_test.py`. |

deb and rpm need no shim: the package (`mstudio`) is unchanged, and an upgrade removes the old
`/usr/share/applications/ai.storyteller.*.desktop`, metainfo, MIME and icon files
because the new version doesn't ship them; the post-install script refreshes the desktop, MIME
and icon caches, so no stale menu entry is left. The Snap is unaffected apart from its
`common-id`: snapd names its menu entry after the snap.

Flatpak installed from a downloaded `.flatpak` bundle (no update feed): install the new bundle,
launch it once (settings and autosaves are copied), then
`flatpak uninstall --user ai.storyteller.mstudio`.

**Removal:** keep the end-of-life refs in the Flatpak repository for at least six months after
the release that moved to `io.tangencylabs.mstudio` and at least two minor releases; removing
them strands any install that hasn't run `flatpak update` since. The read-only filesystem grants
and `legacy_flatpak_paths` can go at the same time. `<replaces>`, `<provides>` and `X-Flatpak-RenamedFrom` are harmless and can stay.
Tests: `flatpak_twins_map_our_sandbox_data_to_the_old_app_ids`,
`first_launch_adopts_the_previous_release_settings`.

## Flatpak remotes added from the former website address

The feed has moved twice: from the old address, then from `bherbruck.github.io/mstudio`
when the project moved to `docs.mstudio.invalid` (#1920). A remote added from either address no
longer finds updates. Point it at the current one:
`flatpak remote-modify --user --url=https://docs.mstudio.invalid/flatpak/repo/ mstudio`
(use your remote's name), then `flatpak update --user`.

## Split pieces in designs saved before format 14

Builds before format 14 named the pieces a cut splits a body into in the old kernel's shell
order, and the design's later features name the piece they work on by that name (`Body1`,
`Body1 (1)`). SMLib orders pieces otherwise. Such a feature (`shell_piece_order` in the file)
names its pieces so its later features find them: each name goes to the piece the points those
features picked lie on. A name no later feature uses keeps SMLib's order. Designs saved since
format 14 name pieces after their faces and are not affected.

## Edge references after the kernel swap

Designs saved before the SMLib kernel replay their timeline on the new kernel. A face, edge or
vertex reference that no longer finds what it named is reported on its feature ("no longer
exists as it was picked; reselect it"). It is never picked again silently. The new kernel names
some faces differently. A fillet or chamfer edge reference is found at its saved pick point in
two such cases, and only where that point decides exactly one edge:

- One of the edge's two faces is gone, but its feature still made faces of the body (renamed,
  not removed). The edge is the one of the remaining face that the pick lies on, clear of its
  ends (#14959).
- A face is named after the faces around it (`F44:top#[F43:side:l7]`) and that neighbour list
  changed (the face still has one, a different one), so the name finds that face only by its
  stem or finds several faces. For example,
  joining one extrude over another's footprint names the walls it joins differently, and it can
  leave two faces of that stem. The candidates are the edges between faces answering to the
  name's two faces, at least one of them by a neighbour list that is not its own. The edge is
  the one candidate whose exact curve passes through the saved point, within the pick tolerance.
  If no candidate passes through the point, or several do, the reference asks to be picked again.
  A named face that was split into pieces is not renamed: an edge that split with it still asks.

Tests: `a_join_that_makes_the_body_bigger_leaves_round_walls_it_never_touched_alone`,
`a_chamfer_saved_under_a_top_faces_old_neighbours_is_found_at_its_pick`,
`a_chamfer_whose_old_name_and_pick_fit_two_edges_asks_again` (`crates/engine/tests/unit/face_name_tests.rs`).

Numbered round faces (#16602): 0.30.1 split a cylinder's or cone's round side into numbered pieces
(`F1:side#2`) and built a round tool's wall in several pieces (`F4:bore:side:1`, now
`F4:bore:side:0`), so a thread saved then names a face that is whole now. A cosmetic or modelled
thread finds the whole face when it is the only face of that stem, is a cylinder or cone, and the
saved pick lies on it (exact geometry, not the mesh). A pick off the face, or a stem that still has
several faces, asks to be picked again. The recovery applies to threads only: any other feature
(a projection, a shell, a hole, a plane) saved under such a piece would take in material the old
piece never covered, so it asks to be picked again, as does a flat numbered face unless its original
construction feature made it. Tests:
`a_thread_saved_under_a_numbered_side_piece_of_a_cylinder_is_found_at_its_pick`,
`a_modelled_thread_saved_under_a_numbered_bore_wall_is_found_at_its_pick`,
`a_shell_saved_under_a_numbered_side_piece_of_a_cylinder_still_asks_to_reselect`
(`crates/engine/tests/unit/face_name_tests.rs`).

Numbered pieces (#16535): 0.30.1 split a round face into numbered pieces (`F302:side#1`), and a
design saved then can still name a fillet or chamfer edge that way, though the kernel now builds
the face whole. The edge is found when the name without its piece numbers names exactly one edge
whose faces are each whole, and the saved pick lies on that edge. A pick on another edge, or a
face still in several pieces, asks to be picked again. Test:
`a_chamfer_saved_under_numbered_side_pieces_of_a_peg_is_found_at_its_pick`
(`crates/engine/tests/unit/face_name_tests.rs`).

Pieces of a folded panel's cap (#21300): where a Fold parts a sheet metal panel into pieces that
the faces around them do not tell apart (a round base flange's, whose rims are all one circle's),
releases up to 0.50.0 numbered the pieces of each cap by where they lie (`F2:top#1`, `F2:top#2`),
not exactly, and a sketch on them was refused. They are now named by the fold and its part
(`F2:top#[F30:fold:stay]`, the part the fold left; `F2:top#[F30:fold:1]`, the first part it
folded), exactly, and a sketch attaches to them. Each piece keeps its number by place as its former
name: a reference a design saved under such a number finds the same piece. A piece the faces around
it tell apart (`F2:bottom#[F2:side:r3]`) is named as before. Tests:
`every_flat_face_of_a_folded_round_sheet_takes_an_attached_sketch`,
`a_reference_saved_under_a_numbered_piece_of_a_folded_round_cap_finds_that_piece`
(`crates/engine/src/cmd/sheet_tests.rs`).

Tie numbers (#22230): faces that nothing else tells apart share a name and are numbered by where
they lie (`F44:top#1`, `F44:top#2`: both caps of an extrude with a start offset), and builds have
numbered them differently (0.47.0 and 0.49.1 swap the caps of some outlines). A fillet or chamfer
whose stored edge name finds an edge its saved pick does not lie on takes the edge the pick lies on
instead (exact curve, clear of its ends), when that edge's name differs from the stored one only in
such numbers, and only while the body's box is still the one the edge was picked on and no Move,
Align, or pattern or mirror of that body comes before the fillet in the timeline: a pick is not updated
when an edit moves the body, and could then lie on the other cap's edge (half a turn about the
box's centre keeps the box). A pick on the
named edge, or on an edge named otherwise, keeps the edge the name finds. Where only one of the
faces told apart by the number meets the edge's other face, the stored name finds no edge at all
(#22418: 0.43.0 saved a round on a flange's `bottom#1|…~1` edge, the cap that is `bottom#2` now):
the pick decides there too, under the same conditions, and without them the fillet asks for the
edge again. Other references to such
a face or edge (a sketch on a cap, a projection, a later feature on the round's faces) still follow
the number. Test:
`a_round_saved_on_a_start_offset_caps_edge_stays_on_the_edge_it_was_picked_on` and
`a_round_saved_with_the_other_caps_number_finds_its_edge_at_its_pick`
(`crates/engine/tests/unit/naming_history_tests.rs`).

Round edge numbers (#14479): where a fillet or chamfer rounded one of several edges between the
same two faces (`F2:side:c1|F2:side:l1~2`), 0.30.1 wrote an edge of that round in the older form,
with the round's edge number at the end (`F2:top|F3:blend:F2:side:c1|F2:side:l1~2`). That form
reads a trailing number as the whole edge's, so such a name finds no edge as read. A fillet, a
chamfer or a Sketch Project link then reads the number as the round's edge, and takes the one
edge between the other face and a face answering to that round whose curve the saved pick lies
on. A blend of several edges between the same two faces names each of its faces after all of
them, so the pick, not the number, tells those faces apart. A pick on an edge between other faces
asks to be picked again, and so do other references (holes, joints, construction geometry) with
such a name. Test:
`a_chamfer_saved_on_a_rounds_edge_with_its_number_at_the_end_is_found_at_its_pick`
(`crates/engine/tests/unit/face_name_tests.rs`).
