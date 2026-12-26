//! The prompt bar: Mechatronics Studio's AI box in the design view itself, centred along the bottom
//! of the free view, just above the design history.
//!
//! [ + ] [ shield ]  Ask the engineering team to do something …   [ model · On ] [ mic ] [ send ]
//!                                                                              Context: 7K
//!
//! It talks to the same conversation as the Assistant panel (`agent_chat`): what is typed here is
//! sent there, the model chip lists the agent's models (for the engineering team: the models your
//! model server has loaded) and switches them, + attaches files, the shield picks how the team
//! works (run all stages, or stop after each) and what goes with a message, and the microphone
//! takes the words by Windows speech recognition. Above the bar a small card shows the team's
//! latest answer, what it is doing, and when it needs your answer.
use egui::{Align2, Color32, CornerRadius, FontId, Id, Pos2, Rect, Sense, Stroke, StrokeKind, pos2, vec2};

use crate::SolveApp;
use crate::agent_chat::{Item, State};
use crate::ui_kit;

#[derive(Default)]
pub struct Bar {
    pub text: String,
    /// Collapsed to a small "Ask the team" pill.
    pub collapsed: bool,
    /// Not drawn at all (a test whose fixed points lie where the bar would be).
    pub off: bool,
    /// [`show`] ran since the last frame started: its shields are current.
    handled: bool,
    /// The answer card was closed for this turn.
    card_closed: bool,
    /// Items in the conversation when the last message was sent from the bar (the card shows
    /// what came after).
    since: Option<usize>,
    menu: Option<Menu>,
    #[cfg(windows)]
    listening: Option<std::sync::mpsc::Receiver<Result<String, String>>>,
    note: Option<(String, web_time::Instant)>,
}

#[derive(Clone, Copy, PartialEq, Eq)]
enum Menu {
    Model,
    Shield,
}

const MAX_W: f32 = 760.0;
const MIN_W: f32 = 380.0;
/// The line under the controls that says to verify the answers.
const CAUTION_H: f32 = 16.0;

fn bar(app: &mut SolveApp) -> &mut Bar {
    &mut app.mechatronics.ui.prompt
}

/// Whether the bar belongs on screen: the Design workspace (not drawing, render or home).
fn wanted(app: &SolveApp) -> bool {
    !app.mechatronics.ui.prompt.off
        && !app.home.open
        && !crate::drawing_workspace::active(app)
        && !crate::render_workspace::active(app)
        && !crate::render_ui::focused(app)
        && !app.embedded
}

/// The free part of the view (no panels over it), where the bar centres.
fn free_rect(app: &SolveApp, fallback: Rect) -> Rect {
    crate::shell::host_usable(app)
        .ok()
        .and_then(|r| r.largest_rect())
        .map(crate::panel_runtime::egui_rect)
        .filter(|r| r.width() > MIN_W * 0.8 && r.height() > 140.0)
        .unwrap_or(fallback)
}

/// The bar (`slot` 0) and its answer card (1) shield input over their own pixels only: they
/// float over the view and take no space from it, so dialogs, the navigation bar and the view's
/// controls keep their places and clicks beside the bar reach the view.
fn shield(app: &mut SolveApp, slot: usize, rect: Option<Rect>) {
    if let Some(s) = app.shell.prompt_overlays.get_mut(slot) {
        *s = rect.filter(|r| r.is_finite() && r.is_positive());
    }
}

/// A press that began outside the bar is still held (an orbit, a drag, a selection box): the
/// bar's areas then let the pointer through, so the view keeps following it across the bar.
fn passing_drag(app: &SolveApp, ctx: &egui::Context) -> bool {
    let own = app.shell.prompt_overlays;
    ctx.input(|i| i.pointer.any_down() && i.pointer.press_origin().is_some_and(|p| !own.iter().flatten().any(|r| r.contains(p))))
}

fn short_tokens(n: u64) -> String {
    if n >= 1000 { format!("{:.0}K", n as f64 / 1000.0) } else { n.to_string() }
}

/// The bar's and card's shields, while the bar belongs on screen (none in the drawing, render
/// and home pages, even before the next frame draws them away).
pub(crate) fn overlays(app: &SolveApp) -> Vec<Rect> {
    if wanted(app) { app.shell.prompt_overlays.into_iter().flatten().collect() } else { Vec::new() }
}

