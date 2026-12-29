//! Simulating the drawn schematic, in its editor: the strip under the drawing (run, warnings, plot),
//! the voltages and currents on the drawing, and what a part's switch, wiper or rail is set to.
//! The circuit, the run and the ratings are in `mech_ecad_sim.rs`.
use std::sync::{Arc, mpsc};

use egui::{Align2, Color32, FontId, Pos2, Rect, Sense, Shape, Stroke, pos2, vec2};
use mstudio_theme::Tokens;

use super::{State, sch_screen};
use crate::mech_ecad_model::{self as m, Design, Kind, P};
use crate::mech_ecad_sim::{self as sim, Problem, Progress, Quantity, Run, Warning};
use crate::ui_kit::{self, BackingTooltipExt as _};

/// The strip's height.
pub const HEIGHT: f32 = 250.0;
const TRACES: usize = 6;

/// A line of the plot.
#[derive(Clone, Debug, PartialEq)]
enum Trace {
    /// A net's voltage.
    Net(String),
    /// A part's current, by designator.
    Part(String),
}

struct Done {
    /// The schematic it is the result of.
    of: Design,
    result: Result<Run, Problem>,
    /// Where each net's voltage is written.
    places: Vec<(P, usize)>,
}

struct Job {
    progress: Arc<Progress>,
    of: Design,
    rx: mpsc::Receiver<Result<Run, Problem>>,
}
impl Drop for Job {
    fn drop(&mut self) {
        self.progress.stop();
    }
}

#[derive(Default)]
pub struct Sim {
    pub open: bool,
    time: String,
    done: Option<Done>,
    job: Option<Job>,
    /// The moment shown on the schematic.
    at: f64,
    traces: Vec<Trace>,
}

/// A number with its unit: 9.4 mA.
fn eng(v: f64, unit: &str) -> String {
    if !v.is_finite() || v.abs() < 1e-12 {
        return format!("0 {unit}");
    }
    let (mut k, mut p) = (1e-12, "p");
    for (scale, prefix) in [(1e-9, "n"), (1e-6, "µ"), (1e-3, "m"), (1.0, ""), (1e3, "k"), (1e6, "M")] {
        if v.abs() >= scale * 0.9995 {
            (k, p) = (scale, prefix);
        }
    }
    let q = v / k;
    let digits = if q.abs() >= 99.95 {
        0
    } else if q.abs() >= 9.995 {
        1
    } else {
        2
    };
    let text = format!("{q:.digits$}");
    let text = if text.contains('.') { text.trim_end_matches('0').trim_end_matches('.') } else { &text };
    format!("{text} {p}{unit}")
}

/// A net's voltage: what is left of the solver's rounding is nothing.
fn volt(v: f32) -> String {
    eng(if v.abs() < 1e-5 { 0.0 } else { f64::from(v) }, "V")
}

fn amp(v: f32) -> String {
    eng(if v.abs() < 1e-10 { 0.0 } else { f64::from(v) }, "A")
}

fn problem(p: &Problem) -> String {
    match p {
        Problem::Nothing => tr!("sim.problem.nothing").to_owned(),
        Problem::NoGround => tr!("sim.problem.ground").to_owned(),
        Problem::NoSource => tr!("sim.problem.source").to_owned(),
        Problem::Rail(name) => tr!("sim.problem.rail", name = name),
        Problem::Joined(a, b) => tr!("sim.problem.joined", a = a, b = b),
        Problem::Value(part, value) => tr!("sim.problem.value", part = part, value = value),
        Problem::Short(part) => tr!("sim.problem.short", part = part),
        Problem::NoPath(net) => tr!("sim.problem.no_path", net = net),
        Problem::NotSettled(net, None) => tr!("sim.problem.unsettled", net = net),
        Problem::NotSettled(net, Some(time)) => tr!("sim.problem.unsettled_at", net = net, time = &eng(*time, "s")),
        Problem::TooBig => tr!("sim.problem.too_big").to_owned(),
        Problem::TooLong => tr!("sim.problem.too_long").to_owned(),
        Problem::Stopped => tr!("sim.problem.stopped").to_owned(),
    }
}

