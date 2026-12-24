//! The only place that still knows the app's pre-rename names: old data folders and registry
//! keys moved to the new ones on first start, and (later) old design files and format ids read.
//! Nothing outside this module and THIRD_PARTY_LICENSES.md uses the old name.

mod dir;
mod folders;
mod names;
#[cfg(windows)]
mod registry;

pub use dir::{APP_ID, PREVIOUS_APP_IDS, adopt_legacy_dir, legacy_flatpak_paths};
pub use folders::{data_folder_moves, move_folder, repoint_team_settings};
pub use names::{
    OLD_DESIGN_EXTENSIONS, OLD_MCP_SERVERS, OLD_PREFS_KEY, OLD_PRODUCT, OLD_PROGRAMS, OLD_PROVENANCE_CONTENT_TYPE, OLD_RECOVERY_LOCK, install,
    settings, stamp_elements, stamp_entry,
};
#[cfg(windows)]
pub use registry::{migrate_registry, registry_moves};

/// Move every old data folder (and, on Windows, registry key) to its new place. Safe to call on
/// every start: once the old ones are gone it does nothing. Returns one line per problem.
pub fn migrate_on_start() -> Vec<String> {
    install();
    #[allow(unused_mut)]
    let mut problems = move_folders(&data_folder_moves());
    #[cfg(windows)]
    problems.extend(migrate_registry());
    problems
}

/// Move each (old, new) folder; one line per folder that could not be moved, which is kept.
fn move_folders(moves: &[(std::path::PathBuf, std::path::PathBuf)]) -> Vec<String> {
    let mut problems = Vec::new();
    for (old, new) in moves {
        let moved = move_folder(old, new).and_then(|moved| if moved { repoint_team_settings(new) } else { Ok(()) });
        if let Err(e) = moved {
            problems.push(format!("could not move {} to {}: {e}", old.display(), new.display()));
        }
    }
    problems
}

#[cfg(test)]
mod first_start_tests;
