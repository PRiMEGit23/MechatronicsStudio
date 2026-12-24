//! `mstudio-mcp`: the stdio MCP server AI apps (Claude Code, LM Studio) start to use the running
//! Mechatronics Studio. It serves the same tools as `mstudio-cli mcp`, bridged to the app's
//! control channel, and reads `%APPDATA%\MechatronicsStudio\control.json` (port and token) again
//! on every request, so it survives the app restarting or moving to another port. While the app
//! is closed it stays connected and each tool call says so. Its notes go to
//! `%APPDATA%\MechatronicsStudio\logs\mcp-bridge.log`, never to stdout (the protocol's).
//!
//! `mstudio-mcp --doctor` checks control.json, the socket, the token and both clients' entries;
//! `mstudio-mcp --setup` writes the entries (as Preferences > Add Mechatronics Studio to AI apps).

use std::io::{BufRead, BufReader, Read, Write};
use std::net::{SocketAddr, TcpStream};
use std::path::{Path, PathBuf};
use std::process::{Command, ExitCode, Stdio};
use std::sync::Arc;
use std::sync::atomic::AtomicBool;
use std::time::Duration;

use mstudio_engine::control_auth;
use mstudio_engine::schema::ParamCheck;
use mstudio_mcp::{Backend, BatchCallError, ChangeEvent, DesignState, ProgressReporter, Remote, SubscribeOutcome};
use serde_json::{Value, json};

/// What every tool call says while the app is closed.
const NOT_RUNNING: &str = "Mechatronics Studio not running \u{2014} open it and retry";
/// How the shared bridge's errors start when nothing listens on the port.
const NO_APP: &str = "no Mechatronics Studio app is listening";
/// The log is started again (the old one kept as `.old`) once it passes this size.
const LOG_LIMIT: u64 = 1 << 20;

fn main() -> ExitCode {
    let args: Vec<String> = std::env::args().skip(1).collect();
    match args.first().map(String::as_str) {
        None => launch(),
        Some("--serve") => serve(),
        Some("--doctor") => doctor(),
        Some("--setup") => setup(),
        Some("--version" | "-V") => {
            println!("mstudio-mcp {}", env!("CARGO_PKG_VERSION"));
            ExitCode::SUCCESS
        }
        Some("--help" | "-h") => {
            println!(
                "mstudio-mcp: Mechatronics Studio's MCP server for AI apps (stdio).\n\n\
                 mstudio-mcp            serve MCP on stdin/stdout, bridged to the running app\n\
                 mstudio-mcp --doctor   check control.json, the app, its token and the AI apps' entries\n\
                 mstudio-mcp --setup    add this server to Claude Code and LM Studio"
            );
            ExitCode::SUCCESS
        }
        Some(other) => {
            mstudio_engine::note!("mstudio-mcp: unknown option `{other}` (try --help)");
            ExitCode::from(2)
        }
    }
}

// ---------------------------------------------------------------------------------------------
// Logging: the server runs as a child whose stderr is the log file.

fn log_path() -> Option<PathBuf> {
    Some(control_auth::settings_dir()?.join("logs").join("mcp-bridge.log"))
}

fn open_log() -> Option<std::fs::File> {
    let path = log_path()?;
    std::fs::create_dir_all(path.parent()?).ok()?;
    if std::fs::metadata(&path).is_ok_and(|m| m.len() > LOG_LIMIT) {
        let _ = std::fs::rename(&path, path.with_extension("log.old"));
    }
    let mut f = std::fs::OpenOptions::new().create(true).append(true).open(&path).ok()?;
    let now = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(0, |d| d.as_secs());
    let _ = writeln!(f, "{} mstudio-mcp {} started (pid {})", mstudio_engine::crash::utc(now), env!("CARGO_PKG_VERSION"), std::process::id());
    Some(f)
}

/// Run the server as a child of this process with stdin and stdout passed through and stderr
/// going to the log, so nothing but protocol reaches the client and every note is kept.
fn launch() -> ExitCode {
    let (Ok(exe), Some(log)) = (std::env::current_exe(), open_log()) else { return serve() };
    let mut cmd = Command::new(exe);
    cmd.arg("--serve").stdin(Stdio::inherit()).stdout(Stdio::inherit()).stderr(Stdio::from(log));
    match cmd.status() {
        Ok(status) => ExitCode::from(status.code().and_then(|c| u8::try_from(c).ok()).unwrap_or(1)),
        Err(_) => serve(),
    }
}