fn warning(d: &Design, w: &Warning) -> String {
    let Some(p) = d.parts.get(w.part) else { return String::new() };
    let unit = match w.quantity {
        Quantity::Volts | Quantity::Backwards => "V",
        Quantity::Amps | Quantity::MeanAmps => "A",
        Quantity::MeanWatts => "W",
    };
    let (part, value, limit) = (&p.refdes, &eng(w.value, unit), &eng(w.limit, unit));
    match w.quantity {
        Quantity::Volts => tr!("sim.warn.volts", part = part, value = value, limit = limit),
        Quantity::MeanAmps if p.kind == Kind::Fuse => tr!("sim.warn.fuse", part = part, value = value, limit = limit),
        Quantity::Amps | Quantity::MeanAmps => tr!("sim.warn.amps", part = part, value = value, limit = limit),
        Quantity::MeanWatts => tr!("sim.warn.watts", part = part, value = value, limit = limit),
        Quantity::Backwards => tr!("sim.warn.backwards", part = part, value = value),
    }
}

/// Where each net's voltage is written: the middle of its longest wire, else its label or a pin.
fn places(d: &Design, nets: &[String]) -> Vec<(P, usize)> {
    let nl = d.netlist();
    let mut out = Vec::new();
    for (k, net) in nets.iter().enumerate().skip(1).filter(|(_, n)| !n.is_empty()) {
        let wires = d.wires.iter().zip(&nl.of_wire).filter(|(_, n)| *n == net).map(|(w, _)| w);
        let longest = wires.max_by(|a, b| m::dist(a.a, a.b).total_cmp(&m::dist(b.a, b.b)));
        let label = || d.labels.iter().find(|l| l.name == *net).map(|l| l.at);
        let pin = || {
            let (i, num) = nl.nets.get(net)?.first()?;
            let p = d.parts.get(*i)?;
            p.sch_pins().iter().find(|(n, _, _)| n == num).map(|(_, off, _)| p.place(*off))
        };
        let at = longest.map(|w| [(w.a[0] + w.b[0]) / 2.0, (w.a[1] + w.b[1]) / 2.0]).or_else(label).or_else(pin);
        out.extend(at.map(|at| (at, k)));
    }
    out
}

/// The lines a first plot has: the voltages that change most.
fn first_traces(run: &Run) -> Vec<Trace> {
    let mut spans: Vec<(f32, &String)> = run
        .nets
        .iter()
        .enumerate()
        .filter(|(_, n)| !n.is_empty())
        .map(|(k, n)| {
            let (lo, hi) = run.samples.iter().fold((f32::MAX, f32::MIN), |(lo, hi), s| (lo.min(s.volts[k]), hi.max(s.volts[k])));
            (hi - lo, n)
        })
        .collect();
    spans.sort_by(|a, b| b.0.total_cmp(&a.0));
    spans.into_iter().take(3).filter(|(span, _)| *span > 1e-3).map(|(_, n)| Trace::Net(n.clone())).collect()
}

impl Sim {
    fn finish(&mut self, of: Design, result: Result<Run, Problem>) {
        let mut spots = Vec::new();
        if let Ok(run) = &result {
            spots = places(&of, &run.nets);
            self.at = run.samples.last().map_or(0.0, |s| s.time);
            if run.over_time && !self.traces.iter().any(|t| line(run, &of, t).is_some()) {
                self.traces = first_traces(run);
            }
        }
        self.done = Some(Done { of, result, places: spots });
    }

    fn start(&mut self, d: &Design, over_time: bool, ctx: &egui::Context) {
        self.job = None;
        let of = d.clone();
        let progress = Arc::new(Progress::default());
        if cfg!(target_arch = "wasm32") {
            let result = sim::simulate(&of, over_time, &progress);
            return self.finish(of, result);
        }
        let (tx, rx) = mpsc::channel();
        let (work, watched, wake) = (d.clone(), progress.clone(), ctx.clone());
        let spawned = std::thread::Builder::new().name("circuit simulation".into()).spawn(move || {
            let _ = tx.send(sim::simulate(&work, over_time, &watched));
            wake.request_repaint();
        });
        match spawned {
            Ok(_) => self.job = Some(Job { progress, of, rx }),
            Err(_) => {
                let result = sim::simulate(&of, over_time, &progress);
                self.finish(of, result);
            }
        }
    }

