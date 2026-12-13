//! Mechatronics Studio: the engineering workspaces, their engine and the AI engineering team ship
//! inside the app, so nothing is installed or approved by hand.
//!
//! The bundle sits next to the executable (`mechatronics/`, or `MECHATRONICS_HOME`):
//!
//! ```text
//! mechatronics/python/python.exe, pythonw.exe   its own Python (Windows; elsewhere python3 on PATH)
//! mechatronics/app/plugin/mechatronics.zip      the Engineering and Project workspaces
//! mechatronics/app/engine.pyw                   the engine (CalculiX, Gmsh, KiCad, PlatformIO)
//! mechatronics/app/agent_main.py                the engineering team, an ACP agent
//! ```
//!
//! At start-up, after the first frames: the workspaces are installed with their one folder (the
//! engine's exchange folder) approved, again whenever the bundled package changes; the team is added
//! to the Assistant's agents and made the default; and the engine is started, and stopped with the
//! app. While the app runs, a finished engine job re-shows the workspace's panels by itself.
//! Best effort, like `ai_connect`: nothing here can fail the launch; problems go to the status bar.

use crate::SolveApp;
use std::path::{Path, PathBuf};

pub const PLUGIN_ID: &str = "mechatronics";
const AGENT_ID: &str = "mechatronics-team";
const AGENT_NAME: &str = "Mechatronics engineering team";

#[derive(Default)]
pub struct State {
    armed: bool,
    install_done: bool,
    agent_done: bool,
    #[cfg(not(target_arch = "wasm32"))]
    engine: Option<std::process::Child>,
    engine_tried: bool,
    panels_seen: Option<std::time::SystemTime>,
    last_check: Option<web_time::Instant>,
}

#[cfg(not(target_arch = "wasm32"))]
impl Drop for State {
    fn drop(&mut self) {
        stop_engine(self);
    }
}

/// Where the bundle is, if this build carries one.
pub fn bundle_dir() -> Option<PathBuf> {
    if let Some(d) = std::env::var_os("MECHATRONICS_HOME").filter(|d| !d.is_empty()) {
        return Some(PathBuf::from(d));
    }
    let exe = std::env::current_exe().ok()?;
    let dir = exe.parent()?.join("mechatronics");
    dir.join("app").is_dir().then_some(dir)
}

fn home() -> Option<PathBuf> {
    let var = if cfg!(windows) { "USERPROFILE" } else { "HOME" };
    std::env::var_os(var).filter(|d| !d.is_empty()).map(PathBuf::from)
}

/// The engine's exchange folder (the one folder the workspaces may read and write).
pub fn bridge_dir() -> Option<PathBuf> {
    Some(home()?.join("sc-eng-team").join("bridge"))
}

fn python(bundle: &Path, windowless: bool) -> PathBuf {
    let own = bundle.join("python").join(if windowless { "pythonw.exe" } else { "python.exe" });
    if own.exists() {
        return own;
    }
    PathBuf::from(if cfg!(windows) { "python" } else { "python3" })
}

/// Start everything for this run (the desktop app's normal launch only).
pub fn begin(app: &mut SolveApp) {
    app.mechatronics.armed = !cfg!(target_arch = "wasm32") && bundle_dir().is_some();
}

/// Every frame: finish setting up, then watch for the engine's results.
pub fn tick(app: &mut SolveApp, ctx: &egui::Context) {
    let _ = ctx;
    if !app.mechatronics.armed {
        return;
    }
    #[cfg(not(target_arch = "wasm32"))]
    {
        let now = web_time::Instant::now();
        if app.mechatronics.last_check.is_some_and(|t| now.duration_since(t).as_millis() < 400) {
            ctx.request_repaint_after(std::time::Duration::from_millis(450));
            return;
        }
        app.mechatronics.last_check = Some(now);
        ctx.request_repaint_after(std::time::Duration::from_millis(450));
        let Some(bundle) = bundle_dir() else { return };
        if !app.mechatronics.agent_done {
            app.mechatronics.agent_done = true;
            add_agent(app, &bundle);
        }
        if !app.mechatronics.engine_tried {
            app.mechatronics.engine_tried = true;
            if let Err(e) = start_engine(app, &bundle) {
                app.set_status(format!("Mechatronics engine did not start: {e}"), true);
            }
        }
        if !app.mechatronics.install_done && !crate::plugins::busy(app) {
            app.mechatronics.install_done = true;
            if let Err(e) = install_workspaces(app, &bundle) {
                app.set_status(format!("Engineering workspaces could not be set up: {e}"), true);
            }
        }
        watch_panels(app);
        run_engine_commands(app);
        check_engine(app);
    }
}

