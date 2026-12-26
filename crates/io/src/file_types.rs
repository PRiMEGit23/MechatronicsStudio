//! Windows' record of what opens design files and `mstudio://` links, for the current user
//! (`HKCU\Software\Classes`). The installer writes and removes it through
//! `mstudio-cli file-types`, so the extensions of earlier releases are listed in one place only
//! ([`crate::legacy_import`]).

use std::path::Path;

use winreg::RegKey;
use winreg::enums::{HKEY_CURRENT_USER, KEY_READ, KEY_WRITE};

const CLASSES: &str = r"Software\Classes";
/// The program id every extension names.
const PROG_ID: &str = "MechatronicsStudio.Design";
const LINK: &str = "mstudio";
/// Today's extensions: designs, parts, assemblies, drawings and drawing templates.
const EXTENSIONS: [&str; 5] = ["mstudio", "mstudiopart", "mstudioasm", "mstudiodwg", "mstudiodwgt"];

/// Every extension the app opens as its own: today's, then those of earlier releases.
pub fn extensions() -> Vec<&'static str> {
    crate::legacy_import::install();
    let old = EXTENSIONS.iter().flat_map(|ext| mstudio_format::legacy::old_extensions_of(ext));
    EXTENSIONS.iter().copied().chain(old).collect()
}

/// List `app` as a program that opens the app's files and links. With `default`, an extension no
/// other program has taken opens with it on a double click.
///
/// # Errors
/// When the registry can't be written.
pub fn register(app: &Path, icon: &Path, default: bool) -> std::io::Result<()> {
    let (classes, _) = RegKey::predef(HKEY_CURRENT_USER).create_subkey(CLASSES)?;
    register_in(&classes, app, icon, default)
}

/// Take out what [`register`] wrote; what other programs wrote stays.
///
/// # Errors
/// When the registry can't be written.
pub fn unregister() -> std::io::Result<()> {
    let (classes, _) = RegKey::predef(HKEY_CURRENT_USER).create_subkey(CLASSES)?;
    unregister_in(&classes)
}

fn register_in(classes: &RegKey, app: &Path, icon: &Path, default: bool) -> std::io::Result<()> {
    let open = format!("\"{}\" \"%1\"", app.display());
    let icon = icon.display().to_string();
    let set = |key: &str, name: &str, value: &str| classes.create_subkey(key)?.0.set_value(name, &value);
    set(PROG_ID, "", "Mechatronics Studio design")?;
    set(&format!(r"{PROG_ID}\DefaultIcon"), "", &icon)?;
    set(&format!(r"{PROG_ID}\shell\open\command"), "", &open)?;
    set(LINK, "", "URL:Mechatronics Studio link")?;
    set(LINK, "URL Protocol", "")?;
    set(&format!(r"{LINK}\DefaultIcon"), "", &icon)?;
    // A web page chooses the link's text: after `--open-url` the app takes it as a link only, never
    // as options or a file, whatever quotes it holds.
    set(&format!(r"{LINK}\shell\open\command"), "", &format!("\"{}\" --open-url \"%1\"", app.display()))?;
    for ext in extensions() {
        set(&format!(r".{ext}\OpenWithProgids"), PROG_ID, "")?;
        let (key, _) = classes.create_subkey(format!(".{ext}"))?;
        let taken = key.get_value::<String, _>("").is_ok_and(|v| !v.is_empty() && v != PROG_ID);
        if default && !taken {
            key.set_value("", &PROG_ID)?;
        }
    }
    Ok(())
}

fn unregister_in(classes: &RegKey) -> std::io::Result<()> {
    for ext in extensions() {
        let Ok(key) = classes.open_subkey_with_flags(format!(".{ext}"), KEY_READ | KEY_WRITE) else { continue };
        if key.get_value::<String, _>("").is_ok_and(|v| v == PROG_ID) {
            key.delete_value("")?;
        }
        if let Ok(with) = key.open_subkey_with_flags("OpenWithProgids", KEY_READ | KEY_WRITE) {
            let _ = with.delete_value(PROG_ID);
            if empty(&with) {
                key.delete_subkey("OpenWithProgids")?;
            }
        }
        if empty(&key) {
            classes.delete_subkey(format!(".{ext}"))?;
        }
    }
    for key in [PROG_ID, LINK] {
        match classes.delete_subkey_all(key) {
            Err(e) if e.kind() != std::io::ErrorKind::NotFound => return Err(e),
            _ => {}
        }
    }
    Ok(())
}

fn empty(key: &RegKey) -> bool {
    key.enum_values().next().is_none() && key.enum_keys().next().is_none()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn files_and_links_are_registered_and_taken_out_again() {
        let path = format!(r"Software\mstudio-file-types-test-{}", std::process::id());
        let root = RegKey::predef(HKEY_CURRENT_USER);
        let (classes, _) = root.create_subkey(&path).unwrap();
        let text = |key: &str, name: &str| classes.open_subkey(key).and_then(|k| k.get_value::<String, _>(name)).ok();
        let all = extensions();
        assert!(all.len() > EXTENSIONS.len(), "earlier releases' extensions are listed: {all:?}");
        let old = all[EXTENSIONS.len()];
        // Another program already opens one of the old extensions.
        classes.create_subkey(format!(".{old}")).unwrap().0.set_value("", &"Other.File").unwrap();

        let (app, icon) = (Path::new(r"C:\a b\mstudio.exe"), Path::new(r"C:\a b\studio.ico"));
        register_in(&classes, app, icon, false).unwrap();
        assert_eq!(text(r"MechatronicsStudio.Design\shell\open\command", "").as_deref(), Some(r#""C:\a b\mstudio.exe" "%1""#));
        assert_eq!(text(r"mstudio\shell\open\command", "").as_deref(), Some(r#""C:\a b\mstudio.exe" --open-url "%1""#));
        assert_eq!(text("mstudio", "URL Protocol").as_deref(), Some(""));
        for ext in &all {
            assert!(text(&format!(r".{ext}\OpenWithProgids"), PROG_ID).is_some(), "{ext}");
        }
        assert_eq!(text(".mstudio", ""), None, "not the default unless asked");

        register_in(&classes, app, icon, true).unwrap();
        assert_eq!(text(".mstudio", "").as_deref(), Some(PROG_ID));
        assert_eq!(text(&format!(".{old}"), "").as_deref(), Some("Other.File"), "another program's file type is left alone");

        unregister_in(&classes).unwrap();
        assert_eq!(classes.enum_keys().map(Result::unwrap).collect::<Vec<_>>(), [format!(".{old}")], "only the other program's is left");
        unregister_in(&classes).unwrap();
        root.delete_subkey_all(&path).unwrap();
    }
}