    /// Take a finished run.
    fn poll(&mut self) {
        let Some(job) = &self.job else { return };
        let result = match job.rx.try_recv() {
            Ok(r) => r,
            Err(mpsc::TryRecvError::Empty) => return,
            Err(mpsc::TryRecvError::Disconnected) => Err(Problem::Stopped),
        };
        if let Some(job) = self.job.take() {
            self.finish(job.of.clone(), result);
        }
    }

    /// The run, when it is of the schematic as it is drawn now.
    fn fresh(&self, d: &Design) -> Option<(&Run, &Done)> {
        let done = self.done.as_ref().filter(|_| self.open)?;
        done.result.as_ref().ok().filter(|_| sim::same_schematic(&done.of, d)).map(|r| (r, done))
    }
}

/// A trace's unit and its place in a sample.
fn line(run: &Run, d: &Design, t: &Trace) -> Option<(bool, usize)> {
    match t {
        Trace::Net(n) => run.nets.iter().position(|x| x == n).map(|k| (true, k)),
        Trace::Part(r) => run.shown.iter().position(|s| d.parts.get(s.part).is_some_and(|p| p.refdes == *r)).map(|k| (false, k)),
    }
}

fn trace_name(t: &Trace) -> String {
    match t {
        Trace::Net(n) => tr!("sim.trace.net", net = n),
        Trace::Part(r) => tr!("sim.trace.part", part = r),
    }
}

// ------------------------------------------------------------------------------------------ on the schematic

/// Write the voltages and currents on the drawing.
pub fn overlay(s: &State, painter: &egui::Painter, rect: Rect) {
    let Some((run, done)) = s.sim.fresh(&s.d) else { return };
    let Some(now) = run.at(s.sim.at) else { return };
    let t = Tokens::get();
    let font = FontId::proportional((s.sch_zoom * 1.35).clamp(9.0, 18.0));
    let tag = |at: Pos2, align: Align2, text: String, ink: Color32| {
        let galley = painter.layout_no_wrap(text, font.clone(), ink);
        let r = align.anchor_size(at, galley.size());
        painter.rect(r.expand2(vec2(3.0, 1.0)), t.radius_sm, t.panel, Stroke::new(1.0, ink), egui::StrokeKind::Outside);
        painter.galley(r.min, galley, ink);
    };
    for (k, part) in run.shown.iter().enumerate() {
        let Some(p) = done.of.parts.get(part.part) else { continue };
        let amps = now.amps.get(k).copied().unwrap_or(0.0);
        // The arrow at the pin it is read at, the way the current flows.
        let ink = if run.warnings.iter().any(|w| w.part == part.part) { t.error } else { t.surface_accent };
        let mut pins = p.sch_pins().into_iter();
        if amps.abs() >= 1e-10
            && let Some((_, off, out)) = pins.find(|(n, _, _)| *n == part.pad)
        {
            let tip = sch_screen(s, rect, p.place(off));
            let out = m::rot(out, p.rot);
            let way = vec2(out[0] as f32, out[1] as f32) * if amps > 0.0 { -1.0 } else { 1.0 };
            let (size, side) = ((s.sch_zoom * 0.9).clamp(4.0, 10.0), way.rot90());
            painter.add(Shape::convex_polygon(
                vec![tip + way * size, tip - way * size * 0.4 + side * size * 0.6, tip - way * size * 0.4 - side * size * 0.6],
                ink,
                Stroke::NONE,
            ));
        }
        let (c, h) = super::part_box(p);
        tag(sch_screen(s, rect, [c[0], c[1] + h[1]]) + vec2(0.0, 3.0), Align2::CENTER_TOP, amp(amps.abs()), ink);
    }
    for (at, k) in &done.places {
        let v = now.volts.get(*k).copied().unwrap_or(0.0);
        tag(sch_screen(s, rect, *at), Align2::CENTER_CENTER, volt(v), t.accent);
    }
}

