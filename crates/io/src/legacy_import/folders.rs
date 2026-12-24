//! Old per-user data folders moved to the new ones: files the new folder lacks (or holds an older
//! copy of) are copied, every old file is checked against its new copy, and only then is the old
//! folder deleted. A copy that does not check out leaves the old folder as it was.

use std::path::{Path, PathBuf};
use std::time::SystemTime;

/// Most files and nesting moved from an old folder (preferences, autosaves, logs, plugins).
const MAX_FILES: usize = 20_000;
const MAX_DEPTH: usize = 12;

/// (old, new) data folders for this system.
pub fn data_folder_moves() -> Vec<(PathBuf, PathBuf)> {
    moves_from(&|k| std::env::var_os(k))
}

/// [`data_folder_moves`] with the environment given by `var`.
pub(super) fn moves_from(var: &dyn Fn(&str) -> Option<std::ffi::OsString>) -> Vec<(PathBuf, PathBuf)> {
    let env = |k: &str| var(k).filter(|d| !d.is_empty()).map(PathBuf::from);
    let mut moves = Vec::new();
    let mut add = |root: Option<PathBuf>, old: &str, new: &str| {
        if let Some(root) = root {
            moves.push((root.join(old), root.join(new)));
        }
    };
    if cfg!(windows) {
        add(env("LOCALAPPDATA"), "SolidCraft", "MechatronicsStudio");
        add(env("APPDATA"), "SolidCraft", "MechatronicsStudio");
    } else if cfg!(target_os = "macos") {
        let home = env("HOME");
        add(home.as_ref().map(|h| h.join("Library/Application Support")), "SolidCraft", "MechatronicsStudio");
        add(home.as_ref().map(|h| h.join("Library/Caches")), "SolidCraft", "MechatronicsStudio");
    } else {
        let home = env("HOME");
        add(env("XDG_DATA_HOME").or_else(|| home.as_ref().map(|h| h.join(".local/share"))), "solidcraft", "mechatronics-studio");
        add(env("XDG_CACHE_HOME").or_else(|| home.as_ref().map(|h| h.join(".cache"))), "solidcraft", "mechatronics-studio");
        add(env("XDG_CONFIG_HOME").or_else(|| home.as_ref().map(|h| h.join(".config"))), "solidcraft", "mechatronics-studio");
    }
    // The engineering team's projects and its settings, in the home folder on every system.
    let home = env(if cfg!(windows) { "USERPROFILE" } else { "HOME" });
    add(home.clone(), "sc-eng-team", TEAM_FOLDER);
    add(home, ".sc-eng-team", TEAM_SETTINGS);
    moves
}

/// The team's projects folder and its settings folder, in the home folder.
const TEAM_FOLDER: &str = "mstudio-team";
const TEAM_SETTINGS: &str = ".mstudio-team";
/// Largest team settings file rewritten.
const MAX_SETTINGS: u64 = 1024 * 1024;

/// The moved team settings name the projects folder by its old path; name it by the new one.
pub fn repoint_team_settings(folder: &Path) -> std::io::Result<()> {
    let file = folder.join("config.json");
    if !std::fs::metadata(&file).is_ok_and(|m| m.is_file() && m.len() <= MAX_SETTINGS) {
        return Ok(());
    }
    let text = std::fs::read_to_string(&file)?;
    let now = text.replace("sc-eng-team", TEAM_FOLDER);
    if now != text {
        std::fs::write(&file, now)?;
    }
    Ok(())
}

/// Move `old` into `new` (merging when both exist; the newer copy of a file wins), then delete
/// `old`. Returns whether anything was moved. Symbolic links are left behind with the old folder,
/// which is then kept.
pub fn move_folder(old: &Path, new: &Path) -> std::io::Result<bool> {
    if !old.is_dir() || old == new {
        return Ok(false);
    }
    let mut files = Vec::new();
    list(old, Path::new(""), 0, &mut files)?;
    let mut copied = Vec::with_capacity(files.len());
    for rel in &files {
        let (from, to) = (old.join(rel), new.join(rel));
        copied.push(newer(&from, &to));
        if newer(&from, &to) {
            if let Some(parent) = to.parent() {
                std::fs::create_dir_all(parent)?;
            }
            std::fs::copy(&from, &to)?;
        }
    }
    for (rel, copied) in files.iter().zip(copied) {
        let (from, to) = (old.join(rel), new.join(rel));
        let (Ok(a), Ok(b)) = (std::fs::metadata(&from), std::fs::metadata(&to)) else {
            return Err(std::io::Error::other(format!("{} was not copied", to.display())));
        };
        // A file copied here has the old one's size; one that was already there is at least as new.
        if (copied && a.len() != b.len()) || modified(&a) > modified(&b) || (modified(&a) == modified(&b) && a.len() != b.len()) {
            return Err(std::io::Error::other(format!("{} does not match its copy", from.display())));
        }
    }
    std::fs::remove_dir_all(old)?;
    Ok(true)
}