fn serve() -> ExitCode {
    mstudio_engine_app::install();
    let options = match mstudio_mcp::Options::from_args_and_env(&[]) {
        Ok(o) => o,
        Err(e) => {
            mstudio_engine::note!("mstudio-mcp: {e}");
            return ExitCode::FAILURE;
        }
    };
    let scope = mstudio_mcp::agent_scope(Vec::<PathBuf>::new());
    match target() {
        Some((port, _)) => mstudio_engine::note!("mstudio-mcp: serving; the app was last on 127.0.0.1:{port}"),
        None => mstudio_engine::note!("mstudio-mcp: serving; no control.json yet (open Mechatronics Studio)"),
    }
    let stdin = BufReader::new(std::io::stdin());
    let out =
        mstudio_mcp::Server::new(Box::new(Follow::default())).with_path_scope(Some(scope)).with_options(options).serve(stdin, std::io::stdout());
    mstudio_mcp::cleanup_scratch_dir();
    match out {
        Ok(()) => {
            mstudio_engine::note!("mstudio-mcp: client closed the connection");
            ExitCode::SUCCESS
        }
        Err(e) => {
            mstudio_engine::note!("mstudio-mcp: {e}");
            ExitCode::FAILURE
        }
    }
}

// ---------------------------------------------------------------------------------------------
// The backend: a `Remote` to wherever control.json says the app is, made again when that changes.

/// Where the app is: control.json's port and token, else (an app from before control.json) the
/// discovery file's port with the token found in its token file.
fn target() -> Option<(u16, Option<String>)> {
    if let Some(c) = control_auth::read_control_json() {
        return Some((c.port, Some(c.token)));
    }
    control_auth::APP.read_current_port().map(|p| (p, None))
}

struct Bridge {
    port: u16,
    token: Option<String>,
    remote: Remote,
}

#[derive(Default)]
struct Follow {
    current: Option<Bridge>,
}

impl Follow {
    /// The bridge to the app as control.json names it now.
    fn remote(&mut self) -> Option<&mut Remote> {
        let Some((port, token)) = target() else {
            self.current = None;
            return None;
        };
        if !self.current.as_ref().is_some_and(|b| b.port == port && b.token == token) {
            mstudio_engine::note!("mstudio-mcp: bridging to 127.0.0.1:{port}");
            let remote = Remote::new(&format!("127.0.0.1:{port}"), token.as_deref());
            self.current = Some(Bridge { port, token, remote });
        }
        self.current.as_mut().map(|b| &mut b.remote)
    }
}

/// The shared bridge's errors in plain words: a closed app says [`NOT_RUNNING`].
fn plain(e: String) -> String {
    if e.starts_with(NO_APP) {
        mstudio_engine::note!("mstudio-mcp: {e}");
        NOT_RUNNING.to_string()
    } else if e.contains("unauthorized") {
        format!("{e}; restart Mechatronics Studio so it writes control.json again, or run `mstudio-mcp --doctor`")
    } else {
        e
    }
}

impl Backend for Follow {
    fn call(&mut self, method: &str, params: Value) -> Result<Value, String> {
        self.remote().ok_or_else(|| NOT_RUNNING.to_string())?.call(method, params).map_err(plain)
    }
    fn call_batch(&mut self, params: Value) -> Result<Value, BatchCallError> {
        let Some(r) = self.remote() else { return Err(BatchCallError::AppRefused(NOT_RUNNING.into())) };
        r.call_batch(params).map_err(|e| match e {
            BatchCallError::AppRefused(m) => BatchCallError::AppRefused(plain(m)),
            BatchCallError::Transport(m) => BatchCallError::Transport(plain(m)),
        })
    }
    fn supports_plugin_tools(&mut self) -> bool {
        self.remote().is_some_and(|r| r.supports_plugin_tools())
    }
    fn has_ui(&self) -> bool {
        true
    }
    fn describe(&self) -> String {
        match &self.current {
            Some(b) => b.remote.describe(),
            None => "connected to the Mechatronics Studio app once it runs (the user watches the viewport); it is not running now, \
                     so tool calls say so until it is opened"
                .into(),
        }
    }
    fn param_check(&self) -> ParamCheck {
        ParamCheck::Off
    }
    fn app_options(&mut self) -> Result<Option<Value>, String> {
        self.remote().ok_or_else(|| NOT_RUNNING.to_string())?.app_options().map_err(plain)
    }
    fn side_channel(&self) -> Option<Remote> {
        self.current.as_ref().and_then(|b| b.remote.side_channel())
    }
    fn set_progress(&mut self, progress: Option<ProgressReporter>) {
        if let Some(r) = self.remote() {
            r.set_progress(progress);
        }
    }
    fn set_cancel_flag(&mut self, cancel: Option<Arc<AtomicBool>>) {
        if let Some(r) = self.remote() {
            r.set_cancel_flag(cancel);
        }
    }
    fn design_state(&mut self) -> Option<DesignState> {
        self.remote()?.design_state()
    }
    fn subscribe_changes(&mut self, on_event: Box<dyn FnMut(ChangeEvent) + Send>) -> SubscribeOutcome {
        match self.remote() {
            Some(r) => r.subscribe_changes(on_event),
            None => SubscribeOutcome::Unavailable,
        }
    }
}

