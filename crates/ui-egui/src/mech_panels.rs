//! Mechatronics Studio's engineering panels, drawn natively with the app's own controls: Wiring,
//! Simulate, Electronics, Firmware, Calculate and Project. The ENGINEERING ribbon tab opens them.
//!
//! The engineering engine (a local Python process, `mechatronics.rs`) does the work. The two talk
//! through the engine's exchange folder:
//!   * `panels/<panel>.tsv`: what each panel shows, one `path<TAB>kind<TAB>value` row per value
//!     (`/status/state`, `/setup/material`, `/wires/3/from` …), rewritten by the engine after
//!     every request and job;
//!   * `requests/<job>-<entry>.json`: what was pressed, picked or changed, with the results of the
//!     model commands `pre/<entry>.tsv` asks for first (export the part to analyse, read the
//!     selection …), which this module runs on the open design before writing the request.
use std::collections::BTreeMap;
use std::path::PathBuf;
use std::time::SystemTime;

use serde_json::{Value, json};

use crate::SolveApp;
use crate::ui_kit;

/// The engineering panels. The order is the ribbon's.
#[derive(Clone, Copy, PartialEq, Eq, Debug, Hash, PartialOrd, Ord)]
pub enum Panel {
    Wiring,
    Simulate,
    Electronics,
    Firmware,
    Calculate,
    Project,
    Motion,
    Make,
    Prep,
    Studio,
    Systems,
    Ecad,
    Fasteners,
    Live,
}

impl Panel {
    pub const ALL: &'static [Panel] = &[
        Panel::Wiring,
        Panel::Simulate,
        Panel::Electronics,
        Panel::Firmware,
        Panel::Calculate,
        Panel::Project,
        Panel::Motion,
        Panel::Make,
        Panel::Prep,
        Panel::Studio,
        Panel::Systems,
        Panel::Ecad,
        Panel::Fasteners,
        Panel::Live,
    ];
    pub fn index(self) -> usize {
        self as usize
    }
    /// The panel's instance id in the layout.
    pub fn id(self) -> &'static str {
        match self {
            Panel::Wiring => "mech-wiring",
            Panel::Simulate => "mech-simulate",
            Panel::Electronics => "mech-electronics",
            Panel::Firmware => "mech-firmware",
            Panel::Calculate => "mech-calculate",
            Panel::Project => "mech-project",
            Panel::Motion => "mech-motion",
            Panel::Make => "mech-make",
            Panel::Prep => "mech-prep",
            Panel::Studio => "mech-studio",
            Panel::Systems => "mech-systems",
            Panel::Ecad => "mech-ecad",
            Panel::Fasteners => "mech-fasteners",
            Panel::Live => "mech-live",
        }
    }
    pub fn kind(self) -> &'static str {
        match self {
            Panel::Wiring => "mechatronics.wiring",
            Panel::Simulate => "mechatronics.simulate",
            Panel::Electronics => "mechatronics.electronics",
            Panel::Firmware => "mechatronics.firmware",
            Panel::Calculate => "mechatronics.calculate",
            Panel::Project => "mechatronics.project",
            Panel::Motion => "mechatronics.motion",
            Panel::Make => "mechatronics.make",
            Panel::Prep => "mechatronics.prep",
            Panel::Studio => "mechatronics.studio",
            Panel::Systems => "mechatronics.systems",
            Panel::Ecad => "mechatronics.ecad",
            Panel::Fasteners => "mechatronics.fasteners",
            Panel::Live => "mechatronics.live",
        }
    }
    /// The engine's name for the panel (its `panels/<name>.tsv` and its events' `panel`).
    pub fn engine(self) -> &'static str {
        match self {
            Panel::Wiring => "wiring",
            Panel::Simulate => "simulate",
            Panel::Electronics => "electronics",
            Panel::Firmware => "firmware",
            Panel::Calculate => "calculate",
            Panel::Project => "project",
            Panel::Motion => "motion",
            Panel::Make => "make",
            Panel::Prep => "prep",
            Panel::Studio => "studio",
            Panel::Systems => "systems",
            Panel::Ecad => "ecad",
            Panel::Fasteners => "fasteners",
            Panel::Live => "live",
        }
    }
    pub fn title_key(self) -> &'static str {
        match self {
            Panel::Wiring => "mech.panel.wiring",
            Panel::Simulate => "mech.panel.simulate",
            Panel::Electronics => "mech.panel.electronics",
            Panel::Firmware => "mech.panel.firmware",
            Panel::Calculate => "mech.panel.calculate",
            Panel::Project => "mech.panel.project",
            Panel::Motion => "mech.panel.motion",
            Panel::Make => "mech.panel.make",
            Panel::Prep => "mech.panel.prep",
            Panel::Studio => "mech.panel.studio",
            Panel::Systems => "mech.panel.systems",
            Panel::Ecad => "mech.panel.ecad",
            Panel::Fasteners => "mech.panel.fasteners",
            Panel::Live => "mech.panel.live",
        }
    }
    pub fn icon(self) -> &'static str {
        match self {
            Panel::Wiring => "spline",
            Panel::Simulate => "iso_analysis",
            Panel::Electronics => "dots",
            Panel::Firmware => "text",
            Panel::Calculate => "params",
            Panel::Project => "checkpoint",
            Panel::Motion => "joint",
            Panel::Make => "print_face",
            Panel::Prep => "iso_analysis",
            Panel::Studio => "iso_analysis",
            Panel::Systems => "iso_analysis",
            Panel::Ecad => "dots",
            Panel::Fasteners => "params",
            Panel::Live => "iso_analysis",
        }
    }
    /// Project keeps to the left with the Browser; the working panels open on the right.
    pub fn left(self) -> bool {
        self == Panel::Project
    }
    pub fn from_command(id: &str) -> Option<Panel> {
        Some(match id {
            "mech.wiring" => Panel::Wiring,
            "mech.simulate" => Panel::Simulate,
            "mech.electronics" => Panel::Electronics,
            "mech.firmware" => Panel::Firmware,
            "mech.calculate" => Panel::Calculate,
            "mech.project" => Panel::Project,
            "mech.motion" => Panel::Motion,
            "mech.make" => Panel::Make,
            "mech.prep" => Panel::Prep,
            "mech.studio" => Panel::Studio,
            "mech.systems" => Panel::Systems,
            "mech.ecad" => Panel::Ecad,
            "mech.fasteners" => Panel::Fasteners,
            "mech.live" => Panel::Live,
            _ => return None,
        })
    }
    /// The ribbon command that opens it.
    pub fn command(self) -> &'static str {
        match self {
            Panel::Wiring => "mech.wiring",
            Panel::Simulate => "mech.simulate",
            Panel::Electronics => "mech.electronics",
            Panel::Firmware => "mech.firmware",
            Panel::Calculate => "mech.calculate",
            Panel::Project => "mech.project",
            Panel::Motion => "mech.motion",
            Panel::Make => "mech.make",
            Panel::Prep => "mech.prep",
            Panel::Studio => "mech.studio",
            Panel::Systems => "mech.systems",
            Panel::Ecad => "mech.ecad",
            Panel::Fasteners => "mech.fasteners",
            Panel::Live => "mech.live",
        }
    }
}