/// What the picked part is set to for a simulation, and what the last one found for it.
pub fn part_settings(s: &mut State, ui: &mut egui::Ui, i: usize) -> bool {
    let mut changed = false;
    let Some(p) = s.d.parts.get_mut(i) else { return false };
    if s.sim.open && sim::is_experimental(p) {
        ui.label(tr!("sim.experimental.part"));
    }
    match p.kind {
        Kind::Switch | Kind::SwitchSpdt => {
            let mut on = p.thrown();
            let text = if p.kind == Kind::Switch { tr!("sim.set.closed") } else { tr!("sim.set.thrown") };
            if ui_kit::checkbox(ui, text, &mut on).changed() {
                p.setting = Some(f64::from(u8::from(on)));
                changed = true;
            }
        }
        Kind::Potentiometer => {
            let mut at = p.wiper() * 100.0;
            ui.label(tr!("sim.set.wiper"));
            let options = ui_kit::Slider { step: Some(1.0), format: |v| format!("{v:.0}%"), ..Default::default() };
            if ui_kit::slider(ui, &mut at, 0.0..=100.0, options).changed() {
                p.setting = Some(at / 100.0);
                changed = true;
            }
        }
        Kind::Power if m::parse_value(&p.value).is_none() && !m::is_ground(&p.value) => {
            let name = p.value.clone();
            let mut text = s.d.sim.rails.get(&name).map(f64::to_string).unwrap_or_default();
            if super::field(ui, tr!("sim.set.rail"), &mut text) {
                match m::parse_value(&text) {
                    Some(v) => s.d.sim.rails.insert(name, v),
                    None => s.d.sim.rails.remove(&name),
                };
                changed = true;
            }
        }
        _ => {}
    }
    if let Some((run, _)) = s.sim.fresh(&s.d)
        && let Some(k) = run.shown.iter().position(|x| x.part == i)
        && let Some(now) = run.at(s.sim.at)
    {
        let (a, w) = (now.amps.get(k).copied().unwrap_or(0.0), now.watts.get(k).copied().unwrap_or(0.0));
        ui.label(tr!("sim.reading", amps = &amp(a.abs()), watts = &eng(f64::from(w), "W")));
    }
    changed
}

// ------------------------------------------------------------------------------------------ the strip

/// The strip under the schematic.
pub fn strip(s: &mut State, ui: &mut egui::Ui) {
    s.sim.poll();
    ui.separator();
    let size = vec2(ui.available_width(), ui.available_height().max(120.0));
    let left = (size.x * 0.42).clamp(300.0, 460.0);
    ui.horizontal_top(|ui| {
        ui.allocate_ui(vec2(left, size.y), |ui| {
            ui.vertical(|ui| {
                ui.set_width(left);
                controls(s, ui);
                egui::ScrollArea::vertical().id_salt("mech-ecad-sim-messages").auto_shrink([false, false]).show(ui, |ui| messages(s, ui));
            });
        });
        ui.separator();
        ui.vertical(|ui| plots(s, ui));
    });
}

fn controls(s: &mut State, ui: &mut egui::Ui) {
    if s.sim.time.is_empty() {
        s.sim.time = format!("{}s", m::write_value(s.d.sim.seconds));
    }
    let time = m::parse_value(&s.sim.time).filter(|v| v.is_finite() && *v > 0.0);
    let busy = s.sim.job.is_some();
    let mut start = None;
    ui.horizontal_wrapped(|ui| {
        if ui_kit::button(ui, tr!("sim.run.now"), ui_kit::Button::Enabled(!busy)).clicked() {
            start = Some(false);
        }
        if ui_kit::button(ui, tr!("sim.run.time"), ui_kit::Button::Enabled(!busy && time.is_some())).clicked() {
            start = Some(true);
        }
        ui.scope(|ui| {
            ui.set_max_width(70.0);
            ui_kit::text_field(ui, &mut s.sim.time, "10ms");
        });
        if let Some(job) = &s.sim.job {
            ui.label(format!("{} %", job.progress.percent()));
            if ui_kit::button(ui, tr!("sim.stop"), ui_kit::Button::Small).clicked() {
                job.progress.stop();
            }
            ui.ctx().request_repaint_after(std::time::Duration::from_millis(100));
        }
    });
    if time.is_none() {
        ui_kit::text(ui, tr!("sim.time_wrong"), ui_kit::Text::Error("mech-ecad-sim-time"));
    }
    let mut from_nothing = s.d.sim.from_nothing;
    if ui_kit::checkbox(ui, tr!("sim.from_nothing"), &mut from_nothing).changed() {
        s.d.sim.from_nothing = from_nothing;
        s.dirty = true;
    }
    if let Some(over_time) = start {
        if let Some(t) = time.filter(|t| over_time && *t != s.d.sim.seconds) {
            s.d.sim.seconds = t;
            s.dirty = true;
        }
        s.sim.start(&s.d, over_time, ui.ctx());
    }
}

