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
//! At start-up, after the first frames: the team is added to the Assistant's agents and made the
//! default; the parts library opens on the bundled parts; the engine is started, and stopped with
//! the app. The engineering panels themselves are native (`mech_panels.rs`, opened from the
//! ENGINEERING ribbon tab). Earlier versions installed them as a plugin; that is removed.
//! Best effort, like `ai_connect`: nothing here can fail the launch; problems go to the status bar.

use crate::SolveApp;
use std::path::{Path, PathBuf};

pub const PLUGIN_ID: &str = "mechatronics";
const AGENT_ID: &str = "mechatronics-team";
const AGENT_NAME: &str = "Mechatronics engineering team";

#[derive(Default)]
pub struct State {
    armed: bool,
    /// The native engineering panels' state.
    pub ui: crate::mech_panels::UiState,
    install_done: bool,
    agent_done: bool,
    #[cfg(not(target_arch = "wasm32"))]
    engine: Option<std::process::Child>,
    engine_tried: bool,
    /// The first-start window.
    #[cfg(not(target_arch = "wasm32"))]
    pub setup: crate::mech_setup::State,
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
    Some(home()?.join("mstudio-team").join("bridge"))
}

pub(crate) fn python(bundle: &Path, windowless: bool) -> PathBuf {
    let own = bundle.join("python").join(if windowless { "pythonw.exe" } else { "python.exe" });
    if own.exists() {
        return own;
    }
    PathBuf::from(if cfg!(windows) { "python" } else { "python3" })
}

/// Start everything for this run (the desktop app's normal launch only).
pub fn begin(app: &mut SolveApp) {
    crate::mech_icons::install();
    app.mechatronics.armed = !cfg!(target_arch = "wasm32") && bundle_dir().is_some();
}

/// Every frame: finish setting up, then watch for the engine's results.
pub fn tick(app: &mut SolveApp, ctx: &egui::Context) {
    let _ = ctx;
    crate::mech_prompt::frame_start(app);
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
            register_lmstudio(&bundle);
        }
        if !app.mechatronics.engine_tried {
            app.mechatronics.engine_tried = true;
            if let Err(e) = start_engine(app, &bundle) {
                app.set_status(format!("Mechatronics engine did not start: {e}"), true);
            }
        }
        if !app.mechatronics.install_done && !crate::plugins::busy(app) {
            app.mechatronics.install_done = true;
            prepare_bridge();
            remove_old_plugin(app);
            default_parts_library(app);
        }
        if app.mechatronics.install_done {
            crate::mech_setup::first_start(app, ctx);
        }
        crate::mech_panels::tick(app);
        run_engine_commands(app);
        check_engine(app);
    }
}

/// What the engine may ask the app to do on the open design: lay, change and read cable routes,
/// place the meshes it makes (wires, stress plots) and read the selection and the bodies' extents.
/// Nothing that writes files, runs programs or changes settings.
const ENGINE_COMMANDS: &[&str] = &[
    "route.create",
    "route.edit",
    "route.delete",
    "route.list",
    "file.insert_mesh",
    "component.delete",
    "occurrence.move",
    "selection.get",
    "inspect.measure",
    "document.inspect",
    "appearance.assign",
    "file.insert_step",
];

/// A file the engine asks the app to read must be one it wrote in its exchange folder.
fn inside_bridge(params: &serde_json::Value) -> bool {
    let (Some(path), Some(bridge)) = (params.get("path").and_then(|v| v.as_str()), bridge_dir()) else { return true };
    let canon = |p: &Path| std::fs::canonicalize(p).unwrap_or_else(|_| p.to_path_buf());
    canon(Path::new(path)).starts_with(canon(&bridge))
}

