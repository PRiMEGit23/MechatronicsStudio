//! The first-start window: what stays on this computer, and whether the AI team can work.
//!
//! The checks are the team's own (`python -m mstudio_team doctor --json`), run off the window thread
//! and shown one by one as they finish: the model server, the loaded model, tool calling, the team
//! server, the MCP bridge into the open design, and the team in LM Studio's chat. It opens by itself
//! at the first start only; Help › Set up the AI team… and Settings › Privacy open it again.

use std::sync::mpsc::{Receiver, TryRecvError};

use serde::Deserialize;

use crate::ui_kit::type_face::RichTextExt as _;
use crate::{SolveApp, ui_kit};
use mstudio_theme::Tokens;

const LMSTUDIO_URL: &str = "https://lmstudio.ai";

/// One line of `doctor --json`.
#[derive(Clone, Debug, Default, Deserialize, PartialEq)]
#[serde(default)]
pub struct Check {
    pub id: String,
    pub ok: bool,
    pub what: String,
    pub detail: String,
    pub fix: String,
    /// The model server's check: whether LM Studio is on this computer.
    pub installed: Option<bool>,
}

#[derive(Default)]
pub struct State {
    pub open: bool,
    pub checks: Vec<Check>,
    /// The running checks; none: finished or never started.
    running: Option<Receiver<Result<Check, String>>>,
    error: Option<String>,
}

/// Open the window and run the checks.
pub fn open(app: &mut SolveApp, ctx: &egui::Context) {
    app.mechatronics.setup.open = true;
    run_checks(app, ctx, false);
}

/// At the first start with the bundled team, once the app is up.
pub fn first_start(app: &mut SolveApp, ctx: &egui::Context) {
    if !app.preferences.setup_seen && !app.mechatronics.setup.open {
        open(app, ctx);
    }
}

/// Run the checks again; `add_to_lmstudio` puts the team into LM Studio's chat first.
fn run_checks(app: &mut SolveApp, ctx: &egui::Context, add_to_lmstudio: bool) {
    if app.mechatronics.setup.running.is_some() {
        return;
    }
    app.mechatronics.setup.checks.clear();
    app.mechatronics.setup.error = None;
    let Some(bundle) = crate::mechatronics::bundle_dir() else {
        app.mechatronics.setup.error = Some(tr!("setup.no_bundle").to_owned());
        return;
    };
    // The team's way into the design opens with its chat, so the bridge check needs it started.
    use crate::agent_chat::State as Chat;
    if !matches!(app.agent_chat.state(), Chat::Starting | Chat::Ready | Chat::Busy) {
        crate::agent_chat::connect(app, ctx);
    }
    let (tx, rx) = std::sync::mpsc::channel();
    let wake = ctx.clone();
    let spawned = std::thread::Builder::new().name("team setup checks".into()).spawn(move || {
        if add_to_lmstudio {
            let _ = command(&bundle, &["setup-lmstudio", "--quiet"]).output();
        }
        if let Err(error) = stream(command(&bundle, &["doctor", "--json", "--wait-app"]), |check| {
            wake.request_repaint();
            tx.send(Ok(check)).is_ok()
        }) {
            let _ = tx.send(Err(error));
        }
        drop(tx);
        wake.request_repaint();
    });
    match spawned {
        Ok(_) => app.mechatronics.setup.running = Some(rx),
        Err(e) => app.mechatronics.setup.error = Some(e.to_string()),
    }
}

fn command(bundle: &std::path::Path, args: &[&str]) -> std::process::Command {
    let mut cmd = std::process::Command::new(crate::mechatronics::python(bundle, false));
    cmd.args(["-m", "mstudio_team"]).args(args).current_dir(bundle.join("app"));
    cmd.stdin(std::process::Stdio::null()).stderr(std::process::Stdio::null());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x0800_0000); // CREATE_NO_WINDOW
    }
    cmd
}

/// Each check as its line arrives; stops the program when nobody listens any more.
fn stream(mut cmd: std::process::Command, mut found: impl FnMut(Check) -> bool) -> Result<(), String> {
    use std::io::BufRead;
    let mut child = cmd.stdout(std::process::Stdio::piped()).spawn().map_err(|e| e.to_string())?;
    let mut any = false;
    if let Some(out) = child.stdout.take() {
        for line in std::io::BufReader::new(out).lines().map_while(Result::ok) {
            let Ok(check) = serde_json::from_str::<Check>(&line) else { continue };
            any = true;
            if !found(check) {
                let _ = child.kill();
                break;
            }
        }
    }
    let _ = child.wait();
    if any { Ok(()) } else { Err(tr!("setup.checks_failed").to_owned()) }
}

fn poll(state: &mut State) {
    loop {
        let Some(rx) = &state.running else { return };
        match rx.try_recv() {
            Ok(Ok(check)) => state.checks.push(check),
            Ok(Err(error)) => state.error = Some(error),
            Err(TryRecvError::Empty) => return,
            Err(TryRecvError::Disconnected) => state.running = None,
        }
    }
}

/// The button that helps with a failed check: its text, and what it does.
#[derive(Clone, Copy, Debug, PartialEq)]
enum Help {
    GetLmStudio,
    AddToChat,
}

fn help(check: &Check) -> Option<(Help, &'static str)> {
    match (check.ok, check.id.as_str(), check.installed) {
        (false, "server", Some(false)) => Some((Help::GetLmStudio, tr!("setup.get_lmstudio"))),
        (false, "chat", _) if check.fix.starts_with("python ") => Some((Help::AddToChat, tr!("setup.add_to_chat"))),
        _ => None,
    }
}