fn messages(s: &State, ui: &mut egui::Ui) {
    let note = |ui: &mut egui::Ui, id: &str, text: &str| ui_kit::text(ui, text, ui_kit::Text::Note(id));
    let Some(done) = &s.sim.done else {
        note(ui, "mech-ecad-sim-about", tr!("sim.about"));
        return;
    };
    if !sim::same_schematic(&done.of, &s.d) {
        note(ui, "mech-ecad-sim-old", tr!("sim.old"));
        return;
    }
    let run = match &done.result {
        Ok(run) => run,
        Err(p) => {
            ui_kit::text(ui, &problem(p), ui_kit::Text::Report("mech-ecad-sim-problem", true));
            return;
        }
    };
    for (k, w) in run.warnings.iter().enumerate() {
        ui_kit::text(ui, &warning(&done.of, w), ui_kit::Text::Report(&format!("mech-ecad-sim-warning-{k}"), true));
    }
    let title = if run.over_time { tr!("sim.done.time", time = &eng(s.sim.at, "s")) } else { tr!("sim.done.now").to_owned() };
    note(ui, "mech-ecad-sim-done", &title);
    if run.warnings.is_empty() {
        note(ui, "mech-ecad-sim-fine", tr!("sim.fine"));
    }
    let names = |v: &[usize]| sim::names(&done.of, v);
    if !run.left_out.is_empty() {
        ui_kit::text(ui, &tr!("sim.left_out", parts = &names(&run.left_out)), ui_kit::Text::Report("mech-ecad-sim-left-out", true));
    }
    if !run.open.is_empty() {
        note(ui, "mech-ecad-sim-open", &tr!("sim.open", parts = &names(&run.open)));
    }
    if !run.unchecked.is_empty() {
        note(ui, "mech-ecad-sim-unchecked", &tr!("sim.unchecked", parts = &names(&run.unchecked)));
    }
    let trial: Vec<usize> = (0..done.of.parts.len()).filter(|i| sim::is_experimental(&done.of.parts[*i]) && !run.left_out.contains(i)).collect();
    if !trial.is_empty() {
        ui_kit::text(ui, &tr!("sim.experimental", parts = &names(&trial)), ui_kit::Text::Report("mech-ecad-sim-experimental", true));
    }
    note(ui, "mech-ecad-sim-models", tr!("sim.models"));
}

// ------------------------------------------------------------------------------------------ the plot

fn colour(k: usize) -> Color32 {
    let t = Tokens::get();
    let all = [t.accent, t.surface_accent, t.form_accent, t.sketch_accent, t.mesh_accent, t.render_accent];
    all.get(k % all.len()).copied().unwrap_or(t.text)
}