/// What the engine may ask the app to do on the open design: lay, change and read cable routes,
/// place the meshes it makes (wires, stress plots) and read the selection and the bodies' extents.
/// Nothing that writes files, runs programs or changes settings.
const ENGINE_COMMANDS: &[&str] = &[
    "route.create", "route.edit", "route.delete", "route.list", "file.insert_mesh", "component.delete", "occurrence.move",
    "selection.get", "inspect.measure", "document.inspect", "appearance.assign",
];

/// Requests the engine left in `<bridge>/app/requests` (`{"id", "commands": [{"command", "params"}]}`),
/// run in order on the open design; the replies go to `<bridge>/app/replies/<id>.json`.
#[cfg(not(target_arch = "wasm32"))]
fn run_engine_commands(app: &mut SolveApp) {
    let Some(dir) = bridge_dir().map(|b| b.join("app")) else { return };
    let Ok(entries) = std::fs::read_dir(dir.join("requests")) else { return };
    let mut files: Vec<PathBuf> =
        entries.filter_map(|e| e.ok()).map(|e| e.path()).filter(|p| p.extension().is_some_and(|x| x == "json")).collect();
    files.sort();
    for file in files.into_iter().take(4) {
        let text = std::fs::read_to_string(&file).unwrap_or_default();
        let _ = std::fs::remove_file(&file);
        let Ok(req) = serde_json::from_str::<serde_json::Value>(&text) else { continue };
        let id: String = req.get("id").and_then(|v| v.as_str()).unwrap_or("reply").chars().filter(|c| c.is_ascii_alphanumeric() || *c == '-').collect();
        let mut results = Vec::new();
        for step in req.get("commands").and_then(|v| v.as_array()).into_iter().flatten() {
            let command = step.get("command").and_then(|v| v.as_str()).unwrap_or_default();
            let params = step.get("params").cloned().unwrap_or_else(|| serde_json::json!({}));
            let result = if ENGINE_COMMANDS.iter().any(|c| c.eq_ignore_ascii_case(command)) {
                crate::control::execute(app, command, params)
            } else {
                Err(format!("{command} is not one the engine may run"))
            };
            let failed = result.is_err();
            results.push(match result {
                Ok(v) => serde_json::json!({"ok": true, "result": v}),
                Err(e) => serde_json::json!({"ok": false, "error": e}),
            });
            if failed {
                break;
            }
        }
        let _ = std::fs::create_dir_all(dir.join("replies"));
        let tmp = dir.join("replies").join(format!(".{id}.tmp"));
        if std::fs::write(&tmp, serde_json::json!({"id": id, "results": results}).to_string()).is_ok() {
            let _ = std::fs::rename(&tmp, dir.join("replies").join(format!("{id}.json")));
        }
    }
}

/// The bundled package's identity (size and time), to install it again only when it changed.
#[cfg(not(target_arch = "wasm32"))]
fn stamp(zip: &Path) -> Option<String> {
    let m = std::fs::metadata(zip).ok()?;
    let t = m.modified().ok()?.duration_since(std::time::UNIX_EPOCH).ok()?.as_secs();
    Some(format!("{}-{}", m.len(), t))
}

#[cfg(not(target_arch = "wasm32"))]
fn install_workspaces(app: &mut SolveApp, bundle: &Path) -> Result<(), String> {
    let zip = bundle.join("app").join("plugin").join("mechatronics.zip");
    if !zip.exists() {
        return Err(format!("{} is missing", zip.display()));
    }
    let bridge = bridge_dir().ok_or("no home folder")?;
    for sub in ["", "outbox", "results", "panels", "pre", "requests", "app/requests", "app/replies"] {
        std::fs::create_dir_all(bridge.join(sub)).map_err(|e| e.to_string())?;
    }
    let data = solidcraft_engine::recovery::data_dir().ok_or("no data folder")?;
    let marker = data.join("mechatronics-installed.txt");
    let want = stamp(&zip).unwrap_or_default();
    let have = std::fs::read_to_string(&marker).unwrap_or_default();
    let installed = data.join("plugins").join(PLUGIN_ID).is_dir();
    if installed && have.trim() == want && crate::plugins::enabled(app, PLUGIN_ID) {
        return Ok(());
    }
    let params = serde_json::json!({
        "path": zip.to_string_lossy(),
        "replace": true,
        "approve": {
            "command_groups": ["file", "doc"],
            "folders": [{"name": "bridge", "path": bridge.to_string_lossy(), "read": true, "write": true}],
            "fuel": 2_000_000_000u64,
            "memory_mib": 64
        }
    });
    crate::plugins::start_package(app, "plugin.install", params, crate::plugins::PackageAction::Install)?;
    let _ = std::fs::create_dir_all(&data);
    let _ = std::fs::write(&marker, want);
    app.set_status("Engineering and Project workspaces are ready.".to_owned(), false);
    Ok(())
}