/// The top of the view's navigation bar while it sits on the bottom edge.
fn nav_top(app: &SolveApp) -> Option<f32> {
    let bottom = app.preferences.navigation_bar.edge == crate::ui_kit::NavigationEdge::Bottom;
    app.viewport.layout.as_ref().map(|l| l.navigation).filter(|n| bottom && n.is_positive() && n.is_finite()).map(|n| n.top())
}

/// At the start of each frame: a bar the last frame did not handle (another workspace's path)
/// leaves no shield behind where it was.
pub fn frame_start(app: &mut SolveApp) {
    if !std::mem::take(&mut bar(app).handled) {
        shield(app, 0, None);
        shield(app, 1, None);
    }
}

/// Draw the bar (after the panels, so it floats over the view).
pub fn show(app: &mut SolveApp, ctx: &egui::Context, fallback: Rect) {
    bar(app).handled = true;
    if !wanted(app) {
        shield(app, 0, None);
        shield(app, 1, None);
        return;
    }
    poll_speech(app, ctx);
    let t = mstudio_theme::Tokens::get();
    let free = free_rect(app, fallback);
    // The lowest the bar may reach: above the view's navigation bar while that sits on the bottom
    // edge (the bar takes no space, so the navigation bar does not move up for it).
    let floor = nav_top(app).map_or(free.bottom(), |top| free.bottom().min(top - 8.0));
    if bar(app).collapsed {
        let size = vec2(150.0, 34.0);
        let rect = Rect::from_min_size(pos2(free.center().x - size.x / 2.0, floor.min(free.bottom() - 14.0) - size.y), size);
        shield(app, 0, Some(rect));
        shield(app, 1, None);
        egui::Area::new(Id::unique("mech_prompt_pill")).order(egui::Order::Middle).interactable(!passing_drag(app, ctx)).fixed_pos(rect.min).show(
            ctx,
            |ui| {
                let (r, resp) = ui.allocate_exact_size(size, Sense::click());
                let fill = if resp.hovered() { t.hover } else { t.toolbar };
                ui.painter().rect(r, CornerRadius::same(17), fill, Stroke::new(1.0, t.border), StrokeKind::Inside);
                ui.painter().circle_filled(pos2(r.left() + 18.0, r.center().y), 4.0, t.accent);
                ui.painter().text(
                    pos2(r.left() + 30.0, r.center().y),
                    Align2::LEFT_CENTER,
                    "Ask the team",
                    FontId::proportional(t.font_button),
                    t.text,
                );
                if resp.clicked() {
                    bar(app).collapsed = false;
                }
            },
        );
        return;
    }
    let width = (free.width() - 48.0).clamp(MIN_W, MAX_W);
    let lines = bar(app).text.lines().count().clamp(1, 6) as f32 + if bar(app).text.ends_with('\n') { 1.0 } else { 0.0 };
    let line_h = t.font_body * 1.45;
    let height = 58.0 + (lines.min(6.0) - 1.0) * line_h + 22.0 + CAUTION_H;
    let left = (free.center().x - width / 2.0).max(free.left() + 8.0);
    let rect = Rect::from_min_size(pos2(left, floor.min(free.bottom() - 26.0) - height), vec2(width, height));
    shield(app, 0, Some(rect));

    // The answer card above the bar.
    card(app, ctx, rect);

    egui::Area::new(Id::unique("mech_prompt_bar")).order(egui::Order::Middle).interactable(!passing_drag(app, ctx)).fixed_pos(rect.min).show(
        ctx,
        |ui| {
            ui.set_width(width);
            let painter = ui.painter().clone();
            painter.rect(rect, CornerRadius::same(16), t.toolbar, Stroke::new(1.0, t.border), StrokeKind::Inside);
            let busy = app.agent_chat.state() == State::Busy;

            // the text box
            let text_rect = Rect::from_min_max(rect.min + vec2(16.0, 10.0), pos2(rect.right() - 16.0, rect.bottom() - 44.0 - CAUTION_H));
            let id = Id::unique("mech_prompt_text");
            // Enter sends (Shift+Enter is a new line): take the key before the text box sees it.
            let focused = ui.memory(|m| m.has_focus(id));
            let enter = focused && ui.input_mut(|i| i.consume_key(egui::Modifiers::NONE, egui::Key::Enter));
            let mut child = ui.new_child(egui::UiBuilder::new().max_rect(text_rect).id_salt("mech_prompt_text_ui"));
            let hint = if busy { "The team is working. Type to queue the next message…" } else { "Ask the engineering team to do something" };
            let mut text = std::mem::take(&mut bar(app).text);
            // The kit's composer editor: unframed, growing, its hint on one row.
            let response = ui_kit::assistant_input(&mut child, id, &mut text, hint);
            bar(app).text = text;
            if ui.input(|i| i.key_pressed(egui::Key::Escape)) && response.has_focus() {
                response.surrender_focus();
            }

            // the row of controls
            let row_y = rect.bottom() - 26.0 - CAUTION_H;
            painter.text(
                pos2(rect.center().x, rect.bottom() - 13.0),
                Align2::CENTER_CENTER,
                tr!("ui.assistant_verify"),
                FontId::proportional(t.font_small),
                t.text_dim,
            );
            let mut x = rect.left() + 14.0;
            let round = |ui: &mut egui::Ui, center: Pos2, r: f32, tip: &str, on: bool| -> egui::Response {
                let br = Rect::from_center_size(center, vec2(r * 2.0, r * 2.0));
                let resp = ui.interact(br, ui.scope_id().with(("mech_prompt_btn", tip)), Sense::click()).on_hover_text(tip);
                let fill = if on {
                    t.accent.gamma_multiply(0.18)
                } else if resp.hovered() {
                    t.hover
                } else {
                    Color32::TRANSPARENT
                };
                ui.painter().circle(center, r, fill, Stroke::new(1.0, if on { t.accent } else { t.border }));
                resp
            };
            // + attach
            let c = pos2(x + 15.0, row_y);
            let files = app.agent_chat.attachment_count();
            let plus = round(ui, c, 15.0, if files > 0 { "Files to send (click to add more)" } else { "Attach files" }, files > 0);
            painter.line_segment([c - vec2(6.0, 0.0), c + vec2(6.0, 0.0)], Stroke::new(1.8, t.text));
            painter.line_segment([c - vec2(0.0, 6.0), c + vec2(0.0, 6.0)], Stroke::new(1.8, t.text));
            if files > 0 {
                painter.circle_filled(c + vec2(11.0, -11.0), 7.0, t.accent);
                painter.text(c + vec2(11.0, -11.0), Align2::CENTER_CENTER, files.to_string(), FontId::proportional(t.font_badge), t.on_accent);
            }
            if plus.clicked() {
                crate::agent_chat::choose_attachment(app);
            }
            x += 38.0;
            // shield: how the team works, and what goes with a message
            let c = pos2(x + 15.0, row_y);
            let shield_open = bar(app).menu == Some(Menu::Shield);
            let shield = round(ui, c, 15.0, "How the team works, and what goes with a message", shield_open);
            let sh = [(-6.0, -7.0), (0.0, -9.0), (6.0, -7.0), (6.0, 0.0), (0.0, 8.0), (-6.0, 0.0), (-6.0, -7.0)];
            painter.add(egui::Shape::line(sh.iter().map(|(a, b)| c + vec2(*a, *b)).collect(), Stroke::new(1.6, t.text)));
            painter.add(egui::Shape::line(vec![c + vec2(-2.5, -0.5), c + vec2(-0.5, 2.0), c + vec2(3.0, -3.0)], Stroke::new(1.6, t.text)));
            if shield.clicked() {
                bar(app).menu = if shield_open { None } else { Some(Menu::Shield) };
            }
            let shield_rect = shield.rect;

            // right side: send, mic, model chip
            let mut rx = rect.right() - 14.0;
            let c = pos2(rx - 16.0, row_y);
            let empty = bar(app).text.trim().is_empty() && files == 0;
            let send_tip = if busy && empty { "Stop" } else { "Send (Enter)" };
            let send_r = Rect::from_center_size(c, vec2(32.0, 32.0));
            let send = ui.interact(send_r, ui.scope_id().with("mech_prompt_send"), Sense::click()).on_hover_text(send_tip);
            let fill = if busy && empty {
                t.hover
            } else if empty {
                t.border
            } else if send.hovered() {
                t.accent.gamma_multiply(1.1)
            } else {
                t.accent
            };
            painter.circle_filled(c, 16.0, fill);
            if busy && empty {
                painter.rect_filled(Rect::from_center_size(c, vec2(10.0, 10.0)), 2.0, t.text);
            } else {
                let ink = if empty { t.text_dim } else { t.on_accent };
                painter.line_segment([c + vec2(0.0, 7.0), c + vec2(0.0, -7.0)], Stroke::new(2.2, ink));
                painter.add(egui::Shape::line(vec![c + vec2(-6.0, -1.0), c + vec2(0.0, -7.0), c + vec2(6.0, -1.0)], Stroke::new(2.2, ink)));
            }
            let mut do_send = enter;
            if send.clicked() {
                if busy && empty {
                    crate::agent_chat::cancel(app);
                } else {
                    do_send = true;
                }
            }
            rx -= 40.0;
            // mic
            #[cfg(windows)]
            {
                let c = pos2(rx - 15.0, row_y);
                let on = bar(app).listening.is_some();
                let mic = round(ui, c, 15.0, if on { "Listening… speak, then pause" } else { "Speak your prompt (Windows speech recognition)" }, on);
                let ink = if on { t.accent } else { t.text };
                painter.rect_stroke(Rect::from_center_size(c - vec2(0.0, 2.5), vec2(6.0, 10.0)), 3.0, Stroke::new(1.6, ink), StrokeKind::Middle);
                painter.add(egui::Shape::line(
                    (0..=10)
                        .map(|i| {
                            let a = std::f32::consts::PI * i as f32 / 10.0;
                            c + vec2(-6.0 * a.cos(), 1.0 + 5.0 * a.sin())
                        })
                        .collect(),
                    Stroke::new(1.6, ink),
                ));
                painter.line_segment([c + vec2(0.0, 6.0), c + vec2(0.0, 9.0)], Stroke::new(1.6, ink));
                if mic.clicked() && !on {
                    start_speech(app);
                }
                rx -= 38.0;
            }
            // model chip
            let chat = &app.agent_chat;
            let running = matches!(chat.state(), State::Ready | State::Busy);
            let model_name = chat
                .models
                .iter()
                .find(|m| m.id == chat.model)
                .map(|m| m.name.clone())
                .filter(|n| !n.is_empty())
                .unwrap_or_else(|| if chat.model.is_empty() { "Model".to_owned() } else { chat.model.clone() });
            let short: String =
                if model_name.chars().count() > 22 { format!("{}…", model_name.chars().take(21).collect::<String>()) } else { model_name };
            let font = FontId::proportional(t.font_button);
            let label_w = painter.layout_no_wrap(short.clone(), font.clone(), t.text).size().x;
            let state_txt = if running { "On" } else { "Off" };
            let chip_w = label_w + 62.0;
            let chip = Rect::from_center_size(pos2(rx - chip_w / 2.0, row_y), vec2(chip_w, 30.0));
            let model_open = bar(app).menu == Some(Menu::Model);
            let chip_resp = ui.interact(chip, ui.scope_id().with("mech_prompt_model"), Sense::click()).on_hover_text("Choose the model");
            painter.rect(
                chip,
                CornerRadius::same(15),
                if model_open || chip_resp.hovered() { t.hover } else { Color32::TRANSPARENT },
                Stroke::new(1.0, t.border),
                StrokeKind::Inside,
            );
            // a chip icon
            let ic = pos2(chip.left() + 15.0, row_y);
            painter.rect_stroke(Rect::from_center_size(ic, vec2(9.0, 9.0)), 1.5, Stroke::new(1.4, t.text), StrokeKind::Middle);
            for d in [-2.5_f32, 2.5] {
                for (a, b) in [((d, -4.5), (d, -7.0)), ((d, 4.5), (d, 7.0)), ((-4.5, d), (-7.0, d)), ((4.5, d), (7.0, d))] {
                    painter.line_segment([ic + vec2(a.0, a.1), ic + vec2(b.0, b.1)], Stroke::new(1.2, t.text));
                }
            }
            painter.text(pos2(chip.left() + 28.0, row_y), Align2::LEFT_CENTER, &short, font.clone(), t.text);
            painter.text(
                pos2(chip.right() - 10.0, row_y),
                Align2::RIGHT_CENTER,
                state_txt,
                FontId::proportional(t.font_small),
                if running { t.accent } else { t.text_dim },
            );
            if chip_resp.clicked() {
                bar(app).menu = if model_open { None } else { Some(Menu::Model) };
                if !running {
                    crate::agent_chat::connect(app, ctx);
                }
            }
            let chip_rect = chip;

            // context use, under the bar on the right
            if let Some(u) = &app.agent_chat.usage
                && let Some(used) = u.input_tokens
            {
                let s = match u.context_window {
                    Some(w) if w > 0 => format!("Context: {} / {}", short_tokens(used), short_tokens(w)),
                    _ => format!("Context: {}", short_tokens(used)),
                };
                painter.text(pos2(rect.right() - 6.0, rect.bottom() + 12.0), Align2::RIGHT_CENTER, s, FontId::proportional(t.font_small), t.text_dim);
            }
            // collapse
            let cr = Rect::from_center_size(pos2(rect.center().x, rect.top() - 0.0), vec2(36.0, 10.0));
            let col = ui.interact(cr, ui.scope_id().with("mech_prompt_collapse"), Sense::click()).on_hover_text("Make the box small");
            painter.rect_filled(Rect::from_center_size(cr.center(), vec2(28.0, 4.0)), 2.0, if col.hovered() { t.text_dim } else { t.border });
            if col.clicked() {
                bar(app).collapsed = true;
            }
            if let Some((msg, at)) = bar(app).note.clone() {
                if at.elapsed().as_secs() < 5 {
                    painter.text(
                        pos2(rect.left() + 8.0, rect.bottom() + 12.0),
                        Align2::LEFT_CENTER,
                        msg,
                        FontId::proportional(t.font_small),
                        t.text_dim,
                    );
                } else {
                    bar(app).note = None;
                }
            }

            if do_send {
                let text = std::mem::take(&mut bar(app).text);
                if !text.trim().is_empty() || app.agent_chat.attachment_count() > 0 {
                    let before = app.agent_chat.items.len();
                    crate::agent_chat::send(app, ctx, text);
                    let b = bar(app);
                    b.since = Some(before);
                    b.card_closed = false;
                    b.menu = None;
                }
            }

            // menus
            match bar(app).menu {
                Some(Menu::Model) => model_menu(app, ctx, chip_rect),
                Some(Menu::Shield) => shield_menu(app, ctx, shield_rect),
                None => {}
            }
        },
    );
}

