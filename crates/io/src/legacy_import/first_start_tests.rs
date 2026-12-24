//! The first start after the update, on a made-up user profile: the old data folders, the team's
//! folders in the home folder and the old registry keys move, and go only after they are checked.

use super::folders::moves_from;
use super::move_folders;
use std::collections::BTreeMap;
use std::ffi::OsString;
use std::path::{Path, PathBuf};

struct Profile(PathBuf);

impl Profile {
    fn new(tag: &str) -> Profile {
        let d = std::env::temp_dir().join(format!("mstudio-first-start-{tag}-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&d);
        std::fs::create_dir_all(&d).unwrap();
        Profile(d)
    }

    /// The variables the moves read, all inside this profile.
    fn var(&self, key: &str) -> Option<OsString> {
        let rel = match key {
            "HOME" | "USERPROFILE" => "",
            "APPDATA" => "AppData/Roaming",
            "LOCALAPPDATA" => "AppData/Local",
            _ => return None,
        };
        Some(self.0.join(rel).into_os_string())
    }

    fn moves(&self) -> Vec<(PathBuf, PathBuf)> {
        let moves = moves_from(&|k| self.var(k));
        assert!(moves.iter().all(|(old, new)| old.starts_with(&self.0) && new.starts_with(&self.0)), "a test never touches the real profile");
        moves
    }
}

impl Drop for Profile {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.0);
    }
}

fn write(p: &Path, bytes: &[u8]) {
    std::fs::create_dir_all(p.parent().unwrap()).unwrap();
    std::fs::write(p, bytes).unwrap();
}

/// Each file under `root` and its size.
fn sizes(root: &Path) -> BTreeMap<PathBuf, u64> {
    let mut out = BTreeMap::new();
    let mut todo = vec![root.to_path_buf()];
    while let Some(dir) = todo.pop() {
        for e in std::fs::read_dir(dir).unwrap() {
            let e = e.unwrap();
            if e.file_type().unwrap().is_dir() {
                todo.push(e.path());
            } else {
                out.insert(e.path().strip_prefix(root).unwrap().to_path_buf(), e.metadata().unwrap().len());
            }
        }
    }
    out
}

#[test]
fn every_old_folder_moves_whole_and_the_second_start_does_nothing() {
    let p = Profile::new("whole");
    let moves = p.moves();
    assert!(moves.len() >= 4, "{moves:?}");
    let mut before = Vec::new();
    for (i, (old, _)) in moves.iter().enumerate() {
        write(&old.join("data/app.ron"), &vec![b'a'; 1000 + i]);
        write(&old.join("recovery/deep/er/one.json"), &vec![b'b'; 3000 + i]);
        write(&old.join("empty.log"), b"");
        before.push(sizes(old));
    }
    assert_eq!(move_folders(&moves), Vec::<String>::new());
    for ((old, new), before) in moves.iter().zip(&before) {
        assert!(!old.exists(), "{}", old.display());
        assert_eq!(&sizes(new), before, "same files, same sizes");
    }
    assert_eq!(move_folders(&moves), Vec::<String>::new());
    assert_eq!(sizes(&moves[0].1), before[0]);
}

#[test]
fn the_teams_settings_follow_their_projects_folder() {
    let p = Profile::new("team");
    write(&p.0.join(".sc-eng-team/config.json"), br#"{"workspace": "~/sc-eng-team/projects", "approvals": "ask"}"#);
    write(&p.0.join("sc-eng-team/projects/arm/notes.md"), b"arm");
    assert_eq!(move_folders(&p.moves()), Vec::<String>::new());
    assert_eq!(
        std::fs::read_to_string(p.0.join(".mstudio-team/config.json")).unwrap(),
        r#"{"workspace": "~/mstudio-team/projects", "approvals": "ask"}"#
    );
    assert_eq!(std::fs::read_to_string(p.0.join("mstudio-team/projects/arm/notes.md")).unwrap(), "arm");
    assert!(!p.0.join("sc-eng-team").exists() && !p.0.join(".sc-eng-team").exists());
}

/// A copy that can't be made (here a file is in the way of a folder) is reported, and the old
/// folder keeps every file; the other folders still move.
#[test]
fn an_old_folder_stays_when_its_copy_fails() {
    let p = Profile::new("fails");
    let moves = p.moves();
    for (old, _) in &moves {
        write(&old.join("data/app.ron"), b"prefs");
        write(&old.join("other.txt"), b"other");
    }
    let (old, new) = &moves[0];
    write(&new.join("data"), b"a file where the folder goes");
    let before = sizes(old);
    let problems = move_folders(&moves);
    assert_eq!(problems.len(), 1, "{problems:?}");
    assert!(problems[0].contains(&old.display().to_string()), "{problems:?}");
    assert_eq!(sizes(old), before, "nothing of the old folder is gone");
    assert!(moves[1..].iter().all(|(old, new)| !old.exists() && new.join("data/app.ron").exists()));
}

#[cfg(windows)]
#[test]
fn old_registry_keys_move_with_their_values_and_only_then_go() {
    use super::registry::{move_key, registry_moves};
    use winreg::RegKey;
    use winreg::enums::HKEY_CURRENT_USER;
    // A key of the test's own stands in for the hive.
    let base = format!(r"Software\mstudio-first-start-test-{}", std::process::id());
    let (root, _) = RegKey::predef(HKEY_CURRENT_USER).create_subkey(&base).unwrap();
    let moves: std::collections::BTreeSet<_> = registry_moves().into_iter().map(|(_, _, old, new)| (old, new)).collect();
    assert_eq!(moves.len(), 2);
    for (old, _) in &moves {
        let (key, _) = root.create_subkey(old).unwrap();
        key.set_value("InstallDir", &r"C:\Old").unwrap();
        key.set_value("CheckForUpdates", &0u32).unwrap();
        key.create_subkey("Recommended").unwrap().0.set_value("DefaultUnits", &"mm").unwrap();
    }
    for (old, new) in &moves {
        assert!(move_key(&root, old, new).unwrap());
        assert!(root.open_subkey(old).is_err(), "{old}");
        let key = root.open_subkey(new).unwrap();
        assert_eq!(key.get_value::<String, _>("InstallDir").unwrap(), r"C:\Old");
        assert_eq!(key.get_value::<u32, _>("CheckForUpdates").unwrap(), 0);
        assert_eq!(key.open_subkey("Recommended").unwrap().get_value::<String, _>("DefaultUnits").unwrap(), "mm");
        assert!(!move_key(&root, old, new).unwrap(), "the second start finds nothing");
    }
    RegKey::predef(HKEY_CURRENT_USER).delete_subkey_all(&base).unwrap();
}