/// One panel's values as the engine wrote them.
#[derive(Default, Clone)]
pub(crate) struct Data {
    values: BTreeMap<String, String>,
    stamp: Option<SystemTime>,
}

impl Data {
    pub(crate) fn get(&self, path: &str) -> &str {
        self.values.get(path).map_or("", String::as_str)
    }
    /// The numbers at `prefix/0`, `prefix/1`, … in order.
    pub(crate) fn series(&self, prefix: &str) -> Vec<f64> {
        let start = format!("{prefix}/");
        let mut v: Vec<(usize, f64)> = self
            .values
            .range(start.clone()..)
            .take_while(|(k, _)| k.starts_with(&start))
            .filter_map(|(k, x)| Some((k[start.len()..].parse::<usize>().ok()?, x.parse::<f64>().ok()?)))
            .collect();
        v.sort_by_key(|p| p.0);
        v.into_iter().map(|p| p.1).collect()
    }
    /// The rows of the table at `table` (`/wires`): each row's id and its values by column.
    pub(crate) fn rows(&self, table: &str) -> Vec<(String, BTreeMap<String, String>)> {
        let prefix = format!("{table}/");
        let mut rows: BTreeMap<usize, (String, BTreeMap<String, String>)> = BTreeMap::new();
        for (path, value) in self.values.range(prefix.clone()..) {
            let Some(rest) = path.strip_prefix(&prefix) else { break };
            let Some((index, column)) = rest.split_once('/') else { continue };
            let Ok(index) = index.parse::<usize>() else { continue };
            let row = rows.entry(index).or_default();
            if column == "id" {
                row.0 = value.clone();
            }
            row.1.insert(column.to_owned(), value.clone());
        }
        rows.into_values().collect()
    }
}

/// What the panels keep between frames.
#[derive(Default)]
pub struct UiState {
    open: [bool; 14],
    data: [Data; 14],
    /// The department the rail shows as current.
    pub department: Option<crate::mech_rail::Department>,
    /// A project start on the start page asked for this department once the design is up.
    pub pending_department: Option<crate::mech_rail::Department>,
    /// The prompt bar in the design view.
    pub prompt: crate::mech_prompt::Bar,
    /// The Motion and Make panels' own state (they run the app's commands directly).
    pub native: crate::mech_native::State,
    /// The Studio panel's own state.
    pub studio: crate::mech_studio::State,
    /// The Systems panel's own state.
    pub systems: crate::mech_systems::State,
    /// The PCB design panel's own state (its schematic and board).
    pub ecad: crate::mech_ecad::State,
    /// The Fasteners panel's own state.
    pub fasteners: crate::mech_fasteners::State,
    /// The Live simulation: powered boards, running programs, lit LEDs.
    pub live: crate::mech_live::State,
    /// Text being typed into a field, by panel and path, until it is sent.
    edits: BTreeMap<(usize, String), String>,
    /// Each table's picked row.
    picked: BTreeMap<(usize, String), String>,
    /// The tab shown in panels that have tabs.
    tabs: [usize; 14],
    counter: u64,
    checked: Option<web_time::Instant>,
}

pub fn open(app: &SolveApp, panel: Panel) -> bool {
    app.mechatronics.ui.open[panel.index()]
}

pub fn set_open(app: &mut SolveApp, panel: Panel, open: bool) {
    app.mechatronics.ui.open[panel.index()] = open;
    if open {
        reload(app, panel, true);
    }
}

fn bridge() -> Option<PathBuf> {
    crate::mechatronics::bridge_dir()
}