fn menu_frame(ctx: &egui::Context, id: &str, anchor: Rect, width: f32, add: impl FnOnce(&mut egui::Ui)) -> Rect {
    let t = mstudio_theme::Tokens::get();
    let area =
        egui::Area::new(Id::unique(id)).order(egui::Order::Foreground).pivot(Align2::LEFT_BOTTOM).fixed_pos(pos2(anchor.left(), anchor.top() - 6.0));
    area.show(ctx, |ui| {
        egui::Frame::new()
            .fill(t.toolbar)
            .stroke(Stroke::new(1.0, t.border))
            .corner_radius(CornerRadius::same(10))
            .inner_margin(egui::Margin::same(8))
            .show(ui, |ui| {
                ui.set_width(width);
                add(ui);
            });
    })
    .response
    .rect
}

fn model_menu(app: &mut SolveApp, ctx: &egui::Context, anchor: Rect) {
    let models: Vec<(String, String, String)> = app.agent_chat.models.iter().map(|m| (m.id.clone(), m.name.clone(), m.description.clone())).collect();
    let current = app.agent_chat.model.clone();
    let state = app.agent_chat.state();
    let mut picked = None;
    let mut open_settings = false;
    let r = menu_frame(ctx, "mech_prompt_model_menu", anchor, 280.0, |ui| {
        ui.label(egui::RichText::new("Model").strong());
        if models.is_empty() {
            let msg = match state {
                State::Starting => "Starting the team…",
                State::Failed | State::Exited => "The team could not start. Is your model server (LM Studio) running?",
                _ => "No models listed yet. Start your model server (LM Studio, llama-server, Ollama).",
            };
            ui.label(egui::RichText::new(msg).color(mstudio_theme::Tokens::get().text_dim));
        }
        egui::ScrollArea::vertical().max_height(300.0).show(ui, |ui| {
            for (id, name, desc) in &models {
                let label = if name.is_empty() { id.clone() } else { name.clone() };
                let resp = ui_kit::button(ui, label, if *id == current { ui_kit::Button::SmallSelected } else { ui_kit::Button::Small });
                let resp = if desc.is_empty() { resp } else { resp.on_hover_text(desc) };
                if resp.clicked() {
                    picked = Some(id.clone());
                }
            }
        });
        ui.separator();
        if ui_kit::button(ui, "Assistant settings…", ui_kit::Button::Normal).clicked() {
            open_settings = true;
        }
    });
    if let Some(id) = picked {
        crate::agent_chat::set_model(app, &id);
        bar(app).note = Some((format!("Model: {id}"), web_time::Instant::now()));
        bar(app).menu = None;
    }
    if open_settings {
        bar(app).menu = None;
        app.start("ui.prefs");
    }
    close_on_click_outside(app, ctx, r, anchor);
}