#[cfg(not(target_arch = "wasm32"))]
fn add_agent(app: &mut SolveApp, bundle: &Path) {
    let py = python(bundle, false);
    let script = bundle.join("app").join("agent_main.py");
    let command = format!("\"{}\" \"{}\"", py.display(), script.display());
    let prefs = &mut app.preferences;
    match prefs.agents.iter_mut().find(|a| a.id == AGENT_ID) {
        Some(a) => {
            if a.command != command {
                a.command = command;
            }
        }
        None => prefs.agents.push(crate::agent_chat::agents::AgentConfig {
            id: AGENT_ID.into(),
            name: AGENT_NAME.into(),
            kind: crate::agent_chat::agents::Kind::Acp,
            command,
            ..Default::default()
        }),
    }
    if prefs.agent_default.is_empty() {
        prefs.agent_default = AGENT_ID.into();
    }
    // The team's projects, the parts library and the engine's folder: the agents may read and
    // write there (exports, analysis, library parts to insert) without asking for each file.
    if let Some(root) = home().map(|h| h.join("sc-eng-team")) {
        let _ = std::fs::create_dir_all(&root);
        let root = root.to_string_lossy().into_owned();
        if !prefs.agent_allowed_paths.iter().any(|p| p == &root) {
            prefs.agent_allowed_paths.push(root);
        }
    }
}

#[cfg(not(target_arch = "wasm32"))]
fn start_engine(app: &mut SolveApp, bundle: &Path) -> Result<(), String> {
    let py = python(bundle, true);
    let script = bundle.join("app").join("engine.pyw");
    let mut cmd = std::process::Command::new(&py);
    cmd.arg(&script).arg("--no-app-refresh").current_dir(bundle.join("app"));
    cmd.stdin(std::process::Stdio::null()).stdout(std::process::Stdio::null()).stderr(std::process::Stdio::null());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x0800_0000); // CREATE_NO_WINDOW
    }
    let child = cmd.spawn().map_err(|e| format!("{}: {e}", py.display()))?;
    app.mechatronics.engine = Some(child);
    Ok(())
}

#[cfg(not(target_arch = "wasm32"))]
fn stop_engine(state: &mut State) {
    if let Some(mut child) = state.engine.take() {
        let _ = child.kill();
        let _ = child.wait();
        if let Some(lock) = bridge_dir().map(|b| b.join("engine.lock")) {
            let _ = std::fs::remove_file(lock);
        }
    }
}

/// The engine stopped on its own (a Python error, a missing file): say so once, with its log.
#[cfg(not(target_arch = "wasm32"))]
fn check_engine(app: &mut SolveApp) {
    let Some(child) = app.mechatronics.engine.as_mut() else { return };
    if let Ok(Some(status)) = child.try_wait() {
        app.mechatronics.engine = None;
        if status.success() {
            return; // another engine was already running and serves the panels
        }
        let log = home().map(|h| h.join(".sc-eng-team").join("engine.log")).map(|p| p.display().to_string()).unwrap_or_default();
        app.set_status(format!("The engineering engine stopped ({status}); the Engineering panels stay empty. Its log: {log}"), true);
    }
}

/// The app is quitting.
pub fn shutdown(app: &mut SolveApp) {
    #[cfg(not(target_arch = "wasm32"))]
    stop_engine(&mut app.mechatronics);
    let _ = app;
}

/// The newest panel file the engine wrote; when it moves on, show the panels again.
#[cfg(not(target_arch = "wasm32"))]
fn watch_panels(app: &mut SolveApp) {
    let Some(dir) = bridge_dir().map(|b| b.join("panels")) else { return };
    let newest = std::fs::read_dir(&dir)
        .ok()
        .into_iter()
        .flatten()
        .filter_map(|e| e.ok())
        .filter(|e| e.path().extension().is_some_and(|x| x == "tsv"))
        .filter_map(|e| e.metadata().ok()?.modified().ok())
        .max();
    let Some(newest) = newest else { return };
    // The first data the engine wrote, and every change after: show the panels again. Until the
    // workspaces are registered (just after install) keep trying.
    if app.mechatronics.panels_seen.is_none_or(|s| s < newest) && crate::plugin_workspaces::refresh_plugin(app, PLUGIN_ID) {
        app.mechatronics.panels_seen = Some(newest);
    }
}