// ---------------------------------------------------------------------------------------------
// --setup and --doctor.

fn setup() -> ExitCode {
    let exe = match mstudio_engine::agent_setup::current_exe() {
        Ok(e) => e,
        Err(e) => {
            mstudio_engine::note!("mstudio-mcp: {e}");
            return ExitCode::FAILURE;
        }
    };
    let env = mstudio_engine::agent_setup::Env::from_process();
    let mut ok = true;
    for client in ["claude-code", "lmstudio"] {
        match mstudio_engine::agent_setup::setup(&["--client".into(), client.into()], &env, &exe) {
            Ok((lines, fine)) => {
                ok &= fine;
                lines.iter().for_each(|l| println!("{l}"));
            }
            Err(e) => {
                ok = false;
                println!("{client}: {e}");
            }
        }
    }
    if ok { ExitCode::SUCCESS } else { ExitCode::FAILURE }
}

/// One line of the doctor's report; `fix` says what to do when it failed.
fn report(ok: bool, what: &str, fix: &str) -> bool {
    println!("[{}] {what}", if ok { " ok " } else { "FAIL" });
    if !ok && !fix.is_empty() {
        println!("       fix: {fix}");
    }
    ok
}

fn doctor() -> ExitCode {
    let mut all = true;
    let path = control_auth::control_json_path();
    let info = control_auth::read_control_json();
    let shown = path.as_ref().map_or_else(|| "(no settings folder)".to_string(), |p| p.display().to_string());
    all &= match &info {
        Some(c) => report(
            true,
            &format!(
                "control.json {shown}: port {}, token of {} characters, written by process {}",
                c.port,
                c.token.len(),
                c.pid.map_or("?".into(), |p| p.to_string())
            ),
            "",
        ),
        None => report(
            false,
            &format!("control.json {shown}: missing or unreadable"),
            "open Mechatronics Studio (a build with control.json) with Preferences > Assistant > Allow agents on; it writes the file when its control channel starts",
        ),
    };
    if let Some(p) = path.as_deref().filter(|p| p.is_file()) {
        all &= private_to_user(p);
    }
    if let Some(c) = &info {
        let addr = SocketAddr::from(([127, 0, 0, 1], c.port));
        let up = TcpStream::connect_timeout(&addr, Duration::from_secs(1)).is_ok();
        all &=
            report(up, &format!("Mechatronics Studio listening on {addr}"), "open Mechatronics Studio (tool calls say it is not running until then)");
        if up {
            all &= match ask_with_token(addr, &c.token) {
                Ok(()) => report(true, "token accepted by the app", ""),
                Err(e) => report(
                    false,
                    &format!("token refused: {e}"),
                    "restart Mechatronics Studio so it writes control.json again (an older build rotates its token each launch: rebuild)",
                ),
            };
        }
    }
    let bridge = mstudio_engine::agent_setup::current_exe().unwrap_or_default();
    let env = mstudio_engine::agent_setup::Env::from_process();
    if let Some(home) = &env.home {
        all &= check_client("Claude Code", &home.join(".claude.json"), &bridge);
        all &= check_client("LM Studio", &home.join(".lmstudio").join("mcp.json"), &bridge);
    }
    if let Some(log) = log_path() {
        println!("       log: {}", log.display());
    }
    if all { ExitCode::SUCCESS } else { ExitCode::FAILURE }
}