fn shield_menu(app: &mut SolveApp, ctx: &egui::Context, anchor: Rect) {
    let (modes, mode) = {
        let (m, cur) = app.agent_chat.mode_choices();
        (m.to_vec(), cur.to_owned())
    };
    let mut view = app.agent_chat.attach_view;
    let mut sel = app.agent_chat.attach_selection.0;
    let mut picked = None;
    let mut open_chat = false;
    let r = menu_frame(ctx, "mech_prompt_shield_menu", anchor, 300.0, |ui| {
        if !modes.is_empty() {
            ui.label(egui::RichText::new("How the team works").strong());
            for (id, name) in &modes {
                if ui_kit::button(ui, name, if *id == mode { ui_kit::Button::SmallSelected } else { ui_kit::Button::Small }).clicked() {
                    picked = Some(id.clone());
                }
            }
            ui.separator();
        }
        ui.label(egui::RichText::new("With each message").strong());
        ui_kit::checkbox(ui, "What is selected in the model", &mut sel);
        ui_kit::checkbox(ui, "A picture of the view", &mut view);
        ui.separator();
        if ui_kit::button(ui, "Open the whole conversation", ui_kit::Button::Normal).clicked() {
            open_chat = true;
        }
    });
    app.agent_chat.attach_view = view;
    app.agent_chat.attach_selection.0 = sel;
    if let Some(id) = picked {
        crate::agent_chat::set_mode(app, &id);
        bar(app).menu = None;
    }
    if open_chat {
        bar(app).menu = None;
        if !crate::agent_chat::shown(app) {
            app.start("ui.assistant");
        }
    }
    close_on_click_outside(app, ctx, r, anchor);
}

