//! Old registry keys (the installer's record and administrator policies) copied to the new keys
//! once, then deleted. Values already under the new key are kept. Keys under HKEY_LOCAL_MACHINE
//! need an administrator; when they can't be changed, they are reported and left as they are.

use winreg::RegKey;
use winreg::enums::{HKEY_CURRENT_USER, HKEY_LOCAL_MACHINE, KEY_READ};

/// (hive name, hive, old key, new key).
pub fn registry_moves() -> Vec<(&'static str, winreg::HKEY, &'static str, &'static str)> {
    let mut moves = Vec::new();
    for (name, hive) in [("HKCU", HKEY_CURRENT_USER), ("HKLM", HKEY_LOCAL_MACHINE)] {
        moves.push((name, hive, r"Software\SolidCraft", r"Software\MechatronicsStudio"));
        moves.push((name, hive, r"Software\Policies\SolidCraft", r"Software\Policies\MechatronicsStudio"));
    }
    moves
}

/// Move every old key that exists. Returns one line per key that could not be moved.
pub fn migrate_registry() -> Vec<String> {
    let mut problems = Vec::new();
    for (name, hive, old, new) in registry_moves() {
        if let Err(e) = move_key(&RegKey::predef(hive), old, new) {
            problems.push(format!(r"could not move {name}\{old} to {name}\{new}: {e}"));
        }
    }
    problems
}

/// Copy the key `old` into `new`, check that every value arrived, then delete `old`. Returns
/// whether there was anything to move.
pub(super) fn move_key(root: &RegKey, old: &str, new: &str) -> std::io::Result<bool> {
    let Ok(from) = root.open_subkey_with_flags(old, KEY_READ) else { return Ok(false) };
    let (to, _) = root.create_subkey(new)?;
    copy_key(&from, &to, 0)?;
    check_key(&from, &to)?;
    root.delete_subkey_all(old)?;
    Ok(true)
}

/// Every value and subkey of `from` is in `to`.
fn check_key(from: &RegKey, to: &RegKey) -> std::io::Result<()> {
    for value in from.enum_values() {
        let (name, _) = value?;
        to.get_raw_value(&name)?;
    }
    for sub in from.enum_keys() {
        let sub = sub?;
        check_key(&from.open_subkey_with_flags(&sub, KEY_READ)?, &to.open_subkey_with_flags(&sub, KEY_READ)?)?;
    }
    Ok(())
}

fn copy_key(from: &RegKey, to: &RegKey, depth: usize) -> std::io::Result<()> {
    if depth > 8 {
        return Err(std::io::Error::other("registry key nested too deep"));
    }
    for value in from.enum_values() {
        let (name, data) = value?;
        if to.get_raw_value(&name).is_err() {
            to.set_raw_value(&name, &data)?;
        }
    }
    for sub in from.enum_keys() {
        let sub = sub?;
        let (child, _) = to.create_subkey(&sub)?;
        copy_key(&from.open_subkey_with_flags(&sub, KEY_READ)?, &child, depth + 1)?;
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn old_keys_move_and_values_already_there_are_kept() {
        let base = format!(r"Software\mstudio-registry-test-{}", std::process::id());
        let root = RegKey::predef(HKEY_CURRENT_USER);
        let (old, _) = root.create_subkey(format!(r"{base}\old")).unwrap();
        old.set_value("InstallDir", &"C:\\old").unwrap();
        old.set_value("CliOnPath", &"user").unwrap();
        old.create_subkey("Recommended").unwrap().0.set_value("DefaultUnits", &"mm").unwrap();
        let (new, _) = root.create_subkey(format!(r"{base}\new")).unwrap();
        new.set_value("InstallDir", &"C:\\new").unwrap();
        copy_key(&old, &new, 0).unwrap();
        root.delete_subkey_all(format!(r"{base}\old")).unwrap();
        let get = |k: &RegKey, n: &str| k.get_value::<String, _>(n).unwrap();
        assert_eq!(get(&new, "InstallDir"), "C:\\new");
        assert_eq!(get(&new, "CliOnPath"), "user");
        assert_eq!(get(&new.open_subkey("Recommended").unwrap(), "DefaultUnits"), "mm");
        assert!(root.open_subkey(format!(r"{base}\old")).is_err());
        root.delete_subkey_all(&base).unwrap();
    }
}