/// Send `control.capabilities` with `token` and read whether the app took it.
fn ask_with_token(addr: SocketAddr, token: &str) -> Result<(), String> {
    let mut s = TcpStream::connect_timeout(&addr, Duration::from_secs(1)).map_err(|e| e.to_string())?;
    let _ = s.set_read_timeout(Some(Duration::from_secs(5)));
    let msg = json!({"id": 1, "method": "control.capabilities", "token": token});
    writeln!(s, "{msg}").and_then(|()| s.flush()).map_err(|e| e.to_string())?;
    let mut line = String::new();
    BufReader::new(s).take(1 << 20).read_line(&mut line).map_err(|e| e.to_string())?;
    let v: Value = serde_json::from_str(&line).map_err(|_| "the app's reply is not JSON".to_string())?;
    match v.get("error").and_then(Value::as_str) {
        Some(e) if v.get("ok") == Some(&json!(false)) => Err(e.to_string()),
        _ => Ok(()),
    }
}

/// Whether only the current user may read `path` (Windows: every `icacls` entry is the user's).
fn private_to_user(path: &Path) -> bool {
    if !cfg!(windows) {
        return true;
    }
    let user = std::env::var("USERNAME").unwrap_or_default().to_ascii_lowercase();
    let Ok(out) = Command::new("icacls").arg(path).stderr(Stdio::null()).output() else {
        return report(false, "control.json permissions: icacls did not run", "");
    };
    let text = String::from_utf8_lossy(&out.stdout).replace(&path.display().to_string(), "");
    let entries: Vec<&str> = text.lines().map(str::trim).filter(|l| l.contains(":(")).collect();
    let others: Vec<&str> = entries.iter().copied().filter(|e| !e.to_ascii_lowercase().contains(&user)).collect();
    report(
        !entries.is_empty() && others.is_empty(),
        &format!("control.json readable only by you ({})", if others.is_empty() { "one entry".to_string() } else { others.join(", ") }),
        "delete control.json and restart Mechatronics Studio; it writes the file limited to you",
    )
}

/// Whether a command entry runs this server.
fn runs_bridge(entry: &Value) -> bool {
    entry.get("command").and_then(Value::as_str).is_some_and(|c| {
        let name = c.rsplit(['/', '\\']).next().unwrap_or(c).to_ascii_lowercase();
        name == "mstudio-mcp.exe" || name == "mstudio-mcp"
    })
}

/// Check one client's `mcpServers`: a command entry for this server whose program exists, and
/// no URL entry pointing at the app's control port (which speaks no HTTP).
fn check_client(name: &str, file: &Path, bridge: &str) -> bool {
    let fix = "run `mstudio-mcp --setup` (or turn on Preferences > Add Mechatronics Studio to AI apps), then restart the AI app";
    let Ok(text) = std::fs::read_to_string(file) else {
        return report(false, &format!("{name}: {} not found", file.display()), fix);
    };
    let Ok(v) = serde_json::from_str::<Value>(&text) else {
        return report(false, &format!("{name}: {} is not valid JSON", file.display()), "fix the file by hand; setup leaves broken files alone");
    };
    let servers = v.get("mcpServers").and_then(Value::as_object);
    let ours: Vec<(&String, &Value)> = servers.into_iter().flatten().filter(|(_, e)| runs_bridge(e)).collect();
    let urls: Vec<&String> =
        servers.into_iter().flatten().filter(|(_, e)| mstudio_engine::agent_setup::is_control_url_entry(e)).map(|(k, _)| k).collect();
    let mut ok = match ours.first() {
        Some((key, e)) => {
            let cmd = e.get("command").and_then(Value::as_str).unwrap_or_default();
            let exists = Path::new(cmd).is_file();
            let same = bridge.is_empty() || cmd.eq_ignore_ascii_case(bridge);
            report(
                exists && same,
                &format!("{name}: entry `{key}` runs {cmd}{}", if exists { "" } else { " (missing)" }),
                if same { fix } else { "this is not the mstudio-mcp you ran; run `mstudio-mcp --setup` from the one to use" },
            )
        }
        None => report(false, &format!("{name}: no mstudio-mcp entry in {}", file.display()), fix),
    };
    if !urls.is_empty() {
        ok &= report(
            false,
            &format!(
                "{name}: URL entries for the control port, which is not an MCP server: {}",
                urls.iter().map(|s| s.as_str()).collect::<Vec<_>>().join(", ")
            ),
            fix,
        );
    }
    ok
}