fn close_on_click_outside(app: &mut SolveApp, ctx: &egui::Context, menu: Rect, anchor: Rect) {
    let clicked = ctx.input(|i| i.pointer.primary_clicked().then(|| i.pointer.interact_pos()).flatten());
    if let Some(p) = clicked
        && !menu.contains(p)
        && !anchor.contains(p)
    {
        bar(app).menu = None;
    }
    if ctx.input(|i| i.key_pressed(egui::Key::Escape)) {
        bar(app).menu = None;
    }
}

/// The card over the bar: the team's latest words since the bar's last message, what it is doing,
/// and when it waits for an answer.
fn card(app: &mut SolveApp, ctx: &egui::Context, bar_rect: Rect) {
    let Some(since) = bar(app).since else {
        shield(app, 1, None);
        return;
    };
    if bar(app).card_closed {
        shield(app, 1, None);
        return;
    }
    let t = mstudio_theme::Tokens::get();
    let items = &app.agent_chat.items;
    let start = since.min(items.len());
    let mut answer = String::new();
    let mut answer_at = None;
    let mut doing = None;
    let mut waiting = false;
    for (n, item) in items.iter().enumerate().skip(start) {
        match item {
            Item::Agent { thought: false, text } => {
                answer.clone_from(text);
                answer_at = Some(n);
            }
            Item::Tool { title, .. } => doing = Some(title.clone()),
            Item::Permission { answer: None, .. } => waiting = true,
            Item::Approval { .. } => waiting = true,
            _ => {}
        }
    }
    let busy = app.agent_chat.state() == State::Busy;
    if answer.is_empty() && !busy && !waiting {
        shield(app, 1, None);
        return;
    }
    let mut shown: String = answer.trim().to_owned();
    if shown.chars().count() > 700 {
        shown = format!("…{}", shown.chars().rev().take(700).collect::<String>().chars().rev().collect::<String>());
    }
    // A finished answer can be rated, as in the conversation.
    let rated = answer_at.filter(|_| !busy && !waiting);
    let estimate = answer_at.is_some_and(|n| crate::agent_chat::estimate::is_estimate(&app.agent_chat.items, n));
    let mut rating = rated.and_then(|n| app.agent_chat.ratings.get(&app.agent_chat.rating_key(n)).cloned());
    let mut rate = None;
    let mut save_note = false;
    let width = bar_rect.width();
    let mut open_chat = false;
    let mut close = false;
    let interactable = !passing_drag(app, ctx);
    let resp = egui::Area::new(Id::unique("mech_prompt_card"))
        .interactable(interactable)
        .order(egui::Order::Middle)
        .pivot(Align2::LEFT_BOTTOM)
        .fixed_pos(pos2(bar_rect.left(), bar_rect.top() - 10.0))
        .show(ctx, |ui| {
            egui::Frame::new()
                .fill(t.panel)
                .stroke(Stroke::new(1.0, t.border))
                .corner_radius(CornerRadius::same(12))
                .inner_margin(egui::Margin::symmetric(14, 10))
                .show(ui, |ui| {
                    ui.set_width(width - 28.0);
                    ui.horizontal(|ui| {
                        let status = if waiting {
                            "The team needs your answer".to_owned()
                        } else if busy {
                            doing.clone().map_or("Working…".to_owned(), |d| format!("Working: {d}"))
                        } else {
                            tr!("ui.assistant_beta").to_owned()
                        };
                        ui.label(egui::RichText::new(status).color(if waiting { t.accent } else { t.text_dim }).size(t.font_small));
                        ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                            if ui_kit::button(ui, "✕", ui_kit::Button::Small).on_hover_text("Close").clicked() {
                                close = true;
                            }
                            if ui_kit::button(ui, "Open conversation", ui_kit::Button::Small).clicked() {
                                open_chat = true;
                            }
                        });
                    });
                    if !shown.is_empty() {
                        egui::ScrollArea::vertical().max_height(180.0).stick_to_bottom(true).show(ui, |ui| {
                            ui.label(egui::RichText::new(&shown).color(t.text));
                        });
                    }
                    if let (true, Some(n)) = (estimate, answer_at) {
                        crate::agent_chat::estimate_mark(ui, n);
                    }
                    if let Some(n) = rated {
                        ui.horizontal(|ui| rate = crate::agent_chat::rating_buttons(ui, n, rating.as_ref().map(|r| r.up)));
                        if let Some(note) = rating.as_mut().and_then(|r| r.note.as_mut()) {
                            save_note = crate::agent_chat::feedback_note(ui, n, note);
                        }
                    }
                });
        })
        .response;
    shield(app, 1, Some(resp.rect));
    if let (Some(n), Some(rating)) = (rated, rating) {
        let key = app.agent_chat.rating_key(n);
        app.agent_chat.ratings.insert(key, rating);
    }
    if let (Some(n), Some(up)) = (rated, rate) {
        crate::agent_chat::feedback::rate(app, n, up);
    } else if let (Some(n), true) = (rated, save_note) {
        crate::agent_chat::feedback::save_note(app, n);
    }
    if close {
        bar(app).card_closed = true;
    }
    if open_chat && !crate::agent_chat::shown(app) {
        app.start("ui.assistant");
    }
}