/// Read a panel's values again when the engine has rewritten them.
fn reload(app: &mut SolveApp, panel: Panel, force: bool) {
    let Some(file) = bridge().map(|b| b.join("panels").join(format!("{}.tsv", panel.engine()))) else { return };
    let stamp = std::fs::metadata(&file).and_then(|m| m.modified()).ok();
    let data = &mut app.mechatronics.ui.data[panel.index()];
    if !force && stamp == data.stamp {
        return;
    }
    let Ok(text) = std::fs::read_to_string(&file) else { return };
    let mut values = BTreeMap::new();
    for line in text.lines() {
        let mut parts = line.splitn(3, '\t');
        let (Some(path), Some(_kind), value) = (parts.next(), parts.next(), parts.next()) else { continue };
        values.insert(path.to_owned(), unescape(value.unwrap_or_default()));
    }
    *data = Data { values, stamp };
}

fn unescape(v: &str) -> String {
    let mut out = String::with_capacity(v.len());
    let mut chars = v.chars();
    while let Some(c) = chars.next() {
        if c == '\\' {
            match chars.next() {
                Some('t') => out.push('\t'),
                Some('n') => out.push('\n'),
                Some(other) => out.push(other),
                None => {}
            }
        } else {
            out.push(c);
        }
    }
    out
}

/// Every frame (cheap): the open panels' data when the engine changed it.
pub fn tick(app: &mut SolveApp) {
    let now = web_time::Instant::now();
    if app.mechatronics.ui.checked.is_some_and(|t| now.duration_since(t).as_millis() < 300) {
        return;
    }
    app.mechatronics.ui.checked = Some(now);
    for &panel in Panel::ALL {
        if open(app, panel) {
            reload(app, panel, false);
        }
    }
}

// ------------------------------------------------------------------------------------------ requests

/// Send what happened to the engine: run `pre/<entry>.tsv`'s model commands first, as the engine
/// asked, and hand it their results with the event.
pub fn send(app: &mut SolveApp, entry: &str, event: Value) {
    let Some(bridge) = bridge() else { return };
    app.mechatronics.ui.counter += 1;
    let stamp = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map(|d| d.as_millis()).unwrap_or_default();
    let job = format!("{stamp}-{}", app.mechatronics.ui.counter);
    let mut pre = Vec::new();
    let grant = format!("{}/", bridge.display()).replace('\\', "/");
    if let Ok(text) = std::fs::read_to_string(bridge.join("pre").join(format!("{entry}.tsv"))) {
        for line in text.lines() {
            let Some((command, args)) = line.split_once('\t') else { continue };
            let args = args.replace("{job}", &job).replace("grant:bridge/", &grant);
            let params: Value = serde_json::from_str(&args).unwrap_or_else(|_| json!({}));
            let result = crate::control::execute(app, command, params);
            let failed = result.is_err();
            pre.push(match result {
                Ok(v) => json!({"command": command, "ok": true, "result": v}),
                Err(e) => json!({"command": command, "ok": false, "error": e}),
            });
            if failed {
                app.set_status(format!("{command}: {}", pre.last().and_then(|p| p["error"].as_str()).unwrap_or_default()), true);
                break;
            }
        }
    }
    if entry == "sync"
        && let Ok(design) = crate::control::execute(app, "document.inspect", json!({}))
    {
        let _ = std::fs::write(bridge.join("design.json"), json!({"result": design}).to_string());
    }
    let request = json!({"entry": entry, "job": job, "params": {"ui_event": event}, "pre": pre});
    let dir = bridge.join("requests");
    let _ = std::fs::create_dir_all(&dir);
    let tmp = dir.join(format!(".{job}.tmp"));
    if std::fs::write(&tmp, request.to_string()).is_ok() {
        let _ = std::fs::rename(&tmp, dir.join(format!("{job}-{entry}.json")));
    }
}

/// A copy of a panel's values as the engine last wrote them.
pub(crate) fn data(app: &SolveApp, panel: Panel) -> Data {
    app.mechatronics.ui.data[panel.index()].clone()
}

pub(crate) fn press(app: &mut SolveApp, panel: Panel, entry: &str) {
    send(app, entry, json!({"panel": panel.engine(), "event": "press", "path": entry}));
}

pub(crate) fn set(app: &mut SolveApp, panel: Panel, path: &str, value: Value) {
    app.mechatronics.ui.data[panel.index()].values.insert(path.to_owned(), plain(&value));
    send(app, "set", json!({"panel": panel.engine(), "event": "change", "path": path, "value": value}));
}

pub(crate) fn pick(app: &mut SolveApp, panel: Panel, table: &str, row: &str) {
    app.mechatronics.ui.picked.insert((panel.index(), table.to_owned()), row.to_owned());
    send(app, "pick", json!({"panel": panel.engine(), "event": "select", "path": table, "row": row}));
}

fn plain(v: &Value) -> String {
    match v {
        Value::Object(m) if m.len() == 1 => m.values().next().map(plain).unwrap_or_default(),
        Value::String(s) => s.clone(),
        other => other.to_string(),
    }
}

