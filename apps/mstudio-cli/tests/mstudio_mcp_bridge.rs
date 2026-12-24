//! `mstudio-mcp`, the bridge AI apps start: it keeps serving while Mechatronics Studio is closed,
//! and finds the app again after a restart on another port, from `control.json` alone.
#![cfg(windows)]

use std::io::{BufRead, BufReader, Write};
use std::net::{TcpListener, TcpStream};
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::Arc;
use std::sync::atomic::{AtomicBool, Ordering};

use serde_json::{Value, json};

/// A stand-in for the app's control channel, answering calls that carry `token` until stopped.
struct App {
    port: u16,
    stop: Arc<AtomicBool>,
    thread: Option<std::thread::JoinHandle<()>>,
}

impl App {
    fn start(name: &'static str, token: &str) -> App {
        let listener = TcpListener::bind("127.0.0.1:0").unwrap();
        let port = listener.local_addr().unwrap().port();
        let (stop, token) = (Arc::new(AtomicBool::new(false)), token.to_string());
        let stopped = stop.clone();
        let thread = std::thread::spawn(move || {
            let mut open: Vec<(TcpStream, std::thread::JoinHandle<()>)> = Vec::new();
            for stream in listener.incoming() {
                if stopped.load(Ordering::SeqCst) {
                    break;
                }
                let stream = stream.unwrap();
                let (kept, token) = (stream.try_clone().unwrap(), token.clone());
                open.push((kept, std::thread::spawn(move || answer(&stream, name, &token))));
            }
            for (stream, worker) in open {
                let _ = stream.shutdown(std::net::Shutdown::Both);
                worker.join().unwrap();
            }
        });
        App { port, stop, thread: Some(thread) }
    }

    /// Quit the app: its port closes and its connections drop.
    fn quit(mut self) {
        self.stop.store(true, Ordering::SeqCst);
        let _ = TcpStream::connect(("127.0.0.1", self.port));
        self.thread.take().unwrap().join().unwrap();
    }
}

fn answer(stream: &TcpStream, name: &str, token: &str) {
    for line in BufReader::new(stream.try_clone().unwrap()).lines() {
        let Ok(line) = line else { return };
        let req: Value = serde_json::from_str(&line).unwrap();
        let reply = if req["token"] != json!(token) {
            json!({"id": req["id"], "ok": false, "error": "unauthorized: wrong token"})
        } else if req["method"] == "mcp.options" {
            json!({"id": req["id"], "ok": true, "result": {"compact": false}})
        } else {
            json!({"id": req["id"], "ok": true, "result": {"bodies": [], "answered_by": name}})
        };
        let mut out = stream;
        if writeln!(out, "{reply}").is_err() {
            return;
        }
    }
}