// ------------------------------------------------------------------------------------------ speech

#[cfg(windows)]
fn start_speech(app: &mut SolveApp) {
    use std::os::windows::process::CommandExt;
    let (tx, rx) = std::sync::mpsc::channel();
    bar(app).listening = Some(rx);
    bar(app).note = Some(("Listening… speak, then pause".into(), web_time::Instant::now()));
    std::thread::spawn(move || {
        let script = "Add-Type -AssemblyName System.Speech; \
            $r = New-Object System.Speech.Recognition.SpeechRecognitionEngine; \
            $r.SetInputToDefaultAudioDevice(); \
            $r.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar)); \
            $r.InitialSilenceTimeout = [TimeSpan]::FromSeconds(6); \
            $r.EndSilenceTimeout = [TimeSpan]::FromSeconds(1.2); \
            $res = $r.Recognize([TimeSpan]::FromSeconds(30)); \
            if ($res) { [Console]::Out.Write($res.Text) }";
        let out = std::process::Command::new("powershell.exe")
            .args(["-NoProfile", "-NonInteractive", "-Command", script])
            .creation_flags(0x0800_0000)
            .output();
        let _ = tx.send(match out {
            Ok(o) if o.status.success() => Ok(String::from_utf8_lossy(&o.stdout).trim().to_owned()),
            Ok(o) => Err(String::from_utf8_lossy(&o.stderr).lines().next().unwrap_or("speech recognition failed").to_owned()),
            Err(e) => Err(e.to_string()),
        });
    });
}