fn plots(s: &mut State, ui: &mut egui::Ui) {
    let Some((run, done)) = s.sim.fresh(&s.d).filter(|(r, _)| r.over_time) else {
        ui_kit::text(ui, tr!("sim.plot_empty"), ui_kit::Text::Note("mech-ecad-sim-plot-empty"));
        return;
    };
    // The lines shown, and those that can be added.
    let shown: Vec<(usize, &Trace, bool, usize)> =
        s.sim.traces.iter().enumerate().filter_map(|(k, t)| line(run, &done.of, t).map(|(volts, at)| (k, t, volts, at))).collect();
    let nets = run.nets.iter().filter(|n| !n.is_empty()).map(|n| Trace::Net(n.clone()));
    let parts = run.shown.iter().filter_map(|x| done.of.parts.get(x.part)).map(|p| Trace::Part(p.refdes.clone()));
    let more: Vec<Trace> = nets.chain(parts).filter(|t| !s.sim.traces.contains(t)).collect();
    let (mut add, mut drop, mut at) = (None, None, None);
    ui.horizontal_wrapped(|ui| {
        for (k, t, _, _) in &shown {
            let (dot, _) = ui.allocate_exact_size(vec2(10.0, 18.0), Sense::hover());
            ui.painter().line_segment([dot.left_center(), dot.right_center()], Stroke::new(3.0, colour(*k)));
            if ui_kit::button(ui, trace_name(t), ui_kit::Button::Small).backing_on_hover_text(tr!("sim.trace.remove")).clicked() {
                drop = Some(*k);
            }
        }
        if s.sim.traces.len() < TRACES && !more.is_empty() {
            let mut names = vec![tr!("sim.trace.add").to_owned()];
            names.extend(more.iter().map(trace_name));
            let options: Vec<&str> = names.iter().map(String::as_str).collect();
            let mut k = 0;
            ui.scope(|ui| {
                ui.set_max_width(170.0);
                if ui_kit::dropdown_picked(ui, "mech-ecad-sim-trace", &mut k, &options) {
                    add = k.checked_sub(1).and_then(|k| more.get(k).cloned());
                }
            });
        }
    });
    let kinds: Vec<bool> = [true, false].into_iter().filter(|v| shown.iter().any(|l| l.2 == *v)).collect();
    let size = ui.available_size();
    if !kinds.is_empty() && size.y > 40.0 {
        let (rect, resp) = ui.allocate_exact_size(size, Sense::click_and_drag());
        let hover = resp.hover_pos();
        let height = rect.height() / kinds.len() as f32;
        for (row, volts) in kinds.iter().enumerate() {
            let area = Rect::from_min_size(rect.min + vec2(0.0, height * row as f32), vec2(rect.width(), height));
            let lines: Vec<(usize, usize)> = shown.iter().filter(|l| l.2 == *volts).map(|l| (l.0, l.3)).collect();
            let last = row + 1 == kinds.len();
            let time = plot(ui.painter(), area, run, *volts, &lines, s.sim.at, hover, last);
            if resp.clicked() || resp.dragged() {
                at = time.or(at);
            }
        }
        resp.widget_info(|| egui::WidgetInfo::labeled(egui::Role::Image, true, tr!("sim.plot_name")));
    }
    if let Some(t) = add {
        s.sim.traces.push(t);
    }
    if let Some(k) = drop {
        s.sim.traces.remove(k);
    }
    if let Some(t) = at {
        s.sim.at = t;
    }
}

/// Round steps for an axis of about `n` marks.
fn step(span: f64, n: f64) -> f64 {
    let raw = span / n.max(1.0);
    if !(raw > 0.0 && raw.is_finite()) {
        return 1.0;
    }
    let base = 10_f64.powf(raw.log10().floor());
    [1.0, 2.0, 5.0, 10.0].into_iter().map(|k| k * base).find(|v| *v >= raw * 0.999).unwrap_or(raw)
}