/// Requests the engine left in `<bridge>/app/requests` (`{"id", "commands": [{"command", "params"}]}`),
/// run in order on the open design; the replies go to `<bridge>/app/replies/<id>.json`.
#[cfg(not(target_arch = "wasm32"))]
fn run_engine_commands(app: &mut SolveApp) {
    let Some(dir) = bridge_dir().map(|b| b.join("app")) else { return };
    let Ok(entries) = std::fs::read_dir(dir.join("requests")) else { return };
    let mut files: Vec<PathBuf> = entries.filter_map(|e| e.ok()).map(|e| e.path()).filter(|p| p.extension().is_some_and(|x| x == "json")).collect();
    files.sort();
    for file in files.into_iter().take(4) {
        let text = std::fs::read_to_string(&file).unwrap_or_default();
        let _ = std::fs::remove_file(&file);
        let Ok(req) = serde_json::from_str::<serde_json::Value>(&text) else { continue };
        let id: String =
            req.get("id").and_then(|v| v.as_str()).unwrap_or("reply").chars().filter(|c| c.is_ascii_alphanumeric() || *c == '-').collect();
        let mut results = Vec::new();
        for step in req.get("commands").and_then(|v| v.as_array()).into_iter().flatten() {
            let command = step.get("command").and_then(|v| v.as_str()).unwrap_or_default();
            let params = step.get("params").cloned().unwrap_or_else(|| serde_json::json!({}));
            let result = if ENGINE_COMMANDS.iter().any(|c| c.eq_ignore_ascii_case(command)) && inside_bridge(&params) {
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

/// The engine's exchange folder and its subfolders.
#[cfg(not(target_arch = "wasm32"))]
fn prepare_bridge() {
    if let Some(bridge) = bridge_dir() {
        for sub in ["", "outbox", "results", "panels", "pre", "requests", "app/requests", "app/replies"] {
            let _ = std::fs::create_dir_all(bridge.join(sub));
        }
    }
}

/// Earlier versions put the engineering panels in a plugin; the native panels replace it.
#[cfg(not(target_arch = "wasm32"))]
fn remove_old_plugin(app: &mut SolveApp) {
    let installed = mstudio_engine::recovery::data_dir().is_some_and(|d| d.join("plugins").join(PLUGIN_ID).is_dir());
    if installed {
        let _ = crate::plugins::start_package(app, "plugin.remove", serde_json::json!({"id": PLUGIN_ID}), crate::plugins::PackageAction::Remove);
    }
}

/// The bundled parts (boards, modules, motors, connectors …) as a folder of STEP files.
pub fn parts_folder() -> Option<PathBuf> {
    let dir = bundle_dir()?.join("library");
    dir.is_dir().then_some(dir)
}

/// The parts library shows the bundled parts until the person picks another folder.
#[cfg(not(target_arch = "wasm32"))]
fn default_parts_library(app: &mut SolveApp) {
    let Some(dir) = parts_folder() else { return };
    let current = app.preferences.library_folder.trim().to_owned();
    if current.is_empty() || !Path::new(&current).is_dir() {
        app.preferences.library_folder = dir.to_string_lossy().into_owned();
        app.preferences.library_subfolder.clear();
    }
}

/// ENGINEERING › Parts Library: show the library on the bundled parts.
pub fn open_parts_library(app: &mut SolveApp) {
    if let Some(dir) = parts_folder()
        && !Path::new(&app.preferences.library_folder).starts_with(&dir)
    {
        app.preferences.library_folder = dir.to_string_lossy().into_owned();
        app.preferences.library_subfolder.clear();
    }
    app.preferences.library_open = true;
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
    if let Some(root) = home().map(|h| h.join("mstudio-team")) {
        let _ = std::fs::create_dir_all(&root);
        let root = root.to_string_lossy().into_owned();
        if !prefs.agent_allowed_paths.iter().any(|p| p == &root) {
            prefs.agent_allowed_paths.push(root);
        }
    }
}

/// The same team in LM Studio's own chat: `mstudio_team setup-lmstudio` adds the
/// "mechatronics-team" MCP server to LM Studio's mcp.json (a backup first, other servers kept,
/// nothing written when it is already there). Runs hidden; it never holds up the app.
#[cfg(not(target_arch = "wasm32"))]
fn register_lmstudio(bundle: &Path) {
    let mut cmd = std::process::Command::new(python(bundle, false));
    cmd.args(["-m", "mstudio_team", "setup-lmstudio", "--quiet"]).current_dir(bundle.join("app"));
    cmd.stdin(std::process::Stdio::null()).stdout(std::process::Stdio::null()).stderr(std::process::Stdio::null());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x0800_0000); // CREATE_NO_WINDOW
    }
    if let Ok(child) = cmd.spawn() {
        // Reap it off the window thread so no zombie is left behind.
        std::thread::spawn(move || {
            let mut child = child;
            let _ = child.wait();
        });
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
        let log = home().map(|h| h.join(".mstudio-team").join("engine.log")).map(|p| p.display().to_string()).unwrap_or_default();
        app.set_status(format!("The engineering engine stopped ({status}); the Engineering panels stay empty. Its log: {log}"), true);
    }
}

/// The app is quitting.
pub fn shutdown(app: &mut SolveApp) {
    #[cfg(not(target_arch = "wasm32"))]
    stop_engine(&mut app.mechatronics);
    let _ = app;
}