/// A ribbon button of the ENGINEERING tab.
pub fn command(app: &mut SolveApp, id: &str) {
    if let Some(panel) = Panel::from_command(id) {
        let now = !open(app, panel);
        set_open(app, panel, now);
        if now && panel == Panel::Simulate {
            press(app, panel, "sync");
        }
        return;
    }
    let (panel, entry) = match id {
        "mech.route_wire" => (Panel::Wiring, "wire-route"),
        "mech.wires_3d" => (Panel::Wiring, "wire-3d"),
        "mech.harness_docs" => (Panel::Wiring, "wire-docs"),
        "mech.analyse" => (Panel::Simulate, "sim-run"),
        "mech.show_stress" => (Panel::Simulate, "sim-show"),
        "mech.parts" => {
            crate::mechatronics::open_parts_library(app);
            return;
        }
        "mech.export_urdf" => {
            set_open(app, Panel::Motion, true);
            crate::mech_native::export_robot(app, "urdf");
            return;
        }
        "mech.torque" => {
            set_open(app, Panel::Motion, true);
            crate::mech_native::torque_check(app);
            return;
        }
        "mech.print_check" => {
            set_open(app, Panel::Make, true);
            crate::mech_native::print_check(app);
            return;
        }
        "mech.export_stl" => {
            set_open(app, Panel::Make, true);
            crate::mech_native::export_body(app, "stl");
            return;
        }
        _ => return,
    };
    set_open(app, panel, true);
    press(app, panel, entry);
}

// ------------------------------------------------------------------------------------------ drawing

pub(crate) fn status(ui: &mut egui::Ui, d: &Data) {
    let state = d.get("/status/state");
    let message = d.get("/status/message");
    if state.is_empty() && message.is_empty() {
        ui_kit::text(ui, "Waiting for the engineering engine…", ui_kit::Text::Note("mech-status"));
        return;
    }
    let bad = matches!(state, "Failed" | "Fail" | "Needs a part" | "No geometry" | "Not added" | "Route not laid" | "Wires not shown")
        || state.contains("missing")
        || state.contains("not");
    ui_kit::text(ui, &format!("{state}. {message}"), ui_kit::Text::Report("mech-status", bad));
}

