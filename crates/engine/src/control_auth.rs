//! Mechatronics Studio's control channel identity for the shared token files (`mstudio_control::auth`):
//! its name, data folder, `MSTUDIO_` environment and default port (docs/control-protocol.md).

use mstudio_control::auth::App;
use std::path::PathBuf;

/// Mechatronics Studio's control channel: token files in `<data folder>/control` (`MSTUDIO_CONTROL_DIR`
/// replaces it), `MSTUDIO_CONTROL_TOKEN`, and 27878 first when the launch names no port.
pub const APP: App = App {
    name: "Mechatronics Studio",
    data_dir: crate::recovery::data_dir,
    env: mstudio_geom::env::var_os,
    utc: crate::crash::utc,
    program: "mstudio",
    default_port: 27878,
};

/// What `control.json` holds: where the app's control channel last listened and its lasting
/// token, for the `mstudio-mcp` bridge, which reads it again on every request.
#[derive(Clone, Debug, PartialEq)]
pub struct ControlInfo {
    pub port: u16,
    pub token: String,
    /// The app process that wrote it.
    pub pid: Option<u32>,
}

/// The per-user settings folder: `%APPDATA%\MechatronicsStudio` (Windows), else the data folder.
pub fn settings_dir() -> Option<PathBuf> {
    if cfg!(windows)
        && let Some(a) = mstudio_geom::env::var_os("APPDATA").filter(|a| !a.is_empty())
    {
        return Some(PathBuf::from(a).join("MechatronicsStudio"));
    }
    crate::recovery::data_dir()
}

/// `<settings folder>/control.json`, readable only by the user.
pub fn control_json_path() -> Option<PathBuf> {
    Some(settings_dir()?.join("control.json"))
}

/// Shortest token taken from `control.json` (hex characters, as [`mstudio_control::server::new_token`] makes 64).
const MIN_TOKEN: usize = 32;

/// `control.json` read from `text`: `None` unless it has a port and a token of hex characters.
pub fn parse_control_json(text: &str) -> Option<ControlInfo> {
    let v: serde_json::Value = serde_json::from_str(text).ok()?;
    let port = u16::try_from(v.get("port")?.as_u64()?).ok().filter(|p| *p != 0)?;
    let token = v.get("token")?.as_str()?.trim().to_string();
    if token.len() < MIN_TOKEN || !token.bytes().all(|b| b.is_ascii_hexdigit()) {
        return None;
    }
    let pid = v.get("pid").and_then(serde_json::Value::as_u64).and_then(|p| u32::try_from(p).ok());
    Some(ControlInfo { port, token, pid })
}

/// The app's `control.json`, if there is a usable one.
pub fn read_control_json() -> Option<ControlInfo> {
    let text = std::fs::read_to_string(control_json_path()?).ok().filter(|t| t.len() <= 4096)?;
    parse_control_json(&text)
}

/// The token the app's control channel uses: the one `control.json` keeps, so it lasts across
/// launches and port changes; a new random one only when there is none (deleting the file
/// resets it).
#[cfg(not(target_arch = "wasm32"))]
pub fn lasting_token() -> Option<String> {
    read_control_json().map(|c| c.token).or_else(mstudio_control::server::new_token)
}

/// Record `port` and `token` in `control.json` (the file replaced atomically, readable only by
/// the user).
pub fn write_control_json(port: u16, token: &str) -> std::io::Result<PathBuf> {
    let path = control_json_path().ok_or_else(|| std::io::Error::new(std::io::ErrorKind::NotFound, "no settings folder"))?;
    let text = serde_json::json!({"port": port, "token": token, "pid": std::process::id()});
    APP.write_private_file(&path, &format!("{text:#}\n"))?;
    Ok(path)
}

#[cfg(test)]
mod tests {
    use super::*;
    use mstudio_control::auth::{ClientToken, TokenSource};
    use std::path::PathBuf;
    use std::time::UNIX_EPOCH;

    /// control.json needs a port and a hex token of at least 32 characters; the pid is optional.
    #[test]
    fn control_json_needs_a_port_and_a_long_hex_token() {
        let token = "ab".repeat(32);
        let info = parse_control_json(&format!(r#"{{"port": 27878, "token": "{token}", "pid": 42}}"#)).unwrap();
        assert_eq!(info, ControlInfo { port: 27878, token: token.clone(), pid: Some(42) });
        assert!(parse_control_json(&format!(r#"{{"port": 0, "token": "{token}"}}"#)).is_none());
        assert!(parse_control_json(r#"{"port": 27878, "token": "short"}"#).is_none());
        assert!(parse_control_json(&format!(r#"{{"port": 70000, "token": "{token}"}}"#)).is_none());
        assert!(parse_control_json("http://127.0.0.1:27878").is_none());
    }

    /// A refused token names its file and when it was written, never the token.
    #[test]
    fn unauthorized_error_names_the_token_file() {
        let path = PathBuf::from("control/7878.token");
        let modified = Some(UNIX_EPOCH + std::time::Duration::from_secs(1_700_000_000));
        let client = ClientToken { token: "secret-token".into(), file: Some(TokenSource { path: path.clone(), modified, writer: None }), app: APP };
        let error = client.explain_error("unauthorized: send the control token");
        assert!(error.contains(&format!("token from {}, written 2023-11-14T22:13:20Z (", path.display())), "{error}");
        assert!(error.contains("restart it or delete that file") && !error.contains("secret-token"), "{error}");
        assert_eq!(client.explain_error("unknown method"), "unknown method");
        let explicit = APP.client_token(0, Some("explicit-token")).unwrap();
        assert!(explicit.token == "explicit-token" && explicit.file.is_none());
        assert_eq!(explicit.explain_error("unauthorized"), "unauthorized");
    }
}