fn modified(m: &std::fs::Metadata) -> SystemTime {
    m.modified().unwrap_or(SystemTime::UNIX_EPOCH)
}

/// `from` should be copied over `to`: `to` is missing or older.
fn newer(from: &Path, to: &Path) -> bool {
    match (std::fs::metadata(from), std::fs::metadata(to)) {
        (Ok(a), Ok(b)) => modified(&a) > modified(&b),
        (Ok(_), Err(_)) => true,
        _ => false,
    }
}

fn list(root: &Path, rel: &Path, depth: usize, out: &mut Vec<PathBuf>) -> std::io::Result<()> {
    if depth > MAX_DEPTH {
        return Err(std::io::Error::other(format!("{} is nested too deep to move", root.join(rel).display())));
    }
    for entry in std::fs::read_dir(root.join(rel))? {
        let entry = entry?;
        let kind = entry.file_type()?;
        let path = rel.join(entry.file_name());
        if kind.is_symlink() {
            return Err(std::io::Error::other(format!("{} is a link; the old folder is kept", root.join(&path).display())));
        } else if kind.is_dir() {
            list(root, &path, depth + 1, out)?;
        } else {
            if out.len() >= MAX_FILES {
                return Err(std::io::Error::other(format!("{} holds too many files to move", root.display())));
            }
            out.push(path);
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn scratch(tag: &str) -> PathBuf {
        let d = std::env::temp_dir().join(format!("mstudio-move-{tag}-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&d);
        std::fs::create_dir_all(&d).unwrap();
        d
    }

    fn write(p: &Path, text: &str) {
        std::fs::create_dir_all(p.parent().unwrap()).unwrap();
        std::fs::write(p, text).unwrap();
    }

    #[test]
    fn an_old_folder_moves_into_a_missing_new_one_and_is_deleted() {
        let d = scratch("fresh");
        let (old, new) = (d.join("old"), d.join("new"));
        write(&old.join("recovery/a.json"), "a");
        write(&old.join("data/app.ron"), "prefs");
        assert!(move_folder(&old, &new).unwrap());
        assert!(!old.exists());
        assert_eq!(std::fs::read_to_string(new.join("recovery/a.json")).unwrap(), "a");
        assert_eq!(std::fs::read_to_string(new.join("data/app.ron")).unwrap(), "prefs");
        let _ = std::fs::remove_dir_all(&d);
    }

    #[test]
    fn merging_keeps_the_newer_copy_and_adds_what_is_missing() {
        let d = scratch("merge");
        let (old, new) = (d.join("old"), d.join("new"));
        write(&old.join("data/app.ron"), "old prefs");
        write(&old.join("recovery/b.json"), "b");
        std::thread::sleep(std::time::Duration::from_millis(30));
        write(&new.join("data/app.ron"), "new prefs");
        assert!(move_folder(&old, &new).unwrap());
        assert_eq!(std::fs::read_to_string(new.join("data/app.ron")).unwrap(), "new prefs");
        assert_eq!(std::fs::read_to_string(new.join("recovery/b.json")).unwrap(), "b");
        assert!(!old.exists());
        let _ = std::fs::remove_dir_all(&d);
    }

    #[test]
    fn nothing_to_move_does_nothing() {
        let d = scratch("none");
        assert!(!move_folder(&d.join("missing"), &d.join("new")).unwrap());
        assert!(!d.join("new").exists());
        let _ = std::fs::remove_dir_all(&d);
    }

    #[test]
    fn every_system_moves_to_the_new_folder_name() {
        for (old, new) in data_folder_moves() {
            assert_eq!(old.parent(), new.parent());
            let name = new.file_name().unwrap().to_string_lossy().to_string();
            assert!(["MechatronicsStudio", "mechatronics-studio", TEAM_FOLDER, TEAM_SETTINGS].contains(&name.as_str()), "{name}");
        }
    }
}