fn home(name: &str) -> PathBuf {
    let dir = std::env::temp_dir().join(format!("mstudio-bridge-{name}-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(dir.join("MechatronicsStudio")).unwrap();
    dir
}

fn bridge(home: &Path) -> Command {
    let mut c = Command::new(env!("CARGO_BIN_EXE_mstudio-mcp"));
    c.env("APPDATA", home)
        .env("LOCALAPPDATA", home)
        .env("USERPROFILE", home)
        .env("HOME", home)
        .env("MSTUDIO_CONTROL_DIR", home.join("control"))
        .env_remove("MSTUDIO_CONTROL_TOKEN");
    c
}

fn control_json(home: &Path, port: u16, token: &str) {
    std::fs::write(home.join("MechatronicsStudio/control.json"), json!({"port": port, "token": token, "pid": 1}).to_string()).unwrap();
}

#[test]
fn one_bridge_serves_across_app_restarts_on_other_ports() {
    let home = home("restart");
    let mut child = bridge(&home).stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::null()).spawn().unwrap();
    let mut stdin = child.stdin.take().unwrap();
    let mut stdout = BufReader::new(child.stdout.take().unwrap());
    let mut id = 0;
    let mut ask = |method: &str, params: Value| -> Value {
        id += 1;
        writeln!(stdin, "{}", json!({"jsonrpc": "2.0", "id": id, "method": method, "params": params})).unwrap();
        loop {
            let mut line = String::new();
            assert!(stdout.read_line(&mut line).unwrap() > 0, "the bridge closed the connection");
            let v: Value = serde_json::from_str(&line).unwrap_or_else(|e| panic!("only protocol on stdout: {e}: {line:?}"));
            // Notifications (a changed tool list) carry no id.
            if v["id"] == json!(id) {
                return v;
            }
        }
    };
    let mut measure = || {
        let r = ask("tools/call", json!({"name": "measure", "arguments": {}}));
        (r["result"]["isError"] == json!(true), r["result"]["content"][0]["text"].as_str().unwrap_or_default().to_string())
    };

    // Before the app ever ran (no control.json) every call says so, and the bridge stays up.
    let (failed, text) = measure();
    assert!(failed && text.contains("not running"), "{text}");

    let first = App::start("first", &"ab".repeat(32));
    control_json(&home, first.port, &"ab".repeat(32));
    let (failed, text) = measure();
    assert!(!failed && text.contains("first"), "{text}");

    // The app quits: the next calls say it is not running (the first may find the connection cut).
    first.quit();
    let _ = measure();
    let (failed, text) = measure();
    assert!(failed && text.contains("not running"), "{text}");

    // It comes back on another port with another token; the same bridge follows it.
    let second = App::start("second", &"cd".repeat(32));
    control_json(&home, second.port, &"cd".repeat(32));
    let (failed, text) = measure();
    assert!(!failed && text.contains("second"), "{text}");

    drop(measure);
    drop(ask);
    drop(stdin);
    assert!(child.wait().unwrap().success());
    second.quit();
    let log = std::fs::read_to_string(home.join("MechatronicsStudio/logs/mcp-bridge.log")).unwrap();
    assert!(log.contains("bridging to") && !log.contains(&"ab".repeat(32)) && !log.contains(&"cd".repeat(32)), "{log}");
    let _ = std::fs::remove_dir_all(&home);
}

#[test]
fn doctor_names_what_is_wrong_and_never_shows_the_token() {
    let home = home("doctor");
    let run = |home: &Path| {
        let out = bridge(home).arg("--doctor").output().unwrap();
        (out.status.success(), String::from_utf8_lossy(&out.stdout).into_owned())
    };
    let (ok, text) = run(&home);
    assert!(!ok && text.contains("[FAIL] control.json") && text.contains("fix: open Mechatronics Studio"), "{text}");

    let token = "ef".repeat(32);
    let app = App::start("app", &token);
    control_json(&home, app.port, &token);
    let (_, text) = run(&home);
    assert!(text.contains("[ ok ] Mechatronics Studio listening") && text.contains("[ ok ] token accepted"), "{text}");
    assert!(!text.contains(&token), "{text}");

    control_json(&home, app.port, &"01".repeat(32));
    let (ok, text) = run(&home);
    assert!(!ok && text.contains("[FAIL] token refused"), "{text}");
    app.quit();
    let _ = std::fs::remove_dir_all(&home);
}

/// `--setup` adds the bridge to Claude Code and LM Studio, keeps what else is there, and leaves a
/// file it can't read alone.
#[test]
fn setup_writes_both_clients_safely() {
    let home = home("setup");
    std::fs::create_dir_all(home.join(".lmstudio")).unwrap();
    let claude = r#"{"numStartups": 3, "mcpServers": {"other": {"command": "o"}}}"#;
    std::fs::write(home.join(".claude.json"), claude).unwrap();
    std::fs::write(home.join(".lmstudio/mcp.json"), r#"{"mcpServers": {"team": {"command": "t"}}}"#).unwrap();
    let out = bridge(&home).arg("--setup").output().unwrap();
    assert!(out.status.success(), "{}", String::from_utf8_lossy(&out.stdout));
    for (file, other) in [(".claude.json", "other"), (".lmstudio/mcp.json", "team")] {
        let v: Value = serde_json::from_str(&std::fs::read_to_string(home.join(file)).unwrap()).unwrap();
        assert!(v["mcpServers"][other].is_object(), "{file}: {v}");
        assert!(v["mcpServers"]["mechatronics-studio"]["command"].as_str().unwrap().contains("mstudio-mcp"), "{file}: {v}");
        assert!(home.join(format!("{file}.bak")).is_file(), "{file} is backed up");
    }
    std::fs::write(home.join(".lmstudio/mcp.json"), "{ broken").unwrap();
    assert!(!bridge(&home).arg("--setup").output().unwrap().status.success());
    assert_eq!(std::fs::read_to_string(home.join(".lmstudio/mcp.json")).unwrap(), "{ broken");
    let _ = std::fs::remove_dir_all(&home);
}