#[cfg(windows)]
fn poll_speech(app: &mut SolveApp, ctx: &egui::Context) {
    let Some(rx) = &bar(app).listening else { return };
    match rx.try_recv() {
        Ok(Ok(words)) => {
            let b = bar(app);
            b.listening = None;
            if words.is_empty() {
                b.note = Some(("Heard nothing.".into(), web_time::Instant::now()));
            } else {
                if !b.text.is_empty() && !b.text.ends_with(' ') {
                    b.text.push(' ');
                }
                b.text.push_str(&words);
                b.note = None;
            }
        }
        Ok(Err(e)) => {
            let b = bar(app);
            b.listening = None;
            b.note = Some((format!("Speech: {e}"), web_time::Instant::now()));
        }
        Err(std::sync::mpsc::TryRecvError::Empty) => ctx.request_repaint_after(std::time::Duration::from_millis(200)),
        Err(_) => bar(app).listening = None,
    }
}

#[cfg(not(windows))]
fn poll_speech(_: &mut SolveApp, _: &egui::Context) {}

#[cfg(test)]
mod tests {
    /// At common laptop and desktop window sizes the bar and its card overlap none of the view's
    /// controls: the navigation bar, the view cube, the corner OK/Cancel and the status bar.
    #[test]
    fn the_bar_clears_the_views_controls_at_common_window_sizes() {
        for (width, height) in [(1366.0, 768.0), (1920.0, 1080.0)] {
            let mut h = crate::scenario::Harness::new();
            h.call("ui.resize", serde_json::json!({"width": width, "height": height}));
            h.app.home.open = false;
            h.frames(4);
            let layout = h.app.viewport.layout.clone().expect("the view is laid out");
            let view = h.app.viewport.rect.expect("the view is laid out");
            let mut controls = vec![("navigation bar", layout.navigation), ("view cube", layout.axis_view), ("OK/Cancel", layout.confirm)];
            controls.extend(h.app.shell.status_bar.map(|r| ("status bar", r)));
            for own in h.app.shell.prompt_overlays.into_iter().flatten() {
                assert!(view.contains_rect(own), "{width}x{height}: {own:?} inside the view {view:?}");
                for (name, r) in controls.iter().filter(|(_, r)| r.is_positive()) {
                    assert!(!own.intersects(*r), "{width}x{height}: the bar {own:?} over the {name} {r:?}");
                }
            }
            assert!(h.app.shell.prompt_overlays[0].is_some(), "{width}x{height}: the bar is drawn");
        }
    }

    /// The bar shields only its own pixels: on it the view takes no click, just beside it the
    /// view does (it floats over the view and takes no space from it).
    #[test]
    fn a_click_just_outside_the_bar_reaches_the_view() {
        let mut h = crate::scenario::Harness::new();
        h.app.home.open = false;
        h.frames(4);
        let bar = h.app.shell.prompt_overlays[0].expect("the bar is drawn");
        let view = h.app.viewport.rect.expect("the view is laid out");
        assert!(crate::shell::covered(&h.app, bar.center()), "the bar takes clicks on itself");
        let nav = h.app.viewport.layout.as_ref().map(|l| l.navigation).expect("the navigation bar is laid out");
        assert!(!bar.intersects(nav), "the bar {bar:?} stays clear of the navigation bar {nav:?}");
        let beside = [bar.left_center() - egui::vec2(4.0, 0.0), bar.right_center() + egui::vec2(4.0, 0.0), bar.center_top() - egui::vec2(0.0, 4.0)];
        for p in beside {
            assert!(view.contains(p), "{p:?} is in the view {view:?}");
            assert!(!crate::shell::covered(&h.app, p), "{p:?} beside the bar {bar:?} reaches the view");
        }
    }
}