/// The window, when it is open.
pub fn show(app: &mut SolveApp, ctx: &egui::Context) {
    if !app.mechatronics.setup.open {
        return;
    }
    poll(&mut app.mechatronics.setup);
    let busy = app.mechatronics.setup.running.is_some();
    let state = &app.mechatronics.setup;
    let mut wanted = None;
    let (closed, action) = ui_kit::Window::new(egui::Id::unique("mech_setup"), "assistant", tr!("setup.title"))
        .cards(2.0)
        .actions(tr!("setup.done"), "", Some(tr!("setup.check_again")))
        .apply_enabled(!busy)
        .show(ctx, true, |ui| {
            let t = Tokens::get();
            ui.spacing_mut().item_spacing.y = t.space_8;
            ui_kit::text(ui, tr!("privacy.local"), ui_kit::Text::Heading("setup_privacy"));
            ui_kit::text(ui, tr!("privacy.asked"), ui_kit::Text::Hint("setup_privacy_asked"));
            ui_kit::text(ui, tr!("setup.beta"), ui_kit::Text::Hint("setup_beta"));
            ui_kit::divider(ui, "setup_checks");
            ui_kit::text(ui, tr!("setup.checks"), ui_kit::Text::Heading("setup_checks"));
            for check in &state.checks {
                if let Some(help) = row(ui, check) {
                    wanted = Some(help);
                }
            }
            if let Some(error) = &state.error {
                ui_kit::text(ui, error, ui_kit::Text::Error("setup_error"));
            } else if busy {
                ui.horizontal(|ui| {
                    ui.spinner();
                    ui.label(egui::RichText::new(tr!("setup.checking")).color(t.text_dim));
                });
            } else if state.checks.iter().any(|c| !c.ok) {
                ui_kit::text(ui, tr!("setup.later"), ui_kit::Text::Hint("setup_later"));
            } else if !state.checks.is_empty() {
                ui_kit::text(ui, tr!("setup.all_good"), ui_kit::Text::Hint("setup_all_good"));
            }
        });
    match wanted {
        Some(Help::GetLmStudio) => crate::links::open(ctx, LMSTUDIO_URL),
        Some(Help::AddToChat) => run_checks(app, ctx, true),
        None => {}
    }
    if action == ui_kit::Action::Apply {
        run_checks(app, ctx, false);
    } else if closed || action != ui_kit::Action::None {
        app.mechatronics.setup.open = false;
        // Closing it stops checks that still run: nobody reads them.
        app.mechatronics.setup.running = None;
        app.preferences.setup_seen = true;
    }
}

fn row(ui: &mut egui::Ui, check: &Check) -> Option<Help> {
    let t = Tokens::get();
    let mut wanted = None;
    ui.horizontal_wrapped(|ui| {
        let (word, tone) =
            if check.ok { (tr!("setup.ok"), ui_kit::AssistantTone::Success) } else { (tr!("setup.fix"), ui_kit::AssistantTone::Error) };
        ui_kit::assistant_badge(ui, word, tone);
        ui.label(egui::RichText::new(&check.what).semibold().color(t.text));
        ui.label(egui::RichText::new(&check.detail).color(t.text_dim));
    });
    let help = help(check);
    if !check.fix.is_empty() && !matches!(help, Some((Help::AddToChat, _))) {
        ui.add(egui::Label::new(egui::RichText::new(&check.fix).color(t.text)).wrap());
    }
    if let Some((what, label)) = help {
        let b = ui_kit::button(ui, label, ui_kit::Button::Normal);
        crate::scenario::publish_target(&format!("setup:help:{}", check.id), b.rect);
        if b.clicked() {
            wanted = Some(what);
        }
    }
    wanted
}

#[cfg(test)]
mod tests {
    use super::*;

    fn check(id: &str, ok: bool) -> Check {
        Check { id: id.into(), ok, what: id.into(), fix: if ok { String::new() } else { "Do this.".into() }, ..Default::default() }
    }

    #[test]
    fn the_doctors_lines_are_read_and_a_missing_lm_studio_offers_its_page() {
        let line =
            r#"{"id": "server", "ok": false, "what": "Model server", "detail": "LM Studio was not found", "fix": "Install it.", "installed": false}"#;
        let missing: Check = serde_json::from_str(line).unwrap();
        assert_eq!(help(&missing).map(|h| h.0), Some(Help::GetLmStudio));
        assert_eq!(help(&Check { installed: Some(true), ..missing.clone() }), None, "installed: only its server is off");
        let chat = Check { fix: "python -m mstudio_team setup-lmstudio".into(), ..check("chat", false) };
        assert_eq!(help(&chat).map(|h| h.0), Some(Help::AddToChat));
        assert_eq!(help(&check("chat", true)), None);
    }

    #[test]
    fn done_closes_the_window_for_good() {
        let mut h = crate::scenario::Harness::new();
        h.app.preferences.setup_seen = false;
        h.app.mechatronics.setup = State { open: true, checks: vec![check("server", true), check("model", false)], ..Default::default() };
        h.frame();
        h.frame();
        assert!(h.app.mechatronics.setup.open);
        h.step(&serde_json::json!({"click": {"handle": "dialog:ok"}})).unwrap();
        h.frame();
        assert!(!h.app.mechatronics.setup.open && h.app.preferences.setup_seen);
        let ctx = h.ctx.clone();
        first_start(&mut h.app, &ctx);
        assert!(!h.app.mechatronics.setup.open, "it opens by itself only once");
    }
}