/// Draw one axis of lines; the time under the pointer.
fn plot(
    painter: &egui::Painter,
    area: Rect,
    run: &Run,
    volts: bool,
    lines: &[(usize, usize)],
    at: f64,
    hover: Option<Pos2>,
    times: bool,
) -> Option<f64> {
    let t = Tokens::get();
    let font = FontId::proportional(t.font_small);
    let frame = Rect::from_min_max(area.min + vec2(58.0, 6.0), area.max - vec2(12.0, if times { 20.0 } else { 6.0 }));
    if frame.width() < 40.0 || frame.height() < 16.0 {
        return None;
    }
    let value = |k: usize, i: usize| {
        let v = run.samples.get(k).and_then(|s| if volts { s.volts.get(i) } else { s.amps.get(i) }).copied().unwrap_or(0.0);
        f64::from(v)
    };
    let end = run.samples.last().map_or(1.0, |s| s.time).max(1e-12);
    let (mut lo, mut hi) = (0.0_f64, 0.0_f64);
    for (_, i) in lines {
        for k in 0..run.samples.len() {
            (lo, hi) = (lo.min(value(k, *i)), hi.max(value(k, *i)));
        }
    }
    if hi - lo < 1e-9 {
        hi = lo + 1e-3;
    }
    let pad = (hi - lo) * 0.06;
    (lo, hi) = (if lo < 0.0 { lo - pad } else { 0.0 }, if hi > 0.0 { hi + pad } else { 0.0 });
    let x = |time: f64| egui::remap(time, 0.0..=end, f64::from(frame.left())..=f64::from(frame.right())) as f32;
    let y = |v: f64| egui::remap(v, lo..=hi, f64::from(frame.bottom())..=f64::from(frame.top())) as f32;
    let grid = Stroke::new(1.0, t.border);
    let unit = if volts { "V" } else { "A" };
    let dy = step(hi - lo, f64::from(frame.height()) / 34.0);
    let mut k = (lo / dy).ceil();
    while k * dy <= hi {
        painter.hline(frame.x_range(), y(k * dy), grid);
        painter.text(pos2(frame.left() - 5.0, y(k * dy)), Align2::RIGHT_CENTER, eng(k * dy, unit), font.clone(), t.text_dim);
        k += 1.0;
    }
    let dx = step(end, f64::from(frame.width()) / 90.0);
    let mut k = 0.0;
    while k * dx <= end * 1.0001 {
        painter.vline(x(k * dx), frame.y_range(), grid);
        if times {
            painter.text(pos2(x(k * dx), frame.bottom() + 4.0), Align2::CENTER_TOP, eng(k * dx, "s"), font.clone(), t.text_dim);
        }
        k += 1.0;
    }
    let inside = painter.with_clip_rect(frame.expand(1.0).intersect(painter.clip_rect()));
    for (c, i) in lines {
        // Many moments share a pixel: its lowest and highest are drawn.
        let mut points: Vec<Pos2> = Vec::new();
        let mut column: Option<(i32, f32, f32, f32)> = None;
        for k in 0..run.samples.len() {
            let time = run.samples.get(k).map_or(0.0, |s| s.time);
            let q = pos2(x(time), y(value(k, *i)));
            let px = q.x as i32;
            match &mut column {
                Some((at, top, low, last)) if *at == px => (*top, *low, *last) = (top.min(q.y), low.max(q.y), q.y),
                _ => {
                    if let Some((_, top, low, last)) = column.take()
                        && let Some(p) = points.last().copied()
                        && low - top > 0.5
                    {
                        points.extend([pos2(p.x, top), pos2(p.x, low), pos2(p.x, last)]);
                    }
                    points.push(q);
                    column = Some((px, q.y, q.y, q.y));
                }
            }
        }
        inside.add(Shape::line(points, Stroke::new(1.6, colour(*c))));
    }
    // The moment shown on the schematic, and the one under the pointer with its values.
    painter.vline(x(at.clamp(0.0, end)), frame.y_range(), Stroke::new(1.0, t.text));
    let p = hover.filter(|p| frame.expand(4.0).contains(*p))?;
    let pointed = egui::remap_clamp(f64::from(p.x), f64::from(frame.left())..=f64::from(frame.right()), 0.0..=end);
    // The computed moment before it: the values are those of that one.
    let sample = run.samples.partition_point(|s| s.time <= pointed).saturating_sub(1);
    let time = run.samples.get(sample).map_or(pointed, |s| s.time);
    painter.vline(x(time), frame.y_range(), Stroke::new(1.0, t.text_dim));
    let mut rows = vec![(eng(time, "s"), t.text)];
    rows.extend(lines.iter().map(|(c, i)| {
        let v = value(sample, *i) as f32;
        (if volts { volt(v) } else { amp(v) }, colour(*c))
    }));
    let galleys: Vec<_> = rows.into_iter().map(|(text, ink)| painter.layout_no_wrap(text, font.clone(), ink)).collect();
    let wide = galleys.iter().map(|g| g.rect.width()).fold(0.0, f32::max);
    let high: f32 = galleys.iter().map(|g| g.rect.height()).sum();
    // On the pointer's other side where it would leave the plot.
    let (align, away) = if p.x > frame.center().x { (Align2::RIGHT_TOP, -14.0) } else { (Align2::LEFT_TOP, 14.0) };
    let around = align.anchor_size(pos2(p.x + away, frame.top() + 4.0), vec2(wide, high));
    painter.rect(around.expand(4.0), t.radius_sm, t.panel, Stroke::new(1.0, t.border), egui::StrokeKind::Outside);
    let mut top = around.top();
    for g in galleys {
        let next = top + g.rect.height();
        painter.galley(pos2(around.left(), top), g, t.text);
        top = next;
    }
    Some(time)
}

#[cfg(test)]
#[path = "mech_ecad_sim_ui_tests.rs"]
mod tests;