/// A row of buttons; returns the entry of the one pressed.
pub(crate) fn buttons(ui: &mut egui::Ui, list: &[(&str, &'static str)], primary: Option<&str>) -> Option<&'static str> {
    let mut hit = None;
    ui.horizontal_wrapped(|ui| {
        for (label, entry) in list {
            let style = if primary == Some(*entry) { ui_kit::Button::Primary } else { ui_kit::Button::Normal };
            if ui_kit::button(ui, *label, style).clicked() {
                hit = Some(*entry);
            }
        }
    });
    hit
}

pub(crate) fn heading(ui: &mut egui::Ui, text: &str) {
    ui.add_space(6.0);
    ui_kit::text(ui, text, ui_kit::Text::Heading(text));
}

/// A text or number field bound to the engine value at `path`; sent when Enter is pressed or the
/// field loses focus.
pub(crate) fn field(app: &mut SolveApp, ui: &mut egui::Ui, panel: Panel, label: &str, path: &str, number: bool) {
    let key = (panel.index(), path.to_owned());
    let current = app.mechatronics.ui.data[panel.index()].get(path).to_owned();
    ui.horizontal(|ui| {
        ui.add_sized([130.0, 20.0], egui::Label::new(label).truncate());
        let buffer = app.mechatronics.ui.edits.entry(key.clone()).or_insert_with(|| current.clone());
        let (_, response) = ui_kit::text_field_reserving(ui, buffer, "", 0.0);
        if !response.has_focus() && !response.lost_focus() && *buffer != current {
            *buffer = current.clone();
        }
        let commit = response.lost_focus() && *buffer != current;
        if commit {
            let text = buffer.trim().to_owned();
            let value =
                if number { text.parse::<f64>().map(|n| json!({"number": n})).unwrap_or(json!({"text": text})) } else { json!({"text": text}) };
            app.mechatronics.ui.edits.remove(&key);
            set(app, panel, path, value);
        }
    });
}

/// A choice from `options` bound to the engine value at `path`.
pub(crate) fn choice(app: &mut SolveApp, ui: &mut egui::Ui, panel: Panel, label: &str, path: &str, options: &[&str]) {
    let current = app.mechatronics.ui.data[panel.index()].get(path).to_owned();
    let mut index = options.iter().position(|o| *o == current).unwrap_or(0);
    let before = index;
    ui.horizontal(|ui| {
        ui.add_sized([130.0, 20.0], egui::Label::new(label).truncate());
        ui_kit::dropdown(ui, &format!("mech:{}:{path}", panel.engine()), &mut index, options);
    });
    if index != before
        && let Some(v) = options.get(index)
    {
        set(app, panel, path, json!({"text": v}));
    }
}

/// A table of the engine's rows at `table`; a click picks a row (sent to the engine when `pickable`).
pub(crate) fn table(app: &mut SolveApp, ui: &mut egui::Ui, panel: Panel, table: &str, columns: &[(&str, &str)], empty: &str, pickable: bool) {
    let rows = app.mechatronics.ui.data[panel.index()].rows(table);
    let picked = app.mechatronics.ui.picked.get(&(panel.index(), table.to_owned())).cloned();
    let cols: Vec<ui_kit::Column> = columns
        .iter()
        .enumerate()
        .map(|(i, (_, title))| if i == columns.len() - 1 { ui_kit::Column::new(title, 1.0).flex() } else { ui_kit::Column::new(title, 0.0) })
        .collect();
    let mut clicked = None;
    ui.push_id(table, |ui| {
        ui_kit::table_custom(ui, &format!("mech-{}{}", panel.engine(), table.replace('/', "-")), &cols, empty, |ui, t| {
            t.headers(ui, |_, _| false);
            for (id, values) in &rows {
                let selected = picked.as_deref() == Some(id.as_str());
                let response = t.row(ui, id, selected, |cells| {
                    for (key, _) in columns {
                        let v = values.get(*key).map_or("", String::as_str).to_owned();
                        cells.cell(|ui| ui_kit::text(ui, &v, ui_kit::Text::Cell));
                    }
                });
                if pickable && response.clicked() {
                    clicked = Some(id.clone());
                }
            }
        });
    });
    if let Some(id) = clicked {
        pick(app, panel, table, &id);
    }
}

pub(crate) fn tabs(app: &mut SolveApp, ui: &mut egui::Ui, panel: Panel, names: &[&str]) -> usize {
    let mut selected = app.mechatronics.ui.tabs[panel.index()].min(names.len().saturating_sub(1));
    ui.push_id("mech-tabs", |ui| ui_kit::segmented(ui, &mut selected, names, Default::default()));
    app.mechatronics.ui.tabs[panel.index()] = selected;
    selected
}

/// Draw one panel's contents (the shared panel host owns its title and frame).
pub fn draw(app: &mut SolveApp, ui: &mut egui::Ui, panel: Panel) {
    if !matches!(panel, Panel::Motion | Panel::Make | Panel::Studio | Panel::Systems | Panel::Ecad | Panel::Fasteners | Panel::Live)
        && crate::mechatronics::bundle_dir().is_none()
    {
        ui_kit::text(ui, "The engineering engine is not installed with this build.", ui_kit::Text::Report("mech-missing", true));
        return;
    }
    reload(app, panel, false);
    ui.spacing_mut().item_spacing.y = 4.0;
    // The panel host clips; a panel taller than its slot scrolls instead of losing its last rows.
    egui::ScrollArea::vertical().id_salt(("mech-panel-body", panel)).show(ui, |ui| match panel {
        Panel::Wiring => wiring(app, ui),
        Panel::Simulate => simulate(app, ui),
        Panel::Electronics => electronics(app, ui),
        Panel::Firmware => firmware(app, ui),
        Panel::Calculate => calculate(app, ui),
        Panel::Project => project(app, ui),
        Panel::Motion => crate::mech_native::motion(app, ui),
        Panel::Make => crate::mech_native::make(app, ui),
        Panel::Prep => crate::mech_prep::draw(app, ui),
        Panel::Studio => crate::mech_studio::draw(app, ui),
        Panel::Systems => crate::mech_systems::draw(app, ui),
        Panel::Ecad => crate::mech_ecad::draw(app, ui),
        Panel::Fasteners => crate::mech_fasteners::draw(app, ui),
        Panel::Live => crate::mech_live::draw(app, ui),
    });
}

const SIDES: &[&str] = &["x_min", "x_max", "y_min", "y_max", "z_min", "z_max"];
const MATERIALS: &[&str] = &[
    "pla",
    "petg",
    "abs",
    "asa",
    "nylon_pa12",
    "tpu_95a",
    "pc",
    "cf_nylon",
    "al6061_t6",
    "al7075_t6",
    "steel_s235",
    "steel_1045",
    "stainless_304",
    "brass_c360",
    "acetal_pom",
    "fr4",
];
const AWG: &[&str] = &["8", "10", "12", "14", "16", "18", "20", "22", "24", "26", "28", "30"];
const COLOURS: &[&str] = &["red", "black", "white", "blue", "green", "yellow", "orange", "brown", "violet", "grey", "pink", "green-yellow"];
const SERIES: &[&str] = &[
    "JST XH",
    "JST PH",
    "JST SH",
    "JST ZH",
    "JST GH",
    "JST VH",
    "Molex KK 254",
    "Molex Micro-Fit 3.0",
    "Molex Mini-Fit Jr",
    "Molex Pico-Blade",
    "Dupont 2.54",
    "XT30",
    "XT60",
    "XT90",
    "Screw terminal 5.08",
    "Screw terminal 3.5",
    "Wago 221",
    "Solder",
];
const INSULATION: &[&str] = &["PVC", "Silicone", "PTFE", "XLPE"];

fn wiring(app: &mut SolveApp, ui: &mut egui::Ui) {
    let p = Panel::Wiring;
    if let Some(entry) = buttons(
        ui,
        &[
            ("Route wire", "wire-route"),
            ("Show 3D wires", "wire-3d"),
            ("Harness documents", "wire-docs"),
            ("Add wire", "wire-add"),
            ("Delete wire", "wire-del"),
        ],
        Some("wire-route"),
    ) {
        press(app, p, entry);
    }
    status(ui, &app.mechatronics.ui.data[p.index()].clone());
    ui_kit::text(
        ui,
        "To route: pick a wire below, click the start connector's face in the view, Ctrl-click the end face (and faces to pass on the way), then Route wire.",
        ui_kit::Text::Note("mech-route-hint"),
    );
    match tabs(app, ui, p, &["Wires", "Connectors", "Checks", "Settings"]) {
        0 => {
            heading(ui, "New wire");
            field(app, ui, p, "From (connector:pin)", "/new/from", false);
            field(app, ui, p, "To (connector:pin)", "/new/to", false);
            field(app, ui, p, "Signal", "/new/signal", false);
            choice(app, ui, p, "Gauge (AWG)", "/new/awg", AWG);
            choice(app, ui, p, "Colour", "/new/color", COLOURS);
            field(app, ui, p, "Current (A)", "/new/current", true);
            field(app, ui, p, "Circuit voltage (V)", "/new/voltage", true);
            heading(ui, "Wires");
            table(
                app,
                ui,
                p,
                "/wires",
                &[
                    ("from", "From"),
                    ("to", "To"),
                    ("signal", "Signal"),
                    ("awg", "AWG"),
                    ("color", "Colour"),
                    ("current", "Current"),
                    ("length", "Routed"),
                    ("cut", "Cut"),
                    ("check", "Check"),
                ],
                "No wires yet: fill in New wire and press Add wire.",
                true,
            );
        }
        1 => {
            field(app, ui, p, "Connector", "/conn/id", false);
            choice(app, ui, p, "Series", "/conn/series", SERIES);
            field(app, ui, p, "Label", "/conn/label", false);
            table(
                app,
                ui,
                p,
                "/connectors",
                &[("id", "Connector"), ("series", "Series"), ("label", "Label"), ("pins", "Pins")],
                "No connectors yet.",
                true,
            );
        }
        2 => {
            table(app, ui, p, "/checks", &[("severity", "Severity"), ("wire", "Wire or route"), ("message", "Finding")], "No problems found.", false)
        }
        _ => {
            field(app, ui, p, "Slack (%)", "/settings/slack_pct", true);
            field(app, ui, p, "Allowance per end (mm)", "/settings/end_allow_mm", true);
            choice(app, ui, p, "Insulation", "/settings/insulation", INSULATION);
            field(app, ui, p, "Clearance to parts (mm)", "/settings/clearance_mm", true);
            field(app, ui, p, "Routing grid (mm)", "/settings/grid_mm", true);
        }
    }
}

fn simulate(app: &mut SolveApp, ui: &mut egui::Ui) {
    let p = Panel::Simulate;
    if let Some(entry) = buttons(
        ui,
        &[("Analyse", "sim-run"), ("Show stress in model", "sim-show"), ("Remove results", "sim-clear"), ("Refresh parts", "sync")],
        Some("sim-run"),
    ) {
        press(app, p, entry);
    }
    status(ui, &app.mechatronics.ui.data[p.index()].clone());
    heading(ui, "Part to analyse");
    table(app, ui, p, "/bodies", &[("name", "Body")], "No bodies yet: press Refresh parts.", true);
    heading(ui, "Material and loads");
    choice(app, ui, p, "Material", "/setup/material", MATERIALS);
    choice(app, ui, p, "Fixed side", "/setup/fixed", SIDES);
    choice(app, ui, p, "Load on side", "/setup/load_side", SIDES);
    field(app, ui, p, "Force X (N)", "/setup/fx", true);
    field(app, ui, p, "Force Y (N)", "/setup/fy", true);
    field(app, ui, p, "Force Z (N)", "/setup/fz", true);
    field(app, ui, p, "Mesh size (mm, 0 = auto)", "/setup/mesh", true);
    field(app, ui, p, "Safety factor wanted", "/setup/sf", true);
    heading(ui, "Results");
    table(
        app,
        ui,
        p,
        "/runs",
        &[("part", "Part"), ("verdict", "Verdict"), ("vm", "Peak MPa"), ("sf", "Safety"), ("u", "Deflection mm"), ("material", "Material")],
        "No analyses yet.",
        true,
    );
}

fn electronics(app: &mut SolveApp, ui: &mut egui::Ui) {
    let p = Panel::Electronics;
    if let Some(entry) = buttons(
        ui,
        &[
            ("New board", "elec-outline"),
            ("Open in KiCad", "elec-open"),
            ("Check rules", "elec-drc"),
            ("Make Gerbers", "elec-gerbers"),
            ("Fit board in model", "elec-fit"),
        ],
        None,
    ) {
        press(app, p, entry);
    }
    status(ui, &app.mechatronics.ui.data[p.index()].clone());
    heading(ui, "New board");
    field(app, ui, p, "File", "/board/file", false);
    field(app, ui, p, "Width (mm)", "/board/width", true);
    field(app, ui, p, "Height (mm)", "/board/height", true);
    field(app, ui, p, "Corner radius (mm)", "/board/corner", true);
    heading(ui, "Boards");
    table(app, ui, p, "/boards", &[("file", "Board"), ("checked", "Rules check")], "No boards in this project yet.", true);
    match tabs(app, ui, p, &["Circuit sim", "Bill of materials", "Documents"]) {
        0 => circuit_sim(app, ui),
        1 => table(
            app,
            ui,
            p,
            "/bom",
            &[("ref", "Ref"), ("description", "Part"), ("qty", "Qty"), ("unit_cost", "Each"), ("supplier", "Supplier")],
            "No BOM yet.",
            false,
        ),
        _ => table(app, ui, p, "/docs", &[("file", "Document")], "No documents yet.", true),
    }
}

fn firmware(app: &mut SolveApp, ui: &mut egui::Ui) {
    let p = Panel::Firmware;
    if let Some(entry) = buttons(
        ui,
        &[
            ("Build", "fw-build"),
            ("Test", "fw-test"),
            ("Upload", "fw-upload"),
            ("Monitor", "fw-monitor"),
            ("Open code", "fw-open"),
            ("New project", "fw-new"),
        ],
        Some("fw-build"),
    ) {
        press(app, p, entry);
    }
    status(ui, &app.mechatronics.ui.data[p.index()].clone());
    field(app, ui, p, "Firmware folder", "/fw/dir", false);
    field(app, ui, p, "Environment", "/fw/env", false);
    field(app, ui, p, "Baud rate", "/fw/baud", true);
    heading(ui, "Port");
    table(app, ui, p, "/ports", &[("device", "Port"), ("description", "Device")], "No serial ports found.", true);
    heading(ui, "Send to the board");
    let key = (p.index(), "/fw/send".to_owned());
    let mut sent = None;
    ui.horizontal(|ui| {
        let buffer = app.mechatronics.ui.edits.entry(key.clone()).or_default();
        let width = ui.available_width() - 70.0;
        let enter = ui.scope(|ui| {
            ui.set_max_width(width);
            ui_kit::text_field(ui, buffer, "").0
        });
        let go = ui_kit::button(ui, "Send", ui_kit::Button::Normal).clicked() || enter.inner;
        if go && !buffer.is_empty() {
            sent = Some(std::mem::take(buffer));
        }
    });
    if let Some(text) = sent {
        send(app, "fw-send", json!({"panel": "firmware", "event": "press", "path": "fw-send", "value": {"text": text}}));
    }
    heading(ui, "Output");
    let lines = app.mechatronics.ui.data[p.index()].rows("/log");
    egui::ScrollArea::vertical().id_salt("mech-fw-log").max_height(260.0).stick_to_bottom(true).show(ui, |ui| {
        for (_, values) in &lines {
            ui.label(egui::RichText::new(values.get("line").map_or("", String::as_str)).monospace());
        }
    });
}

fn calculate(app: &mut SolveApp, ui: &mut egui::Ui) {
    let p = Panel::Calculate;
    match tabs(app, ui, p, &["Generate", "Calculations"]) {
        0 => {
            if let Some(entry) = buttons(ui, &[("Generate into design", "gen-run"), ("Work out only", "gen-preview")], Some("gen-run")) {
                press(app, p, entry);
            }
            let d = app.mechatronics.ui.data[p.index()].clone();
            let (state, msg) = (d.get("/gen/state").to_owned(), d.get("/gen/message").to_owned());
            if !state.is_empty() {
                let bad = matches!(state.as_str(), "Failed" | "Not possible" | "Not inserted");
                ui_kit::text(ui, &format!("{state}. {msg}"), ui_kit::Text::Report("mech-gen-status", bad));
            }
            heading(ui, "Mechanism");
            table(app, ui, p, "/generators", &[("label", "Mechanism"), ("inputs", "Values")], "Waiting for the engine…", true);
            heading(ui, "Values");
            field(app, ui, p, "name=value, …", "/gen/values", false);
            heading(ui, "Result");
            table(app, ui, p, "/genres", &[("name", "Quantity"), ("value", "Value")], "Press Work out only or Generate.", false);
            table(app, ui, p, "/genwarn", &[("message", "Check")], "No warnings.", false);
        }
        _ => {
            if let Some(entry) = buttons(ui, &[("Calculate", "calc-run")], Some("calc-run")) {
                press(app, p, entry);
            }
            heading(ui, "Calculation");
            table(app, ui, p, "/catalog", &[("name", "Name"), ("summary", "What it works out")], "Waiting for the engine…", true);
            heading(ui, "Inputs");
            table(app, ui, p, "/inputs", &[("name", "Input"), ("about", "Meaning")], "Pick a calculation.", false);
            field(app, ui, p, "Values (name=value, …)", "/calc/inputs", false);
            heading(ui, "Result");
            table(app, ui, p, "/result", &[("name", "Result"), ("value", "Value")], "Press Calculate.", false);
        }
    }
}

fn circuit_sim(app: &mut SolveApp, ui: &mut egui::Ui) {
    let p = Panel::Electronics;
    if let Some(entry) = buttons(ui, &[("Run", "csim-run"), ("Run SPICE netlist (ngspice)", "csim-spice")], Some("csim-run")) {
        press(app, p, entry);
    }
    let d = app.mechatronics.ui.data[p.index()].clone();
    let (state, msg) = (d.get("/csim/state").to_owned(), d.get("/csim/message").to_owned());
    if !state.is_empty() {
        ui_kit::text(ui, &format!("{state}. {msg}"), ui_kit::Text::Report("mech-csim-status", state.starts_with("No") || state.contains("failed")));
    }
    table(app, ui, p, "/circuits", &[("label", "Circuit")], "Waiting for the engine…", true);
    field(app, ui, p, "Values", "/csim/values", false);
    field(app, ui, p, "Netlist file (.cir)", "/csim/netlist", false);
    chart(ui, &d);
    table(app, ui, p, "/csimres", &[("name", "Quantity"), ("value", "Value")], "", false);
}

/// A line chart of the engine's `/plot` series, in the workshop palette.
fn chart(ui: &mut egui::Ui, d: &Data) {
    let xs = d.series("/plot/x");
    if xs.len() < 2 {
        return;
    }
    let t = mstudio_theme::Tokens::get();
    let names: Vec<String> = d.get("/plot/names").split('\t').map(str::to_owned).collect();
    let logx = d.get("/plot/logx") == "1";
    let ys: Vec<Vec<f64>> = (0..names.len()).map(|j| d.series(&format!("/plot/y{j}"))).collect();
    let (w, h) = (ui.available_width().max(200.0), 190.0);
    let (rect, _) = ui.allocate_exact_size(egui::vec2(w, h), egui::Sense::hover());
    let painter = ui.painter_at(rect);
    painter.rect_filled(rect, 4.0, t.field);
    let plot = egui::Rect::from_min_max(rect.min + egui::vec2(44.0, 10.0), rect.max - egui::vec2(10.0, 26.0));
    let fx = |x: f64| if logx { x.max(1e-30).log10() } else { x };
    let (x0, x1) = (fx(xs[0]), fx(*xs.last().unwrap_or(&1.0)));
    let all: Vec<f64> = ys.iter().flatten().copied().filter(|v| v.is_finite()).collect();
    let (mut y0, mut y1) = all.iter().fold((f64::MAX, f64::MIN), |(a, b), v| (a.min(*v), b.max(*v)));
    if !(y0.is_finite() && y1.is_finite()) {
        return;
    }
    if (y1 - y0).abs() < 1e-12 {
        y0 -= 1.0;
        y1 += 1.0;
    }
    let pad = (y1 - y0) * 0.06;
    let (y0, y1) = (y0 - pad, y1 + pad);
    let map = |x: f64, y: f64| {
        egui::pos2(
            plot.left() + ((fx(x) - x0) / (x1 - x0).max(1e-30)) as f32 * plot.width(),
            plot.bottom() - ((y - y0) / (y1 - y0)) as f32 * plot.height(),
        )
    };
    let grid = egui::Stroke::new(1.0, t.border.gamma_multiply(0.5));
    let font = egui::FontId::proportional(t.font_small);
    for k in 0..=4 {
        let fy = y0 + (y1 - y0) * k as f64 / 4.0;
        let py = plot.bottom() - plot.height() * k as f32 / 4.0;
        painter.line_segment([egui::pos2(plot.left(), py), egui::pos2(plot.right(), py)], grid);
        painter.text(egui::pos2(plot.left() - 4.0, py), egui::Align2::RIGHT_CENTER, format!("{fy:.3}"), font.clone(), t.text_dim);
    }
    for k in 0..=4 {
        let px = plot.left() + plot.width() * k as f32 / 4.0;
        let xv = x0 + (x1 - x0) * k as f64 / 4.0;
        let label = if logx { format!("{:.3}", 10f64.powf(xv)) } else { format!("{xv:.3}") };
        painter.line_segment([egui::pos2(px, plot.top()), egui::pos2(px, plot.bottom())], grid);
        painter.text(egui::pos2(px, plot.bottom() + 4.0), egui::Align2::CENTER_TOP, label, font.clone(), t.text_dim);
    }
    let colours = [t.accent, t.library_highlights[3], t.library_highlights[2], t.library_highlights[0]];
    for (j, y) in ys.iter().enumerate() {
        let pts: Vec<egui::Pos2> = xs.iter().zip(y).filter(|(_, v)| v.is_finite()).map(|(x, v)| map(*x, *v)).collect();
        painter.add(egui::Shape::line(pts, egui::Stroke::new(1.8, colours[j % colours.len()])));
        painter.text(
            egui::pos2(plot.right() - 4.0, plot.top() + 4.0 + 14.0 * j as f32),
            egui::Align2::RIGHT_TOP,
            names.get(j).cloned().unwrap_or_default(),
            font.clone(),
            colours[j % colours.len()],
        );
    }
    painter.text(egui::pos2(plot.center().x, rect.bottom() - 4.0), egui::Align2::CENTER_BOTTOM, d.get("/plot/xlabel"), font, t.text_dim);
}

fn project(app: &mut SolveApp, ui: &mut egui::Ui) {
    let p = Panel::Project;
    if let Some(entry) = buttons(ui, &[("Design package", "proj-package"), ("Open folder", "proj-folder")], None) {
        press(app, p, entry);
    }
    let d = app.mechatronics.ui.data[p.index()].clone();
    let overview = [
        ("Project", "/overview/project"),
        ("Stage", "/overview/stage"),
        ("Specification", "/overview/spec"),
        ("Requirements review", "/overview/srr"),
        ("Preliminary design review", "/overview/pdr"),
        ("Critical design review", "/overview/cdr"),
        ("Production readiness", "/overview/prr"),
        ("Requirements covered by design", "/overview/coverage"),
        ("Requirements verified", "/overview/verified"),
    ];
    for (label, path) in overview {
        let v = d.get(path);
        if !v.is_empty() {
            ui.horizontal(|ui| {
                ui.add_sized([190.0, 18.0], egui::Label::new(label).truncate());
                ui_kit::text(ui, v, ui_kit::Text::Inline);
            });
        }
    }
    heading(ui, "Projects");
    table(app, ui, p, "/projects", &[("name", "Project")], "No projects yet: ask the Chief Engineer in the Assistant to start one.", true);
    match tabs(app, ui, p, &["Requirements", "Reviews", "Failure modes", "Risks", "Decisions"]) {
        0 => table(
            app,
            ui,
            p,
            "/requirements",
            &[("id", "Id"), ("text", "Requirement"), ("target", "Target"), ("verification", "Verified by"), ("vv", "Status")],
            "No requirements yet.",
            false,
        ),
        1 => table(
            app,
            ui,
            p,
            "/findings",
            &[("gate", "Review"), ("severity", "Severity"), ("finding", "Finding"), ("owner", "Owner"), ("action", "Action")],
            "No review findings.",
            false,
        ),
        2 => table(
            app,
            ui,
            p,
            "/fmea",
            &[("id", "Id"), ("item", "Item"), ("mode", "Failure mode"), ("rpn", "RPN"), ("ap", "Priority"), ("action", "Action")],
            "No failure modes recorded.",
            false,
        ),
        3 => table(
            app,
            ui,
            p,
            "/risks",
            &[("id", "Id"), ("title", "Risk"), ("level", "Level"), ("mitigation", "Mitigation")],
            "No risks recorded.",
            false,
        ),
        _ => table(app, ui, p, "/decisions", &[("t", "When"), ("by", "By"), ("decision", "Decision")], "No decisions yet.", false),
    }
}
