//! The PCB design panel and its editor window: a native schematic editor, a native PCB layout,
//! ECAD-MCAD co-design with the 3D model, and a parts and BOM manager, in the manner of Altium
//! Designer. The data and the checks live in `mech_ecad_model.rs`; this draws and edits them.
//!
//! * Schematic: place parts from the library, draw wires (with T-junctions), net labels and power
//!   ports; drag parts with their wires; rotate; annotate; electrical rule check.
//! * PCB: update the board from the schematic, place and rotate parts on either side, route tracks
//!   at 45° with vias between the two copper layers, copper pours, ratsnest, design rule check,
//!   fabrication outputs (Gerber, drill, pick-and-place).
//! * MCAD: push the board and its parts into the 3D model, take the board's size from a body of
//!   the enclosure, and check the board fits (clearance to every other body).
//! * BOM: lines grouped by value, footprint and part number, with part numbers, supplier codes and
//!   prices, costed for a number of boards; BOM and JLCPCB exports; the AI team can source parts.
use std::collections::{BTreeMap, HashMap};
use std::path::PathBuf;

use egui::{Color32, Pos2, Rect, Sense, Stroke, Vec2, pos2, vec2};
use serde_json::{Value, json};

use crate::SolveApp;
use crate::mech_ecad_model::{self as m, Design, GRID, Kind, LIBRARY, Label, P, Part, Wire};
use crate::ui_kit::{self, BackingTooltipExt as _};

#[path = "mech_ecad_edit.rs"]
mod edit;
#[path = "mech_ecad_sim_ui.rs"]
mod sim_ui;
pub use edit::owns_keys;

#[derive(Clone, Copy, PartialEq, Eq, Default)]
enum Tool {
    #[default]
    Select,
    Place,
    Wire,
    Label,
    Delete,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Default)]
enum PTool {
    #[default]
    Select,
    Route,
    Via,
    Delete,
}

pub struct State {
    d: Design,
    path: Option<PathBuf>,
    loaded: bool,
    dirty: bool,
    open: bool,
    view: usize,
    status: (String, bool),
    history: edit::History,
    /// Whether the editor window has the keys, and the last frame it was drawn in.
    focused: bool,
    drawn: u64,
    // schematic
    sch_off: Vec2,
    sch_zoom: f32,
    /// Show the whole schematic, or board, at the next frame.
    sch_fit: bool,
    pcb_fit: bool,
    tool: Tool,
    lib: usize,
    /// The package the picked library part is placed in.
    lib_option: usize,
    /// The library group shown: 0 is all of them.
    lib_group: usize,
    lib_filter: String,
    place_rot: u8,
    wire_from: Option<P>,
    sel: Option<usize>,
    drag: Option<(usize, P, Vec<(usize, bool)>)>,
    label_name: String,
    erc: Vec<String>,
    sim: sim_ui::Sim,
    // pcb
    pcb_off: Vec2,
    pcb_zoom: f32,
    ptool: PTool,
    route: Vec<P>,
    route_net: String,
    layer: u8,
    width: String,
    pdrag: Option<(usize, P)>,
    /// The picked piece of track.
    tsel: Option<usize>,
    drc: Vec<(String, P)>,
    /// The board changed since that check.
    drc_old: bool,
    rats: bool,
    pour_net: usize,
    // bom
    boards: String,
    bom_sel: Option<usize>,
    bom_edit: [String; 4],
    // kicad footprints
    kicad_dir: String,
    fp_search: String,
    fp_hits: Vec<PathBuf>,
    // 3D
    origin: String,
    pushed: Vec<String>,
    /// The designator each pushed body belongs to.
    owner: HashMap<String, String>,
    /// The design the 3D model shows.
    shown: Option<Design>,
    /// What Check fit found, once it was run.
    fit_done: bool,
    fit: Vec<String>,
    name_edit: String,
}

impl Default for State {
    fn default() -> Self {
        State {
            d: Design { name: "board".into(), ..Default::default() },
            path: None,
            loaded: false,
            dirty: false,
            open: false,
            view: 0,
            status: (String::new(), false),
            history: Default::default(),
            focused: false,
            drawn: 0,
            sch_off: vec2(120.0, 80.0),
            sch_zoom: 6.0,
            sch_fit: false,
            pcb_fit: false,
            tool: Tool::Select,
            lib: 0,
            lib_option: 0,
            lib_group: 0,
            lib_filter: String::new(),
            place_rot: 0,
            wire_from: None,
            sel: None,
            drag: None,
            label_name: "SDA".into(),
            erc: Vec::new(),
            sim: Default::default(),
            pcb_off: vec2(80.0, 420.0),
            pcb_zoom: 8.0,
            ptool: PTool::Select,
            route: Vec::new(),
            route_net: String::new(),
            layer: 0,
            width: "0.25".into(),
            pdrag: None,
            tsel: None,
            drc: Vec::new(),
            drc_old: false,
            rats: true,
            pour_net: 0,
            boards: "5".into(),
            bom_sel: None,
            bom_edit: Default::default(),
            kicad_dir: String::new(),
            fp_search: String::new(),
            fp_hits: Vec::new(),
            origin: "0 0 0".into(),
            pushed: Vec::new(),
            owner: HashMap::new(),
            shown: None,
            fit_done: false,
            fit: Vec::new(),
            name_edit: String::new(),
        }
    }
}

fn st(app: &mut SolveApp) -> &mut State {
    &mut app.mechatronics.ui.ecad
}

fn run(app: &mut SolveApp, command: &str, params: Value) -> Result<Value, String> {
    crate::control::execute(app, command, params)
}

fn num(v: &str, d: f64) -> f64 {
    v.trim().parse::<f64>().ok().filter(|x| x.is_finite()).unwrap_or(d)
}

fn say(s: &mut State, text: impl Into<String>, bad: bool) {
    s.status = (text.into(), bad);
}

fn home() -> PathBuf {
    std::env::var_os(if cfg!(windows) { "USERPROFILE" } else { "HOME" }).map(PathBuf::from).unwrap_or_default()
}

fn ecad_dir() -> PathBuf {
    home().join("mstudio-team").join("ecad")
}

fn safe(name: &str) -> String {
    let s: String = name.chars().map(|c| if c.is_alphanumeric() || c == '-' || c == '_' { c } else { '_' }).collect();
    if s.is_empty() { "board".into() } else { s }
}

// ------------------------------------------------------------------------------------------ files

fn file_for(s: &State) -> PathBuf {
    s.path.clone().unwrap_or_else(|| ecad_dir().join(safe(&s.d.name)).join(format!("{}.ecad.json", safe(&s.d.name))))
}

/// Write a file whole or not at all: a write that fails leaves the old one.
fn write_whole(path: &std::path::Path, text: &str) -> std::io::Result<()> {
    if let Some(dir) = path.parent() {
        std::fs::create_dir_all(dir)?;
    }
    let part = path.with_extension("part");
    std::fs::write(&part, text)?;
    std::fs::rename(&part, path)
}

fn save(s: &mut State) {
    edit::settle(s);
    let path = file_for(s);
    match serde_json::to_string_pretty(&s.d).map_err(std::io::Error::from).and_then(|text| write_whole(&path, &text)) {
        Ok(()) => {
            s.path = Some(path.clone());
            s.dirty = false;
            say(s, format!("Saved {}", path.display()), false);
        }
        Err(e) => say(s, e.to_string(), true),
    }
}

/// What the checks found and the BOM line picked belong to one board: another board starts without them.
fn forget_findings(s: &mut State) {
    s.erc.clear();
    s.drc.clear();
    s.drc_old = false;
    s.fit.clear();
    s.bom_sel = None;
}

/// Save changes before another board takes their place; false when that failed.
fn keep_changes(s: &mut State) -> bool {
    if s.dirty {
        save(s);
    }
    !s.dirty
}

fn load_from(s: &mut State, path: PathBuf) {
    match std::fs::read_to_string(&path).map_err(|e| e.to_string()).and_then(|t| serde_json::from_str::<Design>(&t).map_err(|e| e.to_string())) {
        Ok(d) => {
            s.d = d;
            s.path = Some(path);
            s.dirty = false;
            forget_findings(s);
            (s.shown, s.fit_done) = (None, false);
            edit::restart(s);
            say(s, format!("Opened {}.", s.d.name), false);
        }
        Err(e) => say(s, e, true),
    }
}

/// The boards saved so far, newest first.
fn saved_boards() -> Vec<PathBuf> {
    let mut v: Vec<(std::time::SystemTime, PathBuf)> = Vec::new();
    if let Ok(dirs) = std::fs::read_dir(ecad_dir()) {
        for d in dirs.flatten() {
            if let Ok(files) = std::fs::read_dir(d.path()) {
                for f in files.flatten() {
                    let p = f.path();
                    if p.to_string_lossy().ends_with(".ecad.json") {
                        let t = f.metadata().and_then(|m| m.modified()).unwrap_or(std::time::UNIX_EPOCH);
                        v.push((t, p));
                    }
                }
            }
        }
    }
    v.sort_by_key(|x| std::cmp::Reverse(x.0));
    v.into_iter().map(|x| x.1).collect()
}

fn ensure_loaded(s: &mut State) {
    if s.loaded {
        return;
    }
    s.loaded = true;
    if let Some(p) = saved_boards().into_iter().next() {
        load_from(s, p);
        s.status = (String::new(), false);
    }
}

// ------------------------------------------------------------------------------------------ side panel

pub fn draw(app: &mut SolveApp, ui: &mut egui::Ui) {
    ensure_loaded(st(app));
    {
        let s = st(app);
        let (msg, bad) = s.status.clone();
        if !msg.is_empty() {
            ui_kit::text(ui, &msg, ui_kit::Text::Report("mech-ecad-status", bad));
        }
        let parts = s.d.parts.iter().filter(|p| p.is_real()).count();
        let nets = s.d.netlist().nets.len();
        let routed = if s.d.tracks.is_empty() { String::from("not routed") } else { format!("{} tracks, {} vias", s.d.tracks.len(), s.d.vias.len()) };
        ui_kit::text(
            ui,
            &format!(
                "{}{}: {parts} parts, {nets} nets, board {:.1} × {:.1} mm, {routed}.",
                s.d.name,
                if s.dirty { " (not saved)" } else { "" },
                s.d.board.width,
                s.d.board.height
            ),
            ui_kit::Text::Note("mech-ecad-summary"),
        );
    }
    let mut action = None;
    ui.horizontal_wrapped(|ui| {
        for (label, id, primary) in [
            ("Open editor", "editor", true),
            ("Schematic", "sch", false),
            ("PCB", "pcb", false),
            ("BOM", "bom", false),
            ("Save", "save", false),
            ("New board", "new", false),
        ] {
            if ui_kit::button(ui, label, if primary { ui_kit::Button::Primary } else { ui_kit::Button::Normal }).clicked() {
                action = Some(id);
            }
        }
    });
    if matches!(action, Some("editor" | "sch" | "pcb" | "bom")) {
        st(app).focused = true;
    }
    match action {
        Some("editor") => st(app).open = true,
        Some("sch") => {
            st(app).open = true;
            st(app).view = 0;
        }
        Some("pcb") => {
            st(app).open = true;
            st(app).view = 1;
        }
        Some("bom") => {
            st(app).open = true;
            st(app).view = 2;
        }
        Some("save") => save(st(app)),
        Some("new") => {
            let s = st(app);
            // An earlier board of that name keeps its file.
            let taken = |name: &str| ecad_dir().join(safe(name)).join(format!("{}.ecad.json", safe(name))).exists();
            if taken(s.name_edit.trim()) && !s.name_edit.trim().is_empty() {
                return say(s, tr!("pcb.new.taken", name = s.name_edit.trim()), true);
            }
            if !keep_changes(s) {
                return;
            }
            let free = || (1..).map(|k| format!("board{k}")).find(|n| !taken(n)).unwrap_or_default();
            let name = if s.name_edit.trim().is_empty() { free() } else { s.name_edit.trim().to_owned() };
            s.d = Design { name: name.clone(), ..Default::default() };
            s.path = None;
            forget_findings(s);
            (s.shown, s.fit_done) = (None, false);
            edit::restart(s);
            s.dirty = true;
            s.focused = true;
            s.open = true;
            s.view = 0;
            say(s, format!("New board {name}: place parts in the schematic."), false);
        }
        _ => {}
    }
    {
        let s = st(app);
        ui.horizontal(|ui| {
            ui.add_sized([130.0, 20.0], egui::Label::new("New board name").truncate());
            ui_kit::text_field(ui, &mut s.name_edit, "motor_driver");
        });
    }
    ui.add_space(6.0);
    ui_kit::text(ui, "Boards", ui_kit::Text::Heading("Boards"));
    let boards = saved_boards();
    let current = st(app).path.clone();
    let mut pick = None;
    for b in boards.iter().take(12) {
        let name = b.file_name().and_then(|x| x.to_str()).unwrap_or("").trim_end_matches(".ecad.json").to_owned();
        let on = current.as_ref() == Some(b);
        if ui_kit::button(ui, name, if on { ui_kit::Button::SmallSelected } else { ui_kit::Button::Small }).clicked() {
            pick = Some(b.clone());
        }
    }
    if let Some(p) = pick
        && keep_changes(st(app))
    {
        load_from(st(app), p);
    }
    ui.add_space(6.0);
    ui_kit::text(ui, "With the 3D model", ui_kit::Text::Heading("With the 3D model"));
    {
        let s = st(app);
        ui.horizontal(|ui| {
            ui.add_sized([130.0, 20.0], egui::Label::new("Board origin (mm)").truncate());
            ui_kit::text_field(ui, &mut s.origin, "x y z");
        });
    }
    let mut act = None;
    ui.horizontal_wrapped(|ui| {
        for (label, id) in [("Push board to 3D", "push"), ("Size from selected body", "size"), ("Check fit", "fit"), ("Remove from 3D", "remove")] {
            if ui_kit::button(ui, label, ui_kit::Button::Normal).clicked() {
                act = Some(id);
            }
        }
    });
    match act {
        Some("push") => push_3d(app),
        Some("size") => size_from_body(app),
        Some("fit") => check_fit(app),
        Some("remove") => {
            remove_3d(app);
            say(st(app), "The board is out of the 3D model.", false);
        }
        _ => {}
    }
    let behind = {
        let s = st(app);
        s.shown.as_ref().is_some_and(|d| !same_in_3d(d, &s.d))
    };
    if behind {
        ui_kit::text(ui, tr!("pcb.3d.old"), ui_kit::Text::Note("mech-ecad-3d-old"));
    }
    let fit = st(app).fit.clone();
    for f in fit {
        ui_kit::text(ui, &f, ui_kit::Text::Note("mech-ecad-fit"));
    }
    ui.add_space(6.0);
    ui_kit::text(ui, "Outputs", ui_kit::Text::Heading("Outputs"));
    let mut out = None;
    ui.horizontal_wrapped(|ui| {
        for (label, id) in [
            ("Gerbers + drill", "fab"),
            ("BOM + pick-and-place", "bom"),
            ("Netlist", "net"),
            ("SPICE netlist", "spice"),
            ("Ask the AI team to source parts", "ai"),
        ] {
            if ui_kit::button(ui, label, ui_kit::Button::Normal).clicked() {
                out = Some(id);
            }
        }
    });
    match out {
        Some("fab") => fabrication(st(app)),
        Some("bom") => write_bom(st(app)),
        Some("net") => write_netlist(st(app)),
        Some("spice") => write_spice(st(app)),
        Some("ai") => ask_sourcing(app, ui.ctx()),
        _ => {}
    }
    if st(app).open {
        editor(app, ui.ctx());
    }
}

// ------------------------------------------------------------------------------------------ outputs

fn out_dir(s: &State) -> PathBuf {
    file_for(s).parent().map(PathBuf::from).unwrap_or_else(ecad_dir)
}

fn fabrication(s: &mut State) {
    edit::settle(s);
    let drc = s.d.drc();
    let dir = out_dir(s).join("fabrication");
    let files = s.d.fabrication();
    let r = std::fs::create_dir_all(&dir).and_then(|_| {
        for (n, t) in &files {
            std::fs::write(dir.join(n), t)?;
        }
        std::fs::write(dir.join(format!("{}-pos.csv", s.d.name)), s.d.cpl())
    });
    match r {
        Ok(()) => say(
            s,
            format!(
                "{} files in {}{}",
                files.len() + 1,
                dir.display(),
                if drc.is_empty() {
                    ". Rule check clean.".to_string()
                } else {
                    format!(". Rule-check findings: {}. Fix them before ordering.", drc.len())
                }
            ),
            !drc.is_empty(),
        ),
        Err(e) => say(s, e.to_string(), true),
    }
    s.drc = drc;
    s.drc_old = false;
}

fn write_bom(s: &mut State) {
    let dir = out_dir(s).join("assembly");
    let boards = num(&s.boards, 1.0).max(1.0) as usize;
    let r = std::fs::create_dir_all(&dir)
        .and_then(|_| std::fs::write(dir.join(format!("{}-bom.csv", s.d.name)), s.d.bom_csv(boards)))
        .and_then(|_| std::fs::write(dir.join(format!("{}-bom-jlcpcb.csv", s.d.name)), s.d.jlc_bom()))
        .and_then(|_| std::fs::write(dir.join(format!("{}-cpl-jlcpcb.csv", s.d.name)), s.d.cpl()));
    match r {
        Ok(()) => say(s, format!("BOM, JLCPCB BOM and pick-and-place in {}", dir.display()), false),
        Err(e) => say(s, e.to_string(), true),
    }
}

fn write_netlist(s: &mut State) {
    let nl = s.d.netlist();
    let mut t = String::from("net,designator,pad,pin name\n");
    let mut pads: Vec<(&String, &m::PinRef)> = nl.of_pin.iter().map(|(pin, net)| (net, pin)).collect();
    pads.sort();
    for (net, (p, pad)) in pads {
        let part = &s.d.parts[*p];
        t.push_str(&format!("\"{net}\",{},{pad},\"{}\"\n", part.refdes, part.name_of(pad)));
    }
    let path = out_dir(s).join(format!("{}-netlist.csv", s.d.name));
    match path.parent().map(std::fs::create_dir_all).unwrap_or(Ok(())).and_then(|_| std::fs::write(&path, t)) {
        Ok(()) => say(s, format!("Netlist: {}", path.display()), false),
        Err(e) => say(s, e.to_string(), true),
    }
}

fn write_spice(s: &mut State) {
    let text = s.d.spice();
    let left_out = text.lines().filter(|l| l.starts_with("* left out")).count();
    let path = out_dir(s).join(format!("{}.cir", s.d.name));
    match path.parent().map(std::fs::create_dir_all).unwrap_or(Ok(())).and_then(|_| std::fs::write(&path, text)) {
        Ok(()) => say(
            s,
            format!(
                "SPICE netlist with approximate models: {}{}",
                path.display(),
                if left_out == 0 { String::new() } else { format!(". {left_out} parts have no model and are left out.") }
            ),
            left_out > 0,
        ),
        Err(e) => say(s, e.to_string(), true),
    }
}

fn ask_sourcing(app: &mut SolveApp, ctx: &egui::Context) {
    let s = &app.mechatronics.ui.ecad;
    let mut text = format!(
        "Source the parts for the board {} ({} boards). For each line give a manufacturer part number, the LCSC code (C…) if JLCPCB can assemble it, the unit price at that quantity and stock. Lines:\n",
        s.d.name, s.boards
    );
    for l in s.d.bom() {
        text.push_str(&format!("- {} × {}: {} {} {}\n", l.refs.len(), l.refs.join(","), l.value, l.footprint, l.mpn));
    }
    crate::agent_chat::send(app, ctx, text);
    say(st(app), "Sent the BOM to the AI team; their answer is in the prompt bar card and the Assistant.", false);
}

// ------------------------------------------------------------------------------------------ MCAD

fn origin(s: &State) -> [f64; 3] {
    let v: Vec<f64> = s.origin.replace(',', " ").split_whitespace().filter_map(|x| x.parse().ok()).collect();
    [v.first().copied().unwrap_or(0.0), v.get(1).copied().unwrap_or(0.0), v.get(2).copied().unwrap_or(0.0)]
}

fn remove_3d(app: &mut SolveApp) {
    let pushed = std::mem::take(&mut st(app).pushed);
    st(app).owner.clear();
    st(app).fit.clear();
    (st(app).shown, st(app).fit_done) = (None, false);
    // Parts from the library are components named after the board and the part.
    let stem = format!("PCB {} ", st(app).d.name);
    let list = run(app, "component.list", json!({"compact": true})).unwrap_or(Value::Null);
    for c in list["components"].as_array().into_iter().flatten().filter_map(|c| c["name"].as_str()) {
        if c.strip_prefix(&stem).is_some_and(|r| !r.is_empty() && !r.contains(' ')) {
            let _ = run(app, "component.delete", json!({"component": c}));
        }
    }
    let existing: Vec<String> = run(app, "document.inspect", json!({}))
        .ok()
        .and_then(|v| v["bodies"].as_array().cloned())
        .unwrap_or_default()
        .iter()
        .filter_map(|b| b["name"].as_str().map(str::to_owned))
        .collect();
    let prefix = format!("PCB {}", st(app).d.name);
    let gone: Vec<String> = existing.into_iter().filter(|b| pushed.contains(b) || b == &prefix || b.starts_with(&format!("{prefix} "))).collect();
    if !gone.is_empty() {
        let _ = run(app, "solid.remove", json!({"bodies": gone}));
    }
}

/// The parts library's STEP files by part id; None when it is missing or older than the packages.
fn library_steps() -> Option<HashMap<String, PathBuf>> {
    let dir = crate::mechatronics::parts_folder()?;
    let index: HashMap<String, String> = serde_json::from_str(&std::fs::read_to_string(dir.join("index.json")).ok()?).ok()?;
    // Older libraries have parts of the same names whose pins are elsewhere; this one came with the packages.
    index.contains_key("multiwatt-15-package-vertical").then(|| index.into_iter().map(|(id, rel)| (id, dir.join(rel))).collect())
}

/// Where a part goes on the 3D board: three rows, the translation last. A part on the bottom is turned
/// over about its y axis, as its pads are mirrored.
fn placement(at: P, deg: f64, top: bool, z: f64) -> [f64; 12] {
    let (sn, c) = deg.to_radians().sin_cos();
    let f = if top { 1.0 } else { -1.0 };
    [c * f, -sn, 0.0, at[0], sn * f, c, 0.0, at[1], 0.0, 0.0, f, z]
}

/// Put one part on the 3D board: its bodies, and whether it is the library's part and not a plain box.
fn place_3d(app: &mut SolveApp, d: &Design, i: usize, o: [f64; 3], steps: Option<&HashMap<String, PathBuf>>) -> Option<(Vec<String>, bool)> {
    let (p, thick) = (d.parts.get(i)?, d.board.thickness);
    let (at, rot, top) = p.pcb?;
    let f = d.fp(&p.footprint).filter(|f| f.height > 0.0)?;
    let name = format!("PCB {} {}", d.name, p.refdes);
    // A footprint read from a file may not match the library part, so it stays a box.
    let step = steps.filter(|_| !d.custom.contains_key(&p.footprint)).and_then(|m| m.get(p.model())).filter(|f| f.is_file());
    if let Some(step) = step {
        let at = [o[0] + at[0], o[1] + at[1]];
        let m = placement(at, rot, top, if top { o[2] + thick } else { o[2] });
        if let Ok(v) = run(app, "file.insert_step", json!({"path": step.to_string_lossy(), "name": name, "matrix": m.to_vec()})) {
            return Some((v["bodies"].as_array().into_iter().flatten().filter_map(|x| x.as_str().map(str::to_owned)).collect(), true));
        }
    }
    let quarter = ((rot / 90.0).round() as i64).rem_euclid(2) == 1;
    let h = if quarter { [f.half[1], f.half[0]] } else { f.half };
    let (lx, ly) = (2.0 * h[0] * 0.9, 2.0 * h[1] * 0.9);
    let z = if top { o[2] + thick } else { o[2] - f.height };
    run(
        app,
        "solid.box",
        json!({"length": lx, "width": ly, "height": f.height, "center": [o[0] + at[0], o[1] + at[1], z + f.height / 2.0], "body_name": name, "operation": "new"}),
    )
    .ok()?;
    let colour = match p.kind {
        Kind::Connector => "#e8e4da",
        Kind::Led => "#8bd17c",
        Kind::Polarized => "#5b6f8f",
        _ => "#2a2c30",
    };
    let _ = run(app, "appearance.assign", json!({"bodies": [name.clone()], "color": colour}));
    Some((vec![name], false))
}

/// What the 3D model shows of a part.
fn in_3d(p: &Part) -> (&str, &str, &str, Option<(P, f64, bool)>) {
    (&p.refdes, &p.footprint, p.model(), p.pcb)
}

/// Whether the 3D board itself is the same: its size and the holes of 2 mm and over.
fn same_board_in_3d(a: &Design, b: &Design) -> bool {
    let holes = |d: &Design| -> Vec<(P, f64)> { d.pads(&m::Netlist::default()).iter().filter(|p| p.drill >= 2.0).map(|p| (p.at, p.drill)).collect() };
    let size = |d: &Design| (d.board.width, d.board.height, d.board.thickness, d.board.corner);
    a.name == b.name && size(a) == size(b) && holes(a) == holes(b)
}

fn same_in_3d(a: &Design, b: &Design) -> bool {
    a.board_parts().iter().map(|i| in_3d(&a.parts[*i])).eq(b.board_parts().iter().map(|i| in_3d(&b.parts[*i]))) && same_board_in_3d(a, b)
}

/// Whether a part that the 3D model shows has another package now.
fn other_packages(shown: &Design, d: &Design) -> bool {
    shown.parts.iter().any(|a| d.parts.iter().any(|b| a.refdes == b.refdes && a.pcb.is_some() && a.footprint != b.footprint))
}

/// Bring the 3D model up to the board: only the parts that changed, or everything when the board did.
/// Check fit runs again if it was run before.
fn sync_3d(app: &mut SolveApp) {
    let (d, o, fitted) = {
        let s = &app.mechatronics.ui.ecad;
        (s.d.clone(), origin(s), s.fit_done)
    };
    let Some(shown) = st(app).shown.clone() else { return };
    let said = st(app).status.clone();
    if same_board_in_3d(&shown, &d) {
        let steps = library_steps();
        let (old, new) = (shown.board_parts(), d.board_parts());
        for i in &old {
            let a = in_3d(&shown.parts[*i]);
            if new.iter().any(|k| in_3d(&d.parts[*k]) == a) {
                continue;
            }
            let name = format!("PCB {} {}", shown.name, a.0);
            if run(app, "component.delete", json!({"component": name})).is_err() {
                let _ = run(app, "solid.remove", json!({"bodies": [name.clone()]}));
            }
            let s = st(app);
            let refdes = a.0;
            let gone: Vec<String> = s.owner.iter().filter(|(_, r)| r.as_str() == refdes).map(|(b, _)| b.clone()).collect();
            s.pushed.retain(|b| *b != name && !gone.contains(b));
            s.owner.retain(|_, r| r.as_str() != refdes);
        }
        for i in &new {
            let b = in_3d(&d.parts[*i]);
            if old.iter().any(|k| in_3d(&shown.parts[*k]) == b) {
                continue;
            }
            if let Some((bodies, library)) = place_3d(app, &d, *i, o, steps.as_ref()) {
                let s = st(app);
                if library {
                    s.owner.extend(bodies.iter().map(|x| (x.clone(), b.0.to_owned())));
                }
                s.pushed.extend(bodies);
            }
        }
        st(app).shown = Some(d);
    } else {
        push_3d(app);
    }
    if fitted {
        check_fit(app);
    }
    // What was said about the change matters more than that the model followed.
    if !said.0.is_empty() {
        let s = st(app);
        let text = if fitted { format!("{} {}", said.0, s.status.0) } else { said.0 };
        s.status = (text, said.1 || (fitted && s.status.1));
    }
}

fn push_3d(app: &mut SolveApp) {
    remove_3d(app);
    let steps = library_steps();
    let (d, o) = {
        let s = &app.mechatronics.ui.ecad;
        (s.d.clone(), origin(s))
    };
    let b = &d.board;
    let board = format!("PCB {}", d.name);
    if let Err(e) = run(
        app,
        "solid.box",
        json!({"length": b.width, "width": b.height, "height": b.thickness, "corner": [o[0], o[1], o[2]], "body_name": board, "operation": "new"}),
    ) {
        return say(st(app), e, true);
    }
    let mut made = vec![board.clone()];
    let mut owner = HashMap::new();
    let (mut parts, mut boxes) = (0, 0);
    let r = b.corner.min(b.width.min(b.height) / 2.0 - 0.01);
    if r > 0.05 {
        let z = o[2] + b.thickness / 2.0;
        let edges = json!([[o[0], o[1], z], [o[0] + b.width, o[1], z], [o[0] + b.width, o[1] + b.height, z], [o[0], o[1] + b.height, z]]);
        let _ = run(app, "solid.fillet", json!({"radius": r, "body": board, "edges": edges}));
    }
    // Holes of 2 mm and over (mounting holes, big pins) go through the 3D board.
    let nl = d.netlist();
    for pad in d.pads(&nl).iter().filter(|p| p.drill >= 2.0) {
        let base = [o[0] + pad.at[0], o[1] + pad.at[1], o[2] - 0.5];
        let p = json!({"diameter": pad.drill, "height": b.thickness + 1.0, "base": base, "axis": "Z", "operation": "cut", "targets": [board]});
        if run(app, "solid.cylinder", p.clone()).is_err() {
            let mut q = p;
            q.as_object_mut().map(|m| m.remove("targets"));
            let _ = run(app, "solid.cylinder", q);
        }
    }
    let _ = run(app, "appearance.assign", json!({"bodies": [board], "color": "#1d6b45"}));
    for i in d.board_parts() {
        match place_3d(app, &d, i, o, steps.as_ref()) {
            Some((bodies, true)) => {
                parts += 1;
                owner.extend(bodies.iter().map(|x| (x.clone(), d.parts[i].refdes.clone())));
                made.extend(bodies);
            }
            Some((bodies, false)) => {
                boxes += 1;
                made.extend(bodies);
            }
            None => {}
        }
    }
    let s = st(app);
    s.pushed = made;
    s.owner = owner;
    s.shown = Some(d);
    say(
        s,
        format!(
            "The board and {} parts are in the model at {:?} mm (top face up, +Z). Check fit tests them against the enclosure.{}",
            parts + boxes,
            o,
            if boxes == 0 {
                String::new()
            } else if steps.is_none() {
                " The installed parts library is older than this version, so parts are plain boxes.".to_owned()
            } else {
                format!(" {boxes} have no 3D part and are plain boxes.")
            }
        ),
        false,
    );
}

fn size_from_body(app: &mut SolveApp) {
    let sel = run(app, "selection.get", json!({})).unwrap_or(Value::Null);
    let body = sel["items"].as_array().into_iter().flatten().find_map(|i| {
        // A selected body has its own name; a face or an edge names the body it is on.
        let name = if i["type"].as_str() == Some("body") { &i["name"] } else { &i["body"] };
        name.as_str().map(str::to_owned)
    });
    let Some(body) = body else {
        return say(st(app), "Select the body whose footprint the board takes (a board blank or the enclosure floor), then press again.", true);
    };
    let v = run(app, "inspect.measure", json!({"bodies": [body]})).unwrap_or(Value::Null);
    let found = v["bodies"].as_array().and_then(|b| b.first()).cloned();
    let bb = found.and_then(|b| {
        let lo: Vec<f64> = b["bbox"]["min"].as_array()?.iter().filter_map(Value::as_f64).collect();
        let hi: Vec<f64> = b["bbox"]["max"].as_array()?.iter().filter_map(Value::as_f64).collect();
        (lo.len() == 3 && hi.len() == 3).then_some((lo, hi))
    });
    let Some((lo, hi)) = bb else {
        return say(st(app), format!("No size for {body}."), true);
    };
    let s = st(app);
    s.d.board.width = ((hi[0] - lo[0]) * 100.0).round() / 100.0;
    s.d.board.height = ((hi[1] - lo[1]) * 100.0).round() / 100.0;
    s.origin = format!("{:.2} {:.2} {:.2}", lo[0], lo[1], hi[2]);
    s.dirty = true;
    say(s, format!("Board {:.1} × {:.1} mm from {body}, sitting on its top at z = {:.1}.", s.d.board.width, s.d.board.height, hi[2]), false);
}

/// What a clearance check found, one line for each two parts: a part has many bodies (its pins, its case).
fn fit_lines(found: &Value, owner: &HashMap<String, String>) -> Vec<String> {
    let who = |v: &Value| {
        let body = v.as_str().unwrap_or("");
        owner.get(body).cloned().unwrap_or_else(|| body.to_owned())
    };
    let pair = |o: &Value| {
        let (a, b) = (who(&o["a"]), who(&o["b"]));
        if a <= b { (a, b) } else { (b, a) }
    };
    let mut hits: BTreeMap<(String, String), f64> = BTreeMap::new();
    for o in found["overlaps"].as_array().into_iter().flatten() {
        *hits.entry(pair(o)).or_default() += o["volume_mm3"].as_f64().unwrap_or(0.0);
    }
    let mut near: BTreeMap<(String, String), f64> = BTreeMap::new();
    for o in found["near"].as_array().into_iter().flatten() {
        let (key, gap) = (pair(o), o["distance_mm"].as_f64().unwrap_or(0.0));
        if !hits.contains_key(&key) {
            near.entry(key).and_modify(|g| *g = g.min(gap)).or_insert(gap);
        }
    }
    let hits = hits.iter().map(|((a, b), volume)| format!("{a} hits {b} ({volume:.1} mm³)"));
    hits.chain(near.iter().map(|((a, b), gap)| format!("{a} is {gap:.2} mm from {b}"))).collect()
}

fn check_fit(app: &mut SolveApp) {
    let s = st(app);
    // A model that is behind the board would be checked in its place.
    if s.shown.as_ref().is_some_and(|d| !same_in_3d(d, &s.d)) {
        s.fit_done = false;
        s.status = (String::new(), false);
        sync_3d(app);
    }
    let pushed = st(app).pushed.clone();
    if pushed.is_empty() {
        return say(st(app), "Push the board to 3D first.", true);
    }
    let all: Vec<String> = run(app, "document.inspect", json!({}))
        .ok()
        .and_then(|v| v["bodies"].as_array().cloned())
        .unwrap_or_default()
        .iter()
        .filter_map(|b| b["name"].as_str().map(str::to_owned))
        .filter(|n| !pushed.contains(n))
        .collect();
    if all.is_empty() {
        return say(st(app), "There is nothing else in the model to check the board against.", true);
    }
    let owner = st(app).owner.clone();
    match run(app, "inspect.clearance", json!({"bodies": pushed, "against": all, "clearance": 1.0})) {
        Ok(v) => {
            let lines = fit_lines(&v, &owner);
            let n = lines.len();
            let s = st(app);
            s.fit = lines;
            s.fit_done = true;
            say(
                s,
                if n == 0 {
                    "The board and its parts clear the rest of the model by 1 mm or more.".into()
                } else {
                    format!("Clashes, or gaps under 1 mm: {n}.")
                },
                n > 0,
            );
        }
        Err(e) => say(st(app), e, true),
    }
}

// ------------------------------------------------------------------------------------------ editor window

fn editor(app: &mut SolveApp, ctx: &egui::Context) {
    let mut open = true;
    let title = {
        let s = &app.mechatronics.ui.ecad;
        format!("PCB design: {}{}", s.d.name, if s.dirty { " •" } else { "" })
    };
    let shown = egui::Window::new(title)
        .id(egui::Id::unique("mech-ecad-editor"))
        .open(&mut open)
        .default_size([1180.0, 760.0])
        .min_size([720.0, 420.0])
        .resizable(true)
        .collapsible(false)
        .show(ctx, |ui| {
            let s = st(app);
            ui.horizontal(|ui| {
                // The tabs take all the width they are given: leave room for Save and the message.
                ui.allocate_ui(vec2(380.0, 24.0), |ui| ui_kit::segmented(ui, &mut s.view, &["Schematic", "PCB", "Parts & BOM"], Default::default()));
                ui.separator();
                if ui_kit::button(ui, "Save", ui_kit::Button::Normal).clicked() {
                    save(s);
                }
                for (label, on, back) in [(tr!("pcb.undo"), s.history.can_undo(), true), (tr!("pcb.redo"), s.history.can_redo(), false)] {
                    if ui_kit::button(ui, label, ui_kit::Button::Enabled(on)).clicked() {
                        edit::step(s, back);
                    }
                }
                let (msg, bad) = s.status.clone();
                if !msg.is_empty() {
                    // Cut short where the window ends (all of it on hover): a long message must not widen the window.
                    let text = egui::RichText::new(msg).color(if bad { Color32::from_rgb(220, 90, 70) } else { ui.visuals().weak_text_color() });
                    ui.add(egui::Label::new(text).truncate());
                }
            });
            ui.separator();
            match s.view {
                0 => schematic(s, ui),
                1 => pcb(s, ui),
                _ => bom(s, ui),
            }
        });
    let s = st(app);
    if let Some(w) = shown {
        edit::follow_focus(s, ctx, w.response.layer_id);
    }
    edit::command_keys(s, ctx);
    // A drag or a word being typed is one step, taken in when it is done.
    if !ctx.input(|i| i.pointer.any_down()) && !ctx.text_edit_focused() {
        edit::settle(s);
        if s.shown.as_ref().is_some_and(|d| other_packages(d, &s.d)) {
            sync_3d(app);
        }
    }
    if !open {
        let s = st(app);
        s.open = false;
        if s.dirty {
            save(s);
        }
    }
}

// ------------------------------------------------------------------------------------------ schematic

fn snap(p: P) -> P {
    [(p[0] / GRID).round() * GRID, (p[1] / GRID).round() * GRID]
}

fn sch_world(s: &State, rect: Rect, q: Pos2) -> P {
    [((q.x - rect.min.x - s.sch_off.x) / s.sch_zoom) as f64, ((q.y - rect.min.y - s.sch_off.y) / s.sch_zoom) as f64]
}

fn sch_screen(s: &State, rect: Rect, p: P) -> Pos2 {
    pos2(rect.min.x + s.sch_off.x + p[0] as f32 * s.sch_zoom, rect.min.y + s.sch_off.y + p[1] as f32 * s.sch_zoom)
}

fn new_part(d: &Design, lib: &m::LibPart, option: usize, at: P, rot: u8) -> Part {
    Part::from_lib(lib, option, d.next_ref(lib.prefix), at, rot)
}

/// The zoom that shows the box from `lo` to `hi` in `size` with a margin, and the box's middle.
fn fit_view(size: Vec2, lo: P, hi: P) -> (f32, P) {
    let (w, h) = ((hi[0] - lo[0]).max(1.0) as f32, (hi[1] - lo[1]).max(1.0) as f32);
    let zoom = ((size.x - 60.0) / w).min((size.y - 80.0) / h);
    (zoom, [(lo[0] + hi[0]) / 2.0, (lo[1] + hi[1]) / 2.0])
}

/// The box round everything on the schematic; None when it is empty.
fn sch_bounds(d: &Design) -> Option<(P, P)> {
    let mut points: Vec<P> = d.wires.iter().flat_map(|w| [w.a, w.b]).chain(d.labels.iter().map(|l| l.at)).collect();
    for p in &d.parts {
        let (c, h) = part_box(p);
        points.extend([[c[0] - h[0], c[1] - h[1]], [c[0] + h[0], c[1] + h[1]]]);
        points.extend(p.sch_pins().iter().map(|(_, off, _)| p.place(*off)));
    }
    let first = *points.first()?;
    Some(points.iter().fold((first, first), |(lo, hi), p| ([lo[0].min(p[0]), lo[1].min(p[1])], [hi[0].max(p[0]), hi[1].max(p[1])])))
}

fn part_box(p: &Part) -> (P, P) {
    let c = p.place(p.sch_center());
    let h = m::rot(p.sch_half(), p.rot);
    (c, [h[0].abs(), h[1].abs()])
}

fn hit_part(d: &Design, w: P) -> Option<usize> {
    (0..d.parts.len()).rev().find(|i| {
        let (c, h) = part_box(&d.parts[*i]);
        (w[0] - c[0]).abs() <= h[0] && (w[1] - c[1]).abs() <= h[1]
    })
}

fn hit_wire(d: &Design, w: P, tol: f64) -> Option<usize> {
    (0..d.wires.len()).find(|i| seg_dist(w, d.wires[*i].a, d.wires[*i].b) <= tol)
}

fn seg_dist(p: P, a: P, b: P) -> f64 {
    let (dx, dy) = (b[0] - a[0], b[1] - a[1]);
    let l2 = dx * dx + dy * dy;
    let t = if l2 < 1e-12 { 0.0 } else { (((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / l2).clamp(0.0, 1.0) };
    m::dist(p, [a[0] + t * dx, a[1] + t * dy])
}

/// A point that ends a wire: a pin, a wire's end or run, or a label.
fn is_terminal(d: &Design, p: P) -> bool {
    let near = |q: P| m::dist(p, q) < 0.01;
    d.parts.iter().any(|part| part.sch_pins().iter().any(|(_, off, _)| near(part.place(*off))))
        || d.wires.iter().any(|w| seg_dist(p, w.a, w.b) < 0.01)
        || d.labels.iter().any(|l| near(l.at))
}

fn schematic(s: &mut State, ui: &mut egui::Ui) {
    let mut avail = ui.available_size();
    // The strip waits a frame when it is opened: this one's height is already given away.
    let simulating = s.sim.open;
    if simulating {
        avail.y = (avail.y - sim_ui::HEIGHT).max(160.0);
    }
    ui.allocate_ui_with_layout(avail, egui::Layout::left_to_right(egui::Align::TOP), |ui| {
        // Library and tools.
        ui.allocate_ui(vec2(210.0, avail.y), |ui| {
            side_column(ui, "mech-ecad-sch-left", s.sim.open, avail.y, |ui| {
                ui.horizontal_wrapped(|ui| {
                    for (t, label) in [(Tool::Select, "Select"), (Tool::Wire, "Wire"), (Tool::Label, "Label"), (Tool::Delete, "Delete")] {
                        if ui_kit::button(ui, label, if s.tool == t { ui_kit::Button::SmallSelected } else { ui_kit::Button::Small }).clicked() {
                            s.tool = t;
                            s.wire_from = None;
                        }
                    }
                });
                ui.horizontal(|ui| {
                    ui.label("Label");
                    ui.scope(|ui| {
                        ui.set_max_width(120.0);
                        ui_kit::text_field(ui, &mut s.label_name, "");
                    });
                });
                ui.horizontal_wrapped(|ui| {
                    if ui_kit::button(ui, "Annotate", ui_kit::Button::Normal).clicked() {
                        s.d.annotate();
                        s.dirty = true;
                    }
                    if ui_kit::button(ui, "Check (ERC)", ui_kit::Button::Normal).clicked() {
                        s.erc = s.d.erc();
                        let n = s.erc.len();
                        say(s, if n == 0 { "Electrical rules: clean.".to_string() } else { format!("Electrical rules, findings: {n}.") }, n > 0);
                    }
                    if ui_kit::button(ui, "Fit", ui_kit::Button::Normal).clicked() {
                        s.sch_fit = true;
                    }
                    let look = if s.sim.open { ui_kit::Button::SmallSelected } else { ui_kit::Button::Normal };
                    if ui_kit::button(ui, tr!("sim.title"), look).clicked() {
                        s.sim.open = !s.sim.open;
                    }
                });
                ui.separator();
                ui_kit::text_field(ui, &mut s.lib_filter, "Search parts");
                let groups = m::lib_groups();
                let options: Vec<&str> = std::iter::once("All parts").chain(groups.iter().copied()).collect();
                ui_kit::dropdown_picked(ui, "mech-ecad-lib-group", &mut s.lib_group, &options);
                let group = s.lib_group.checked_sub(1).and_then(|k| groups.get(k).copied());
                egui::ScrollArea::vertical().id_salt("mech-ecad-lib").max_height(avail.y * 0.5).show(ui, |ui| {
                    let f = s.lib_filter.to_lowercase();
                    for (i, l) in LIBRARY.iter().enumerate().filter(|(_, l)| group.is_none_or(|g| l.group == g)) {
                        let Some(option) = l.matches(&f) else { continue };
                        let picked = s.tool == Tool::Place && s.lib == i;
                        if ui_kit::button(ui, l.name, if picked { ui_kit::Button::SmallSelected } else { ui_kit::Button::Small }).clicked() {
                            s.tool = Tool::Place;
                            s.lib = i;
                            s.lib_option = option;
                        }
                    }
                });
                if s.tool == Tool::Place
                    && let Some(l) = LIBRARY.get(s.lib)
                    && l.options.len() > 1
                {
                    let options: Vec<&str> = l.options.iter().map(|o| o.footprint).collect();
                    ui.label("Package");
                    ui_kit::dropdown_picked(ui, "mech-ecad-lib-package", &mut s.lib_option, &options);
                }
                ui.separator();
                if !s.erc.is_empty() {
                    egui::ScrollArea::vertical().id_salt("mech-ecad-erc").max_height(avail.y * 0.25).show(ui, |ui| {
                        for e in &s.erc {
                            ui.label(egui::RichText::new(e).small());
                        }
                    });
                }
            });
        });
        ui.separator();
        // From what is left, not from the whole width: a sum that is too wide makes the window grow every frame.
        let canvas_w = (ui.available_width() - 250.0 - 30.0).max(200.0);
        sch_canvas(s, ui, vec2(canvas_w, avail.y - 6.0));
        ui.separator();
        ui.allocate_ui(vec2(250.0, avail.y), |ui| {
            let open = s.sim.open;
            side_column(ui, "mech-ecad-sch-right", open, avail.y, |ui| properties(s, ui));
        });
    });
    if simulating && s.sim.open {
        sim_ui::strip(s, ui);
    }
}

/// A column beside the drawing; it scrolls while the simulation takes part of the height.
fn side_column(ui: &mut egui::Ui, id: &str, scroll: bool, height: f32, add: impl FnOnce(&mut egui::Ui)) {
    if scroll {
        egui::ScrollArea::vertical().id_salt(id).max_height(height).auto_shrink([false, false]).show(ui, |ui| ui.vertical(add));
    } else {
        ui.vertical(add);
    }
}

fn sch_canvas(s: &mut State, ui: &mut egui::Ui, size: Vec2) {
    let (rect, resp) = ui.allocate_exact_size(size, Sense::click_and_drag());
    let painter = ui.painter_at(rect);
    let dark = ui.visuals().dark_mode;
    let paper = if dark { Color32::from_rgb(30, 31, 34) } else { Color32::from_rgb(252, 251, 247) };
    let ink = if dark { Color32::from_rgb(214, 210, 200) } else { Color32::from_rgb(60, 50, 40) };
    let wire_c = if dark { Color32::from_rgb(110, 200, 120) } else { Color32::from_rgb(20, 120, 40) };
    let pin_c = Color32::from_rgb(200, 60, 50);
    painter.rect_filled(rect, 2.0, paper);
    if std::mem::take(&mut s.sch_fit)
        && let Some((lo, hi)) = sch_bounds(&s.d)
    {
        let (zoom, mid) = fit_view(rect.size(), lo, hi);
        s.sch_zoom = zoom.clamp(1.5, 12.0);
        s.sch_off = rect.size() / 2.0 - vec2(mid[0] as f32, mid[1] as f32) * s.sch_zoom;
    }
    // Pan with the middle or right button, zoom with the wheel about the pointer.
    if resp.dragged_by(egui::PointerButton::Middle) || resp.dragged_by(egui::PointerButton::Secondary) {
        s.sch_off += resp.drag_delta();
    }
    if let Some(hp) = resp.hover_pos() {
        // The wheel and pinch through navigation (claimed, so nothing under the canvas moves too).
        let (scroll, _, pinch) = crate::navigation::axis_wheel(ui.ctx(), rect.height());
        if scroll != 0.0 || pinch != 1.0 {
            let before = sch_world(s, rect, hp);
            s.sch_zoom = (s.sch_zoom * (1.0 + scroll * 0.0015) * pinch).clamp(1.5, 40.0);
            let after = sch_screen(s, rect, before);
            s.sch_off += hp - after;
        }
    }
    // Grid dots.
    if s.sch_zoom > 3.0 {
        let step = GRID as f32 * s.sch_zoom;
        let start = sch_world(s, rect, rect.min);
        let (mut gx, gy0) = (((start[0] / GRID).floor() * GRID) as f32, ((start[1] / GRID).floor() * GRID) as f32);
        let dot = if dark { Color32::from_gray(58) } else { Color32::from_gray(215) };
        while gx * s.sch_zoom + rect.min.x + s.sch_off.x < rect.max.x {
            let mut gy = gy0;
            while gy * s.sch_zoom + rect.min.y + s.sch_off.y < rect.max.y {
                painter.circle_filled(sch_screen(s, rect, [gx as f64, gy as f64]), 0.8, dot);
                gy += GRID as f32;
            }
            gx += GRID as f32;
            if step < 4.0 {
                break;
            }
        }
    }
    let hover = resp.hover_pos().map(|p| snap(sch_world(s, rect, p)));
    let keys = ui.input(|i| {
        (i.key_pressed(egui::Key::R), i.key_pressed(egui::Key::Delete) || i.key_pressed(egui::Key::Backspace), i.key_pressed(egui::Key::Escape))
    });
    let typing = !s.focused || ui.ctx().egui_wants_keyboard_input();
    // Editing.
    if resp.clicked_by(egui::PointerButton::Primary)
        && let Some(w) = hover
    {
        let raw = resp.interact_pointer_pos().map(|p| sch_world(s, rect, p)).unwrap_or(w);
        match s.tool {
            Tool::Place => {
                let part = new_part(&s.d, &LIBRARY[s.lib], s.lib_option, w, s.place_rot);
                s.d.parts.push(part);
                s.sel = Some(s.d.parts.len() - 1);
                s.dirty = true;
            }
            Tool::Wire => {
                match s.wire_from {
                    None => s.wire_from = Some(w),
                    Some(a) if m::dist(a, w) > 1e-6 => {
                        // An L: across, then down.
                        let corner = [w[0], a[1]];
                        if m::dist(a, corner) > 1e-6 {
                            s.d.wires.push(Wire { a, b: corner });
                        }
                        if m::dist(corner, w) > 1e-6 {
                            s.d.wires.push(Wire { a: corner, b: w });
                        }
                        s.dirty = true;
                        let ends = is_terminal(&Design { wires: s.d.wires[..s.d.wires.len().saturating_sub(1)].to_vec(), ..s.d.clone() }, w);
                        s.wire_from = if ends { None } else { Some(w) };
                    }
                    _ => {}
                }
            }
            Tool::Label => {
                let name = s.label_name.trim().to_owned();
                if !name.is_empty() {
                    s.d.labels.push(Label { name, at: w });
                    s.dirty = true;
                }
            }
            Tool::Delete => {
                if let Some(i) = hit_part(&s.d, raw) {
                    s.d.parts.remove(i);
                    s.sel = None;
                    s.dirty = true;
                } else if let Some(i) = hit_wire(&s.d, raw, 0.8) {
                    s.d.wires.remove(i);
                    s.dirty = true;
                } else if let Some(i) = s.d.labels.iter().position(|l| m::dist(l.at, raw) < 1.5) {
                    s.d.labels.remove(i);
                    s.dirty = true;
                }
            }
            Tool::Select => s.sel = hit_part(&s.d, raw),
        }
    }
    if resp.double_clicked() || keys.2 || resp.clicked_by(egui::PointerButton::Secondary) {
        s.wire_from = None;
        if keys.2 && s.tool == Tool::Place {
            s.tool = Tool::Select;
        }
    }
    // Drag a part, its wire ends following.
    if s.tool == Tool::Select {
        if resp.drag_started_by(egui::PointerButton::Primary)
            && let Some(p) = resp.interact_pointer_pos()
        {
            let w = sch_world(s, rect, p);
            if let Some(i) = hit_part(&s.d, w) {
                let pins: Vec<P> = s.d.parts[i].sch_pins().iter().map(|(_, off, _)| s.d.parts[i].place(*off)).collect();
                let mut ends = Vec::new();
                for (k, wire) in s.d.wires.iter().enumerate() {
                    if pins.iter().any(|q| m::dist(*q, wire.a) < 0.01) {
                        ends.push((k, true));
                    }
                    if pins.iter().any(|q| m::dist(*q, wire.b) < 0.01) {
                        ends.push((k, false));
                    }
                }
                s.sel = Some(i);
                s.drag = Some((i, [w[0] - s.d.parts[i].at[0], w[1] - s.d.parts[i].at[1]], ends));
            }
        }
        if resp.dragged_by(egui::PointerButton::Primary)
            && let (Some((i, grab, ends)), Some(p)) = (s.drag.clone(), resp.interact_pointer_pos())
        {
            let w = sch_world(s, rect, p);
            let to = snap([w[0] - grab[0], w[1] - grab[1]]);
            let from = s.d.parts[i].at;
            let dlt = [to[0] - from[0], to[1] - from[1]];
            if dlt != [0.0, 0.0] {
                s.d.parts[i].at = to;
                for (k, a) in ends {
                    let e = if a { &mut s.d.wires[k].a } else { &mut s.d.wires[k].b };
                    e[0] += dlt[0];
                    e[1] += dlt[1];
                }
                s.dirty = true;
            }
        }
        if resp.drag_stopped() {
            s.drag = None;
        }
    }
    if !typing && keys.0 {
        if s.tool == Tool::Place {
            s.place_rot = (s.place_rot + 1) % 4;
        } else if let Some(i) = s.sel.filter(|i| *i < s.d.parts.len()) {
            s.d.parts[i].rot = (s.d.parts[i].rot + 1) % 4;
            s.dirty = true;
        }
    }
    if !typing
        && keys.1
        && s.tool == Tool::Select
        && let Some(i) = s.sel.take().filter(|i| *i < s.d.parts.len())
    {
        s.d.parts.remove(i);
        s.dirty = true;
    }
    // Draw.
    let z = s.sch_zoom;
    let stroke = Stroke::new((z * 0.22).clamp(1.0, 2.6), ink);
    for w in &s.d.wires {
        painter.line_segment([sch_screen(s, rect, w.a), sch_screen(s, rect, w.b)], Stroke::new((z * 0.25).clamp(1.0, 3.0), wire_c));
    }
    // Junction dots where three or more meet.
    let mut ends: Vec<P> = s.d.wires.iter().flat_map(|w| [w.a, w.b]).collect();
    ends.sort_by(|a, b| a.partial_cmp(b).unwrap_or(std::cmp::Ordering::Equal));
    for e in &ends {
        let n = s.d.wires.iter().filter(|w| m::dist(w.a, *e) < 0.01 || m::dist(w.b, *e) < 0.01 || seg_dist(*e, w.a, w.b) < 0.01).count();
        if n >= 3 {
            painter.circle_filled(sch_screen(s, rect, *e), (z * 0.5).max(2.5), wire_c);
        }
    }
    for l in &s.d.labels {
        let p = sch_screen(s, rect, l.at);
        painter.circle_filled(p, 2.0, wire_c);
        painter.text(p + vec2(3.0, -2.0), egui::Align2::LEFT_BOTTOM, &l.name, egui::FontId::proportional((z * 1.6).clamp(9.0, 22.0)), wire_c);
    }
    for (i, part) in s.d.parts.iter().enumerate() {
        let sel = s.sel == Some(i);
        draw_symbol(&painter, s, rect, part, if sel { Stroke::new(stroke.width + 0.6, Color32::from_rgb(242, 178, 41)) } else { stroke }, pin_c);
    }
    sim_ui::overlay(s, &painter, rect);
    // Ghosts.
    if let Some(w) = hover {
        match s.tool {
            Tool::Place => {
                let ghost = new_part(&s.d, &LIBRARY[s.lib], s.lib_option, w, s.place_rot);
                draw_symbol(&painter, s, rect, &ghost, Stroke::new(1.0, ink.gamma_multiply(0.5)), pin_c.gamma_multiply(0.5));
            }
            Tool::Wire => {
                if let Some(a) = s.wire_from {
                    let corner = [w[0], a[1]];
                    let st2 = Stroke::new(1.0, wire_c.gamma_multiply(0.6));
                    painter.line_segment([sch_screen(s, rect, a), sch_screen(s, rect, corner)], st2);
                    painter.line_segment([sch_screen(s, rect, corner), sch_screen(s, rect, w)], st2);
                }
                painter.circle_stroke(sch_screen(s, rect, w), 3.0, Stroke::new(1.0, wire_c));
            }
            _ => {}
        }
    }
    hint(
        &painter,
        rect,
        "Click to place or draw · R rotates · Del deletes · Esc / right-click ends a wire · middle-drag pans · wheel zooms",
        ink.gamma_multiply(0.6),
    );
}

/// The line of keys at the foot of a drawing, on more lines where the window is narrow.
fn hint(painter: &egui::Painter, rect: Rect, text: &str, colour: Color32) {
    let lines = painter.layout(text.to_owned(), egui::FontId::proportional(11.0), colour, rect.width() - 12.0);
    painter.galley(pos2(rect.min.x + 6.0, rect.max.y - 6.0 - lines.size().y), lines, colour);
}

fn draw_symbol(painter: &egui::Painter, s: &State, rect: Rect, part: &Part, stroke: Stroke, pin_c: Color32) {
    let tr = |q: P| sch_screen(s, rect, part.place(q));
    let line = |a: P, b: P| painter.line_segment([tr(a), tr(b)], stroke);
    let poly = |pts: &[P]| {
        for w in pts.windows(2) {
            line(w[0], w[1]);
        }
    };
    let g = GRID;
    let z = s.sch_zoom;
    let font = egui::FontId::proportional((z * 1.5).clamp(8.0, 20.0));
    let small = egui::FontId::proportional((z * 1.1).clamp(7.0, 15.0));
    match part.kind {
        Kind::Resistor | Kind::Potentiometer | Kind::Thermistor | Kind::Varistor | Kind::Ldr | Kind::Ferrite | Kind::Fuse => {
            line([-2.0 * g, 0.0], [-g, 0.0]);
            line([g, 0.0], [2.0 * g, 0.0]);
            poly(&[[-g, -0.9], [g, -0.9], [g, 0.9], [-g, 0.9], [-g, -0.9]]);
            match part.kind {
                Kind::Potentiometer => {
                    line([0.0, 2.0 * g], [0.0, 0.9]);
                    poly(&[[-0.6, 1.8], [0.0, 0.9], [0.6, 1.8]]);
                }
                Kind::Thermistor | Kind::Varistor => {
                    poly(&[[-2.4, 1.7], [-1.5, 1.7], [1.7, -1.7]]);
                    painter.text(
                        tr([2.4, 1.8]),
                        egui::Align2::CENTER_CENTER,
                        if part.kind == Kind::Varistor { "U" } else { "t°" },
                        small.clone(),
                        stroke.color,
                    );
                }
                Kind::Ldr => {
                    for x in [-1.2, 0.2] {
                        line([x - 1.0, -2.6], [x, -1.2]);
                        poly(&[[x - 0.7, -1.4], [x, -1.2], [x, -1.9]]);
                    }
                }
                Kind::Ferrite => {
                    line([-1.6, 1.5], [1.6, -1.5]);
                }
                Kind::Fuse => {
                    line([-g, 0.0], [g, 0.0]);
                }
                _ => {}
            }
        }
        Kind::Capacitor | Kind::Polarized => {
            line([-2.0 * g, 0.0], [-0.6, 0.0]);
            line([0.6, 0.0], [2.0 * g, 0.0]);
            line([-0.6, -2.0], [-0.6, 2.0]);
            if part.kind == Kind::Polarized {
                poly(&[[0.6, -2.0], [1.2, 0.0], [0.6, 2.0]]);
                line([-2.2, -2.2], [-1.4, -2.2]);
                line([-1.8, -2.6], [-1.8, -1.8]);
            } else {
                line([0.6, -2.0], [0.6, 2.0]);
            }
        }
        Kind::Inductor => {
            line([-2.0 * g, 0.0], [-g, 0.0]);
            line([g, 0.0], [2.0 * g, 0.0]);
            for k in 0..4 {
                let c = -g + 0.635 + k as f64 * 1.27;
                let arc: Vec<P> = (0..=8)
                    .map(|i| {
                        let a = std::f64::consts::PI * i as f64 / 8.0;
                        [c - 0.635 * a.cos(), -0.635 * a.sin()]
                    })
                    .collect();
                poly(&arc);
            }
        }
        Kind::Diode | Kind::Led | Kind::Zener | Kind::Schottky | Kind::Tvs | Kind::Scr => {
            line([-2.0 * g, 0.0], [-1.2, 0.0]);
            line([1.2, 0.0], [2.0 * g, 0.0]);
            poly(&[[-1.2, -1.3], [1.2, 0.0], [-1.2, 1.3], [-1.2, -1.3]]);
            line([1.2, -1.3], [1.2, 1.3]);
            if part.kind == Kind::Led {
                line([0.0, -1.8], [1.0, -3.0]);
                line([1.0, -1.6], [2.0, -2.8]);
            }
            match part.kind {
                Kind::Zener => {
                    line([1.2, -1.3], [0.6, -1.7]);
                    line([1.2, 1.3], [1.8, 1.7]);
                }
                Kind::Tvs => {
                    line([1.2, -1.3], [0.6, -1.3]);
                    line([1.2, 1.3], [0.6, 1.3]);
                }
                Kind::Schottky => {
                    poly(&[[1.2, -1.3], [1.8, -1.3], [1.8, -0.8]]);
                    poly(&[[1.2, 1.3], [0.6, 1.3], [0.6, 0.8]]);
                }
                Kind::Scr => poly(&[[1.2, 0.4], [g, 1.6], [g, 2.0 * g]]),
                _ => {}
            }
        }
        Kind::Triac => {
            line([-2.0 * g, 0.0], [-1.2, 0.0]);
            line([1.2, 0.0], [2.0 * g, 0.0]);
            line([-1.2, -2.0], [-1.2, 2.0]);
            line([1.2, -2.0], [1.2, 2.0]);
            poly(&[[-1.2, -2.0], [1.2, -1.0], [-1.2, 0.0]]);
            poly(&[[1.2, 0.0], [-1.2, 1.0], [1.2, 2.0]]);
            poly(&[[1.2, 1.0], [g, 1.8], [g, 2.0 * g]]);
        }
        Kind::Npn | Kind::Pnp | Kind::Nmos | Kind::Pmos | Kind::Njf | Kind::Pjf | Kind::Igbt => {
            // An arrow head at `tip`, pointing away from `from`.
            let arrow = |from: P, tip: P| {
                let (dx, dy) = (tip[0] - from[0], tip[1] - from[1]);
                let len = (dx * dx + dy * dy).sqrt().max(1e-9);
                let (ux, uy) = (dx / len * 0.8, dy / len * 0.8);
                poly(&[[tip[0] - ux - uy * 0.5, tip[1] - uy + ux * 0.5], tip, [tip[0] - ux + uy * 0.5, tip[1] - uy - ux * 0.5]]);
            };
            line([-2.0 * g, 0.0], [-0.6, 0.0]);
            match part.kind {
                Kind::Npn | Kind::Pnp | Kind::Igbt => {
                    if part.kind == Kind::Igbt {
                        line([-0.6, -1.4], [-0.6, 1.4]);
                        line([0.0, -1.6], [0.0, 1.6]);
                    } else {
                        line([-0.6, -1.6], [-0.6, 1.6]);
                    }
                    let x = if part.kind == Kind::Igbt { 0.0 } else { -0.6 };
                    line([x, -0.6], [g, -1.9]);
                    line([x, 0.6], [g, 1.9]);
                    // The emitter's arrow: out at the bottom, or in at the top on a PNP.
                    if part.kind == Kind::Pnp { arrow([g, -1.9], [0.3, -0.98]) } else { arrow([x, 0.6], [g * 0.9, 1.75]) }
                }
                Kind::Njf | Kind::Pjf => {
                    line([0.0, -1.6], [0.0, 1.6]);
                    line([-0.6, 0.0], [0.0, 0.0]);
                    if part.kind == Kind::Njf { arrow([-1.6, 0.0], [0.0, 0.0]) } else { arrow([0.0, 0.0], [-1.0, 0.0]) }
                }
                _ => {
                    line([-0.6, -1.4], [-0.6, 1.4]);
                    line([0.0, -1.6], [0.0, 1.6]);
                    // The channel's arrow on the source: out of an N-channel part, into a P-channel one.
                    if part.kind == Kind::Nmos { arrow([0.0, 1.2], [g * 0.8, 1.2]) } else { arrow([g, -1.2], [0.2, -1.2]) }
                }
            }
            if matches!(part.kind, Kind::Nmos | Kind::Pmos | Kind::Njf | Kind::Pjf) {
                poly(&[[0.0, -1.2], [g, -1.2], [g, -1.9]]);
                poly(&[[0.0, 1.2], [g, 1.2], [g, 1.9]]);
            }
            line([g, -1.9], [g, -2.0 * g]);
            line([g, 1.9], [g, 2.0 * g]);
            let c = tr([0.5, 0.0]);
            painter.circle_stroke(c, (2.9 * z as f64) as f32, stroke);
        }
        Kind::Bridge => {
            let k = 1.5 * g;
            poly(&[[0.0, -k], [k, 0.0], [0.0, k], [-k, 0.0], [0.0, -k]]);
            for (off, x) in [([-2.0 * g, 0.0], [-k, 0.0]), ([2.0 * g, 0.0], [k, 0.0]), ([0.0, -2.0 * g], [0.0, -k]), ([0.0, 2.0 * g], [0.0, k])] {
                line(off, x);
            }
            poly(&[[-1.0, -0.9], [1.0, 0.0], [-1.0, 0.9], [-1.0, -0.9]]);
            line([1.0, -0.9], [1.0, 0.9]);
            for (t, at) in [("-", [-2.6, 0.0]), ("+", [2.6, 0.0]), ("~", [0.0, -2.5]), ("~", [0.0, 2.5])] {
                painter.text(tr(at), egui::Align2::CENTER_CENTER, t, small.clone(), stroke.color);
            }
        }
        Kind::Transformer => {
            for (x, side) in [(-1.0, -1.0), (1.0, 1.0)] {
                for k in 0..4 {
                    let c = -g + 0.635 + k as f64 * 1.27;
                    let arc: Vec<P> = (0..=8)
                        .map(|i| {
                            let a = std::f64::consts::PI * i as f64 / 8.0;
                            [x - side * 0.635 * a.sin(), c - 0.635 * a.cos()]
                        })
                        .collect();
                    poly(&arc);
                }
                line([side * 2.0 * g, -g], [x, -g]);
                line([side * 2.0 * g, g], [x, g]);
            }
            line([-0.15, -g], [-0.15, g]);
            line([0.15, -g], [0.15, g]);
        }
        Kind::Opto => {
            let (x, y) = (2.0 * g, 1.6 * g);
            poly(&[[-x, -y], [x, -y], [x, y], [-x, y], [-x, -y]]);
            poly(&[[-3.0 * g, -g], [-2.8, -g], [-2.8, g], [-3.0 * g, g]]);
            poly(&[[-3.7, -0.8], [-1.9, -0.8], [-2.8, 0.8], [-3.7, -0.8]]);
            line([-3.7, 0.8], [-1.9, 0.8]);
            for y in [-0.6, 0.6] {
                line([-1.2, y], [0.6, y]);
                poly(&[[0.1, y - 0.35], [0.6, y], [0.1, y + 0.35]]);
            }
            line([1.4, -1.5], [1.4, 1.5]);
            poly(&[[1.4, -0.6], [3.2, -g], [3.0 * g, -g]]);
            poly(&[[1.4, 0.6], [3.2, g], [3.0 * g, g]]);
            poly(&[[2.3, 1.9], [3.2, g], [2.0, 2.4]]);
        }
        Kind::Relay => {
            let (x, y) = (2.7 * g, 1.4 * g);
            poly(&[[-x, -y], [x, -y], [x, y], [-x, y], [-x, -y]]);
            line([-2.0 * g, -2.0 * g], [-2.0 * g, -1.2]);
            line([-2.0 * g, 2.0 * g], [-2.0 * g, 1.2]);
            poly(&[[-2.0 * g - 1.4, -1.2], [-2.0 * g + 1.4, -1.2], [-2.0 * g + 1.4, 1.2], [-2.0 * g - 1.4, 1.2], [-2.0 * g - 1.4, -1.2]]);
            line([-2.0 * g - 1.4, 1.2], [-2.0 * g + 1.4, -1.2]);
            // The contact rests on NC.
            line([g, 2.0 * g], [g, 1.4]);
            line([g, 1.4], [0.3, -1.6]);
            line([0.0, -2.0 * g], [0.0, -1.6]);
            line([2.0 * g, -2.0 * g], [2.0 * g, -1.6]);
            for (t, at) in [("NC", [0.0, -2.0 * g - 1.0]), ("NO", [2.0 * g, -2.0 * g - 1.0])] {
                painter.text(tr(at), egui::Align2::CENTER_CENTER, t, small.clone(), stroke.color);
            }
        }
        Kind::SwitchSpdt => {
            line([-2.0 * g, 0.0], [-g, 0.0]);
            line([g, -g], [2.0 * g, -g]);
            line([g, g], [2.0 * g, g]);
            for at in [[-g, 0.0], [g, -g], [g, g]] {
                painter.circle_stroke(tr(at), 2.0, stroke);
            }
            line([-g, 0.0], [g, if part.thrown() { g - 0.4 } else { -g + 0.4 }]);
        }
        Kind::Buzzer => {
            line([-2.0 * g, 0.0], [-g, 0.0]);
            line([g, 0.0], [2.0 * g, 0.0]);
            painter.circle_stroke(tr([0.0, 0.0]), (g * z as f64) as f32, stroke);
            painter.circle_stroke(tr([0.0, 0.0]), (0.5 * z as f64) as f32, stroke);
            line([-g - 1.2, -1.6], [-g - 0.4, -1.6]);
            line([-g - 0.8, -2.0], [-g - 0.8, -1.2]);
        }
        Kind::TestPoint => {
            line([0.0, 0.0], [0.0, -1.2]);
            painter.circle_stroke(tr([0.0, -1.9]), (0.7 * z as f64) as f32, stroke);
        }
        Kind::Regulator => {
            poly(&[[-2.0 * g, -g], [2.0 * g, -g], [2.0 * g, g + 0.5 * g], [-2.0 * g, g + 0.5 * g], [-2.0 * g, -g]]);
            line([-3.0 * g, 0.0], [-2.0 * g, 0.0]);
            line([2.0 * g, 0.0], [3.0 * g, 0.0]);
            line([0.0, 1.5 * g], [0.0, 2.0 * g]);
            let adjustable = part.value.ends_with("ADJ") || part.value.starts_with("LM317") || part.value.starts_with("LM337");
            for (t, at) in [("IN", [-1.4 * g, 0.0]), ("OUT", [1.2 * g, 0.0]), (if adjustable { "ADJ" } else { "GND" }, [0.0, 1.0 * g])] {
                painter.text(tr(at), egui::Align2::CENTER_CENTER, t, small.clone(), stroke.color);
            }
        }
        Kind::Ic | Kind::Connector => {
            let n = part.pin_count();
            let (x0, x1, rows) = if part.kind == Kind::Ic { (-3.0 * g, 3.0 * g, n.div_ceil(2)) } else { (-g, 0.6 * g, n) };
            let (y0, y1) = (-0.8 * g, (rows as f64 - 0.2) * g);
            poly(&[[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]);
            for (num, off, dir) in part.sch_pins() {
                let inner = [off[0] - dir[0] * g, off[1] - dir[1] * g];
                line(inner, off);
                let name = part.name_of(&num);
                // A connector's names go beside its box, when it has any.
                if part.kind == Kind::Connector && name != num {
                    let align = if part.rot == 2 { egui::Align2::RIGHT_CENTER } else { egui::Align2::LEFT_CENTER };
                    painter.text(tr([x1 + 0.5, off[1]]), align, &name, small.clone(), stroke.color);
                }
                if part.kind == Kind::Ic {
                    let anchor = [inner[0] - dir[0] * 0.5, inner[1]];
                    let align = if dir[0] < 0.0 { egui::Align2::LEFT_CENTER } else { egui::Align2::RIGHT_CENTER };
                    let align = if part.rot == 2 { if dir[0] < 0.0 { egui::Align2::RIGHT_CENTER } else { egui::Align2::LEFT_CENTER } } else { align };
                    painter.text(tr(anchor), align, name, small.clone(), stroke.color);
                }
                painter.text(
                    tr([(off[0] + inner[0]) / 2.0, off[1] - 0.5]),
                    egui::Align2::CENTER_BOTTOM,
                    &num,
                    small.clone(),
                    stroke.color.gamma_multiply(0.7),
                );
            }
        }
        Kind::Switch => {
            line([-2.0 * g, 0.0], [-g, 0.0]);
            line([g, 0.0], [2.0 * g, 0.0]);
            painter.circle_stroke(tr([-g, 0.0]), 2.0, stroke);
            painter.circle_stroke(tr([g, 0.0]), 2.0, stroke);
            line([-g, -0.4], [g, if part.thrown() { -0.4 } else { -1.6 }]);
        }
        Kind::Crystal => {
            line([-2.0 * g, 0.0], [-1.2, 0.0]);
            line([1.2, 0.0], [2.0 * g, 0.0]);
            line([-1.2, -1.6], [-1.2, 1.6]);
            line([1.2, -1.6], [1.2, 1.6]);
            poly(&[[-0.6, -1.4], [0.6, -1.4], [0.6, 1.4], [-0.6, 1.4], [-0.6, -1.4]]);
        }
        Kind::Source => {
            line([0.0, -2.0 * g], [0.0, -g]);
            line([0.0, g], [0.0, 2.0 * g]);
            painter.circle_stroke(tr([0.0, 0.0]), g as f32 * z, stroke);
            line([-0.5, -1.3], [0.5, -1.3]);
            line([0.0, -1.8], [0.0, -0.8]);
            line([-0.5, 1.3], [0.5, 1.3]);
        }
        Kind::Power => {
            line([0.0, 0.0], [0.0, -1.5]);
            line([-1.5, -1.5], [1.5, -1.5]);
            painter.text(tr([0.0, -2.0]), egui::Align2::CENTER_BOTTOM, &part.value, font.clone(), stroke.color);
        }
        Kind::Ground => {
            line([0.0, 0.0], [0.0, 1.5]);
            line([-1.6, 1.5], [1.6, 1.5]);
            line([-1.0, 2.1], [1.0, 2.1]);
            line([-0.4, 2.7], [0.4, 2.7]);
        }
    }
    for (_, off, _) in part.sch_pins() {
        painter.circle_filled(tr(off), 1.6, pin_c);
    }
    if !part.is_power() {
        let (c, h) = part_box(part);
        // Clear of the pins and of what is drawn above the symbol's box.
        let above = match part.kind {
            Kind::Relay => 1.8,
            Kind::Connector => 1.0,
            _ => 0.0,
        };
        let pins = part.sch_pins().iter().map(|(_, off, _)| part.place(*off)[1]).fold(f64::INFINITY, f64::min);
        let top = sch_screen(s, rect, [c[0], (c[1] - h[1]).min(pins) - above]);
        painter.text(top + vec2(0.0, -2.0), egui::Align2::CENTER_BOTTOM, format!("{}  {}", part.refdes, part.value), font, stroke.color);
    }
}

fn field(ui: &mut egui::Ui, label: &str, value: &mut String) -> bool {
    let mut changed = false;
    ui.horizontal(|ui| {
        ui.add_sized([86.0, 18.0], egui::Label::new(label).truncate());
        changed = ui_kit::text_field(ui, value, "").1;
    });
    changed
}

fn properties(s: &mut State, ui: &mut egui::Ui) {
    let Some(i) = s.sel.filter(|i| *i < s.d.parts.len()) else {
        ui.label(egui::RichText::new("Select a part to edit it. Pick a part in the list to place it (R turns it first).").weak());
        return;
    };
    let mut changed = false;
    let mut package: Option<(String, Vec<String>)> = None;
    let names = {
        let mut n = m::footprint_names();
        n.extend(s.d.custom.keys().cloned());
        n
    };
    {
        let p = &mut s.d.parts[i];
        ui.strong(format!("{}  ({:?})", p.refdes, p.kind));
        changed |= field(ui, "Designator", &mut p.refdes);
        changed |= field(ui, "Value", &mut p.value);
        if matches!(p.kind, Kind::Resistor | Kind::Capacitor | Kind::Inductor)
            && let Some(v) = m::parse_value(&p.value).filter(|v| *v > 0.0)
        {
            // The nearest values that can be bought.
            ui.horizontal_wrapped(|ui| {
                for (name, series) in [("E12", m::Series::E12), ("E24", m::Series::E24), ("E96", m::Series::E96)] {
                    let near = m::write_value(m::nearest(series, v));
                    if ui_kit::button(ui, format!("{name}: {near}"), ui_kit::Button::Small).clicked() {
                        p.value = near;
                        changed = true;
                    }
                }
            });
        }
        if let Some(l) = m::lib_part(&p.lib) {
            if l.options.len() > 1 {
                ui.horizontal(|ui| {
                    ui.add_sized([86.0, 18.0], egui::Label::new("Package"));
                    let options: Vec<&str> = l.options.iter().map(|o| o.footprint).collect();
                    let mut k = options.iter().position(|n| *n == p.footprint).unwrap_or(usize::MAX);
                    if ui_kit::dropdown_picked(ui, "mech-ecad-package", &mut k, &options)
                        && let Some(n) = options.get(k)
                    {
                        package = Some((n.to_string(), Vec::new()));
                    }
                });
            }
            if l.source == "typical" {
                ui.label(egui::RichText::new(tr!("pcb.pins.typical")).small().weak());
            }
        }
        let ratings = p.ratings();
        if !ratings.is_empty() {
            ui.label(tr!("pcb.ratings"));
        }
        for (text, source) in ratings {
            ui.horizontal_wrapped(|ui| {
                ui.label(egui::RichText::new(text).small());
                if source == m::TYPICAL {
                    ui.label(egui::RichText::new(tr!("pcb.rating.typical")).small().weak());
                } else if ui_kit::button(ui, tr!("pcb.rating.sheet"), ui_kit::Button::Small).backing_on_hover_text(source).clicked() {
                    ui.ctx().open_url(egui::OpenUrl::new_tab(source));
                }
            });
        }
        if p.is_real() {
            ui.horizontal(|ui| {
                ui.add_sized([86.0, 18.0], egui::Label::new("Footprint"));
                let options: Vec<&str> = names.iter().map(String::as_str).collect();
                let mut k = names.iter().position(|n| *n == p.footprint).unwrap_or(usize::MAX);
                if ui_kit::dropdown_picked(ui, "mech-ecad-fp", &mut k, &options)
                    && let Some(n) = names.get(k)
                {
                    package = Some((n.clone(), Vec::new()));
                }
            });
            changed |= field(ui, "Part number", &mut p.mpn);
            changed |= field(ui, "Maker", &mut p.manufacturer);
            changed |= field(ui, "Supplier code", &mut p.supplier_pn);
            let mut price = if p.price == 0.0 { String::new() } else { format!("{}", p.price) };
            if field(ui, "Unit price", &mut price) {
                p.price = num(&price, 0.0);
                changed = true;
            }
            if matches!(p.kind, Kind::Ic | Kind::Connector) {
                let mut pins = p.pins.join(", ");
                if ui_kit::multiline_text_field(ui, "Pin names (pin 1 first)", egui::Id::unique("mech-ecad-pins"), &mut pins).changed() {
                    p.pins = pins.split(',').map(|x| x.trim().to_owned()).filter(|x| !x.is_empty()).collect();
                    changed = true;
                }
            }
        }
        ui.horizontal(|ui| {
            if ui_kit::button(ui, "Rotate", ui_kit::Button::Normal).clicked() {
                p.rot = (p.rot + 1) % 4;
                changed = true;
            }
        });
    }
    changed |= sim_ui::part_settings(s, ui, i);
    ui.separator();
    ui.label("KiCad footprint");
    if s.kicad_dir.is_empty() {
        s.kicad_dir = kicad_default_dir();
    }
    field(ui, "Library folder", &mut s.kicad_dir);
    if field(ui, "Search", &mut s.fp_search) && s.fp_search.trim().len() >= 3 {
        s.fp_hits = search_kicad(&s.kicad_dir, s.fp_search.trim());
    }
    let mut take = None;
    egui::ScrollArea::vertical().id_salt("mech-ecad-fp-hits").max_height(140.0).show(ui, |ui| {
        for h in &s.fp_hits {
            let n = h.file_stem().and_then(|x| x.to_str()).unwrap_or("");
            if ui_kit::button(ui, n, ui_kit::Button::Small).clicked() {
                take = Some(h.clone());
            }
        }
    });
    if let Some(h) = take {
        let name = h.file_stem().and_then(|x| x.to_str()).unwrap_or("fp").to_owned();
        match std::fs::read_to_string(&h).ok().and_then(|t| m::read_kicad_mod(&name, &t)) {
            Some(f) => {
                let pads: std::collections::BTreeSet<String> = f.pads.iter().map(|p| p.num.clone()).collect();
                s.d.custom.insert(name.clone(), f);
                let p = &s.d.parts[i];
                let mut extra = Vec::new();
                if matches!(p.kind, Kind::Ic | Kind::Connector) && p.pins.len() < pads.len() {
                    let mut nums: Vec<String> = pads.into_iter().collect();
                    nums.sort_by_key(|x| x.parse::<usize>().unwrap_or(usize::MAX));
                    let have = p.pins.len();
                    extra.extend(nums.into_iter().skip(have));
                }
                package = Some((name, extra));
            }
            None => say(s, "That file has no pads I can read.", true),
        }
    }
    if changed {
        s.dirty = true;
    }
    if let Some((name, extra)) = package {
        edit::change_package(s, i, &name, &extra);
    }
}

fn kicad_default_dir() -> String {
    let c = if cfg!(windows) {
        vec![PathBuf::from(r"C:\Program Files\KiCad\9.0\share\kicad\footprints"), PathBuf::from(r"C:\Program Files\KiCad\8.0\share\kicad\footprints")]
    } else {
        vec![PathBuf::from("/usr/share/kicad/footprints"), PathBuf::from("/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints")]
    };
    c.into_iter().find(|p| p.is_dir()).map(|p| p.display().to_string()).unwrap_or_default()
}

fn search_kicad(dir: &str, q: &str) -> Vec<PathBuf> {
    let q = q.to_lowercase();
    let mut out = Vec::new();
    let Ok(libs) = std::fs::read_dir(dir) else { return out };
    for lib in libs.flatten() {
        let Ok(files) = std::fs::read_dir(lib.path()) else { continue };
        for f in files.flatten() {
            let p = f.path();
            let n = p.file_name().and_then(|x| x.to_str()).unwrap_or("").to_lowercase();
            if n.ends_with(".kicad_mod") && n.contains(&q) {
                out.push(p);
                if out.len() >= 200 {
                    return out;
                }
            }
        }
    }
    out.sort();
    out
}

// ------------------------------------------------------------------------------------------ PCB

fn pcb_world(s: &State, rect: Rect, q: Pos2) -> P {
    [((q.x - rect.min.x - s.pcb_off.x) / s.pcb_zoom) as f64, (-(q.y - rect.min.y - s.pcb_off.y) / s.pcb_zoom) as f64]
}

fn pcb_screen(s: &State, rect: Rect, p: P) -> Pos2 {
    pos2(rect.min.x + s.pcb_off.x + p[0] as f32 * s.pcb_zoom, rect.min.y + s.pcb_off.y - p[1] as f32 * s.pcb_zoom)
}

fn psnap(p: P) -> P {
    [(p[0] / 0.25).round() * 0.25, (p[1] / 0.25).round() * 0.25]
}

/// The end of a segment from `a` towards `b` kept to 0°, 45° or 90°.
fn diag(a: P, b: P) -> P {
    let (dx, dy) = (b[0] - a[0], b[1] - a[1]);
    if dx.abs() > 2.0 * dy.abs() {
        [b[0], a[1]]
    } else if dy.abs() > 2.0 * dx.abs() {
        [a[0], b[1]]
    } else {
        let d = dx.abs().min(dy.abs());
        [a[0] + d * dx.signum(), a[1] + d * dy.signum()]
    }
}

fn pcb_hit_part(d: &Design, w: P) -> Option<usize> {
    d.board_parts().into_iter().rev().find(|i| {
        let p = &d.parts[*i];
        let Some((at, rot, _)) = p.pcb else { return false };
        let Some(f) = d.fp(&p.footprint) else { return false };
        let h = if ((rot / 90.0).round() as i64).rem_euclid(2) == 1 { [f.half[1], f.half[0]] } else { f.half };
        (w[0] - at[0]).abs() <= h[0] && (w[1] - at[1]).abs() <= h[1]
    })
}

fn pcb(s: &mut State, ui: &mut egui::Ui) {
    let avail = ui.available_size();
    ui.horizontal_top(|ui| {
        ui.allocate_ui(vec2(210.0, avail.y), |ui| {
            ui.vertical(|ui| {
                ui.horizontal_wrapped(|ui| {
                    for (t, label) in [(PTool::Select, "Select"), (PTool::Route, "Route"), (PTool::Via, "Via"), (PTool::Delete, "Delete")] {
                        if ui_kit::button(ui, label, if s.ptool == t { ui_kit::Button::SmallSelected } else { ui_kit::Button::Small }).clicked() {
                            s.ptool = t;
                            s.route.clear();
                        }
                    }
                });
                ui.horizontal(|ui| {
                    ui.label("Layer");
                    for (l, label) in [(0, "Top"), (1, "Bottom")] {
                        let look = if s.layer == l { ui_kit::Button::SmallSelected } else { ui_kit::Button::Small };
                        if ui_kit::button(ui, label, look).clicked() && s.layer != l {
                            edit::other_layer(s, &s.d.pads(&s.d.netlist()));
                        }
                    }
                });
                field(ui, "Track (mm)", &mut s.width);
                picked_track(s, ui);
                ui.horizontal_wrapped(|ui| {
                    if ui_kit::button(ui, "Update from schematic", ui_kit::Button::Normal).clicked() {
                        let n = s.d.update_board();
                        s.dirty = true;
                        say(s, format!("{n} new parts set out below the board: drag them into place."), false);
                    }
                    if ui_kit::button(ui, "Check (DRC)", ui_kit::Button::Normal).clicked() {
                        edit::settle(s);
                        s.drc = s.d.drc();
                        s.drc_old = false;
                        let n = s.drc.len();
                        say(s, if n == 0 { "Design rules: clean.".to_string() } else { format!("Design rules, findings (red rings): {n}.") }, n > 0);
                    }
                    ui_kit::checkbox(ui, "Ratsnest", &mut s.rats);
                    if ui_kit::button(ui, "Fit", ui_kit::Button::Normal).clicked() {
                        s.pcb_fit = true;
                    }
                });
                ui.separator();
                ui.strong("Board");
                let b = &mut s.d.board;
                let mut changed = false;
                for (label, v) in [("Width", &mut b.width), ("Height", &mut b.height), ("Corner R", &mut b.corner), ("Thickness", &mut b.thickness)] {
                    let mut t = format!("{v}");
                    if field(ui, label, &mut t) {
                        *v = num(&t, *v);
                        changed = true;
                    }
                }
                ui.strong("Rules (mm)");
                let r = &mut s.d.rules;
                for (label, v) in [
                    ("Clearance", &mut r.clearance),
                    ("Min track", &mut r.track),
                    ("Via", &mut r.via),
                    ("Via drill", &mut r.via_drill),
                    ("Edge", &mut r.edge),
                ] {
                    let mut t = format!("{v}");
                    if field(ui, label, &mut t) {
                        *v = num(&t, *v);
                        changed = true;
                    }
                }
                ui.strong("Copper pours");
                let nets: Vec<String> = s.d.netlist().nets.keys().cloned().collect();
                if !nets.is_empty() {
                    s.pour_net = s.pour_net.min(nets.len() - 1);
                    let options: Vec<&str> = nets.iter().map(String::as_str).collect();
                    ui_kit::dropdown(ui, "mech-ecad-pour", &mut s.pour_net, &options);
                    ui.horizontal(|ui| {
                        for (l, label) in [(0u8, "Pour top"), (1u8, "Pour bottom")] {
                            let has = s.d.board.pours.iter().any(|(n, pl)| *n == nets[s.pour_net] && *pl == l);
                            if ui_kit::button(ui, label, if has { ui_kit::Button::SmallSelected } else { ui_kit::Button::Small }).clicked() {
                                if has {
                                    s.d.board.pours.retain(|(n, pl)| !(*n == nets[s.pour_net] && *pl == l));
                                } else {
                                    s.d.board.pours.retain(|(_, pl)| *pl != l);
                                    s.d.board.pours.push((nets[s.pour_net].clone(), l));
                                }
                                changed = true;
                            }
                        }
                    });
                }
                if changed {
                    s.dirty = true;
                }
                ui.separator();
                if !s.history.loose.is_empty() {
                    ui.label(tr!("pcb.loose", count = &s.history.loose.len().to_string()));
                }
                if s.drc_old {
                    ui.label(egui::RichText::new(tr!("pcb.drc.old")).small().weak());
                }
                egui::ScrollArea::vertical().id_salt("mech-ecad-drc").max_height(avail.y * 0.25).show(ui, |ui| {
                    for (msg, _) in &s.drc {
                        ui.label(egui::RichText::new(msg).small());
                    }
                });
            });
        });
        ui.separator();
        let canvas_w = ui.available_width().max(200.0);
        pcb_canvas(s, ui, vec2(canvas_w, avail.y - 6.0));
    });
}

/// What can be done with the picked piece of track.
fn picked_track(s: &mut State, ui: &mut egui::Ui) {
    let Some(t) = s.tsel.and_then(|k| s.d.tracks.get(k)) else { return };
    let layer = if t.layer == 0 { tr!("pcb.top") } else { tr!("pcb.bottom") };
    ui.label(tr!("pcb.picked", net = &t.net, width = &format!("{}", t.width), layer = layer));
    let mut act = None;
    ui.horizontal_wrapped(|ui| {
        for (k, label) in
            [tr!("pcb.width.piece"), tr!("pcb.width.all"), tr!("pcb.delete.piece"), tr!("pcb.delete.all"), tr!("pcb.reroute")].into_iter().enumerate()
        {
            if ui_kit::button(ui, label, ui_kit::Button::Small).clicked() {
                act = Some(k);
            }
        }
    });
    let Some(act) = act else { return };
    let pads = s.d.pads(&s.d.netlist());
    let width = num(&s.width, s.d.rules.track).max(0.05);
    match act {
        0 | 1 => edit::set_width(s, &pads, act == 1, width),
        2 => edit::delete_picked(s),
        _ => edit::delete_connection(s, &pads, act == 4),
    }
}

fn pcb_canvas(s: &mut State, ui: &mut egui::Ui, size: Vec2) {
    let (rect, resp) = ui.allocate_exact_size(size, Sense::click_and_drag());
    let painter = ui.painter_at(rect);
    painter.rect_filled(rect, 2.0, Color32::from_rgb(18, 20, 22));
    if std::mem::take(&mut s.pcb_fit) {
        let (zoom, mid) = fit_view(rect.size(), [0.0, 0.0], [s.d.board.width, s.d.board.height]);
        s.pcb_zoom = zoom.clamp(1.0, 40.0);
        s.pcb_off = rect.size() / 2.0 + vec2(-mid[0] as f32, mid[1] as f32) * s.pcb_zoom;
    }
    if resp.dragged_by(egui::PointerButton::Middle) || (resp.dragged_by(egui::PointerButton::Secondary) && s.route.is_empty()) {
        s.pcb_off += resp.drag_delta();
    }
    if let Some(hp) = resp.hover_pos() {
        // The wheel and pinch through navigation (claimed, so nothing under the canvas moves too).
        let (scroll, _, pinch) = crate::navigation::axis_wheel(ui.ctx(), rect.height());
        if scroll != 0.0 || pinch != 1.0 {
            let before = pcb_world(s, rect, hp);
            s.pcb_zoom = (s.pcb_zoom * (1.0 + scroll * 0.0015) * pinch).clamp(1.0, 120.0);
            let after = pcb_screen(s, rect, before);
            s.pcb_off += hp - after;
        }
    }
    let nl = s.d.netlist();
    let pads = s.d.pads(&nl);
    let raw_hover = resp.hover_pos().map(|p| pcb_world(s, rect, p));
    let (key_r, key_f, key_v, key_esc, key_del) = ui.input(|i| {
        (
            i.key_pressed(egui::Key::R),
            i.key_pressed(egui::Key::F),
            i.key_pressed(egui::Key::V),
            i.key_pressed(egui::Key::Escape),
            i.key_pressed(egui::Key::Delete) || i.key_pressed(egui::Key::Backspace),
        )
    });
    let typing = !s.focused || ui.ctx().egui_wants_keyboard_input();
    let width = num(&s.width, s.d.rules.track).max(0.05);
    // Pads and tracks catch the pointer from a few pixels away.
    let tol = (6.0 / f64::from(s.pcb_zoom)).min(0.6);
    // Edit.
    if resp.clicked_by(egui::PointerButton::Primary)
        && let Some(raw) = raw_hover
    {
        match s.ptool {
            PTool::Route => edit::route_click(s, &pads, raw, width, tol),
            PTool::Via => edit::via_click(s, &pads, raw, tol),
            PTool::Delete => edit::delete_click(s, raw, tol),
            PTool::Select => {
                s.tsel = if pads.iter().any(|p| m::inside_pad(p, raw)) { None } else { edit::track_at(s, raw, tol / 2.0) };
                s.sel = if s.tsel.is_some() { None } else { pcb_hit_part(&s.d, raw) };
            }
        }
    }
    if !typing && key_v && s.ptool == PTool::Route && !s.route.is_empty() {
        edit::other_layer(s, &pads);
    }
    if key_esc || resp.double_clicked() || (resp.clicked_by(egui::PointerButton::Secondary) && !s.route.is_empty()) {
        s.route.clear();
    }
    if s.ptool == PTool::Select {
        if resp.drag_started_by(egui::PointerButton::Primary)
            && let Some(raw) = resp.interact_pointer_pos().map(|p| pcb_world(s, rect, p))
            && let Some(i) = pcb_hit_part(&s.d, raw)
        {
            let at = s.d.parts[i].pcb.map(|x| x.0).unwrap_or(raw);
            (s.sel, s.tsel) = (Some(i), None);
            s.pdrag = Some((i, [raw[0] - at[0], raw[1] - at[1]]));
        }
        if resp.dragged_by(egui::PointerButton::Primary)
            && let (Some((i, grab)), Some(p)) = (s.pdrag, resp.interact_pointer_pos())
        {
            let w = pcb_world(s, rect, p);
            let to = psnap([w[0] - grab[0], w[1] - grab[1]]);
            if let Some(pc) = s.d.parts[i].pcb.as_mut()
                && pc.0 != to
            {
                pc.0 = to;
                s.dirty = true;
            }
        }
        if resp.drag_stopped() {
            s.pdrag = None;
        }
        if !typing
            && let Some(i) = s.sel.filter(|i| *i < s.d.parts.len())
            && let Some(pc) = s.d.parts[i].pcb.as_mut()
        {
            if key_r {
                pc.1 = (pc.1 + 90.0).rem_euclid(360.0);
                s.dirty = true;
            }
            if key_f {
                pc.2 = !pc.2;
                s.dirty = true;
            }
        }
    }
    if !typing && key_del && s.ptool == PTool::Select {
        edit::delete_picked(s);
    }
    // Draw: board, pours, copper, silk, ratsnest, markers.
    let outline: Vec<Pos2> = s.d.board.outline().iter().map(|p| pcb_screen(s, rect, *p)).collect();
    painter.add(egui::Shape::convex_polygon(outline.clone(), Color32::from_rgb(14, 58, 36), Stroke::new(1.5, Color32::from_rgb(230, 210, 90))));
    for (k, (net, l)) in s.d.board.pours.iter().enumerate() {
        let c = if *l == 0 { Color32::from_rgba_unmultiplied(200, 70, 60, 40) } else { Color32::from_rgba_unmultiplied(70, 120, 220, 40) };
        painter.add(egui::Shape::convex_polygon(outline.clone(), c, Stroke::NONE));
        painter.text(
            pcb_screen(s, rect, [0.0, 0.0]) + vec2(6.0 + 130.0 * k as f32, 6.0),
            egui::Align2::LEFT_TOP,
            format!("{net} pour, {}", if *l == 0 { "top" } else { "bottom" }),
            egui::FontId::proportional(11.0),
            c.gamma_multiply(5.0),
        );
    }
    let z = s.pcb_zoom;
    let layer_c =
        |l: u8, a: f32| if l == 0 { Color32::from_rgb(200, 64, 52).gamma_multiply(a) } else { Color32::from_rgb(64, 112, 210).gamma_multiply(a) };
    let active = s.layer;
    for l in [1 - active, active] {
        let a = if l == active { 1.0 } else { 0.55 };
        for t in s.d.tracks.iter().filter(|t| t.layer == l) {
            painter.line_segment([pcb_screen(s, rect, t.a), pcb_screen(s, rect, t.b)], Stroke::new((t.width as f32 * z).max(1.0), layer_c(l, a)));
            painter.circle_filled(pcb_screen(s, rect, t.a), (t.width as f32 * z / 2.0).max(0.5), layer_c(l, a));
            painter.circle_filled(pcb_screen(s, rect, t.b), (t.width as f32 * z / 2.0).max(0.5), layer_c(l, a));
        }
    }
    if let Some(t) = s.tsel.and_then(|k| s.d.tracks.get(k)) {
        painter.line_segment(
            [pcb_screen(s, rect, t.a), pcb_screen(s, rect, t.b)],
            Stroke::new((t.width as f32 * z).max(1.0) + 3.0, Color32::from_rgb(242, 178, 41)),
        );
    }
    for p in &pads {
        let c = if p.drill > 0.0 {
            Color32::from_rgb(212, 175, 90)
        } else {
            layer_c(if p.top { 0 } else { 1 }, if (p.top as u8 == 1) == (active == 0) { 1.0 } else { 0.55 })
        };
        let ctr = pcb_screen(s, rect, p.at);
        let sz = vec2(p.size[0] as f32 * z, p.size[1] as f32 * z);
        if p.round {
            painter.rect_filled(Rect::from_center_size(ctr, sz), sz.min_elem() / 2.0, c);
        } else {
            painter.rect_filled(Rect::from_center_size(ctr, sz), 0.0, c);
        }
        if p.drill > 0.0 {
            let (a, b) = p.hole();
            let (hole, dark) = (p.drill as f32 * z, Color32::from_rgb(18, 20, 22));
            painter.circle_filled(pcb_screen(s, rect, a), hole / 2.0, dark);
            if p.slot > 0.0 {
                painter.circle_filled(pcb_screen(s, rect, b), hole / 2.0, dark);
                painter.line_segment([pcb_screen(s, rect, a), pcb_screen(s, rect, b)], Stroke::new(hole, dark));
            }
        }
        if z > 10.0 && !p.net.is_empty() {
            painter.text(
                ctr,
                egui::Align2::CENTER_CENTER,
                &p.net,
                egui::FontId::proportional((z * 0.35).clamp(7.0, 12.0)),
                Color32::from_white_alpha(170),
            );
        }
    }
    for v in &s.d.vias {
        let c = pcb_screen(s, rect, v.at);
        painter.circle_filled(c, v.size as f32 * z / 2.0, Color32::from_rgb(190, 190, 190));
        painter.circle_filled(c, v.drill as f32 * z / 2.0, Color32::from_rgb(18, 20, 22));
    }
    for i in s.d.board_parts() {
        let p = &s.d.parts[i];
        let Some((at, rot, top)) = p.pcb else { continue };
        let Some(f) = s.d.fp(&p.footprint) else { continue };
        let h = if ((rot / 90.0).round() as i64).rem_euclid(2) == 1 { [f.half[1], f.half[0]] } else { f.half };
        let r = Rect::from_two_pos(pcb_screen(s, rect, [at[0] - h[0], at[1] - h[1]]), pcb_screen(s, rect, [at[0] + h[0], at[1] + h[1]]));
        let silk = if top { Color32::from_rgb(235, 235, 225) } else { Color32::from_rgb(150, 170, 210) };
        let sel = s.sel == Some(i);
        for (a, b) in s.d.silk(i) {
            painter.line_segment([pcb_screen(s, rect, a), pcb_screen(s, rect, b)], Stroke::new((0.15 * z).max(1.0), silk));
        }
        let edge = if sel { Stroke::new(2.0, Color32::from_rgb(242, 178, 41)) } else { Stroke::new(1.0, silk.gamma_multiply(0.25)) };
        painter.rect_stroke(r, 0.0, edge, egui::StrokeKind::Middle);
        painter.text(
            r.center_top() + vec2(0.0, -1.0),
            egui::Align2::CENTER_BOTTOM,
            &p.refdes,
            egui::FontId::proportional((z * 0.9).clamp(8.0, 16.0)),
            silk,
        );
    }
    if s.rats {
        for (_, a, b) in s.d.ratsnest(&nl) {
            painter.line_segment(
                [pcb_screen(s, rect, a), pcb_screen(s, rect, b)],
                Stroke::new(1.0, Color32::from_rgba_unmultiplied(240, 230, 120, 160)),
            );
        }
    }
    for (_, at) in &s.drc {
        painter.circle_stroke(pcb_screen(s, rect, *at), 9.0, Stroke::new(2.0, Color32::from_rgb(255, 60, 60)));
    }
    // Copper that leads nowhere, but for the end being drawn.
    for (_, at) in s.history.loose.iter().filter(|(_, at)| s.route.last().is_none_or(|l| m::dist(*l, *at) > 1e-6)) {
        painter.circle_stroke(pcb_screen(s, rect, *at), 7.0, Stroke::new(2.0, Color32::from_rgb(255, 150, 40)));
    }
    if let (Some(last), Some(raw)) = (s.route.last().copied(), raw_hover) {
        let (points, end) = edit::route_to(s, &pads, raw, tol);
        let mut from = last;
        for p in points {
            painter
                .line_segment([pcb_screen(s, rect, from), pcb_screen(s, rect, p)], Stroke::new((width as f32 * z).max(1.0), layer_c(s.layer, 0.7)));
            from = p;
        }
        if let Some(h) = end {
            painter.circle_stroke(pcb_screen(s, rect, h.at), 8.0, Stroke::new(1.5, Color32::from_white_alpha(170)));
        }
    }
    hint(&painter, rect, &tr!("pcb.hint"), Color32::from_gray(150));
}

// ------------------------------------------------------------------------------------------ BOM

fn bom(s: &mut State, ui: &mut egui::Ui) {
    let lines = s.d.bom();
    let boards = num(&s.boards, 1.0).max(1.0) as usize;
    ui.horizontal(|ui| {
        ui.label("Boards to build");
        ui.scope(|ui| {
            ui.set_max_width(60.0);
            ui_kit::text_field(ui, &mut s.boards, "");
        });
        let total: f64 = lines.iter().map(|l| l.price * (l.refs.len() * boards) as f64).sum();
        let missing = lines.iter().filter(|l| l.mpn.is_empty() && l.supplier_pn.is_empty()).count();
        ui.label(format!(
            "{} lines, {} parts a board. Parts cost {:.2} for {boards} boards ({:.2} each).{}",
            lines.len(),
            lines.iter().map(|l| l.refs.len()).sum::<usize>(),
            total,
            total / boards as f64,
            if missing > 0 { format!(" {missing} lines have no part number yet.") } else { String::new() }
        ));
        if ui_kit::button(ui, "Export", ui_kit::Button::Normal).clicked() {
            write_bom(s);
        }
    });
    ui.separator();
    let cols = [
        ui_kit::Column::new("Designators", 1.4),
        ui_kit::Column::new("Qty", 0.4),
        ui_kit::Column::new("Value", 1.8),
        ui_kit::Column::new("Footprint", 2.4),
        ui_kit::Column::new("Part number", 1.8),
        ui_kit::Column::new("Supplier code", 1.0),
        ui_kit::Column::new("Unit price", 1.0),
        ui_kit::Column::new(tr!("pcb.bom.ratings"), 2.6).flex(),
    ];
    let mut clicked = None;
    // The table scrolls, or a long list makes the window taller than the screen; the line picked is edited below it.
    let below = if s.bom_sel.is_some_and(|i| i < lines.len()) { 220.0 } else { 0.0 };
    let height = (ui.available_height() - below).max(120.0);
    egui::ScrollArea::vertical().id_salt("mech-ecad-bom-scroll").max_height(height).show(ui, |ui| {
        ui_kit::table_custom(ui, "mech-ecad-bom", &cols, "No parts yet: place some in the schematic.", |ui, t| {
            t.headers(ui, |_, _| false);
            for (i, l) in lines.iter().enumerate() {
                let r = t.row(ui, &i.to_string(), s.bom_sel == Some(i), |cells| {
                    for c in [
                        l.refs.join(", "),
                        format!("{}", l.refs.len() * boards),
                        l.value.clone(),
                        l.footprint.clone(),
                        l.mpn.clone(),
                        l.supplier_pn.clone(),
                        if l.price > 0.0 { format!("{:.4}", l.price) } else { String::new() },
                        l.ratings.clone(),
                    ] {
                        cells.cell(|ui| ui_kit::text(ui, &c, ui_kit::Text::Cell));
                    }
                });
                if r.clicked() {
                    clicked = Some(i);
                }
            }
        });
    });
    if let Some(i) = clicked {
        s.bom_sel = Some(i);
        let l = &lines[i];
        s.bom_edit =
            [l.mpn.clone(), l.manufacturer.clone(), l.supplier_pn.clone(), if l.price > 0.0 { format!("{}", l.price) } else { String::new() }];
    }
    if let Some(i) = s.bom_sel.filter(|i| *i < lines.len()) {
        ui.separator();
        ui.strong(format!("{} ({})", lines[i].refs.join(", "), lines[i].value));
        let [a, b, c, d] = &mut s.bom_edit;
        field(ui, "Part number", a);
        field(ui, "Maker", b);
        field(ui, "Supplier code", c);
        field(ui, "Unit price", d);
        if ui_kit::button(ui, "Apply to the line", ui_kit::Button::Normal).clicked() {
            let refs = lines[i].refs.clone();
            let e = s.bom_edit.clone();
            for p in s.d.parts.iter_mut().filter(|p| refs.contains(&p.refdes)) {
                p.mpn = e[0].trim().to_owned();
                p.manufacturer = e[1].trim().to_owned();
                p.supplier_pn = e[2].trim().to_owned();
                p.price = num(&e[3], 0.0);
            }
            s.dirty = true;
            s.bom_sel = None;
            say(s, format!("{} updated.", refs.join(", ")), false);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_fit_check_has_one_line_for_each_two_parts() {
        let owner: HashMap<String, String> = [("Pin 1", "U1"), ("Body", "U1"), ("Can", "C1")].map(|(a, b)| (a.to_owned(), b.to_owned())).into();
        let found = json!({
            "overlaps": [{"a": "Pin 1", "b": "Lid", "volume_mm3": 1.0}, {"a": "Lid", "b": "Body", "volume_mm3": 2.5}],
            "near": [{"a": "Body", "b": "Lid", "distance_mm": 0.0}, {"a": "Can", "b": "Lid", "distance_mm": 0.6}, {"a": "Can", "b": "Lid", "distance_mm": 0.3}],
        });
        assert_eq!(fit_lines(&found, &owner), ["Lid hits U1 (3.5 mm³)", "C1 is 0.30 mm from Lid"]);
    }

    #[test]
    fn the_board_takes_the_size_of_the_selected_body() {
        let mut h = crate::scenario::Harness::new();
        run(&mut h.app, "solid.box", json!({"length": 62.0, "width": 41.0, "height": 3.0, "corner": [5.0, 6.0, 7.0], "body_name": "Floor"})).unwrap();
        h.app.session.selection = vec![mstudio_engine::Sel::Body { name: "Floor".into() }];
        size_from_body(&mut h.app);
        let s = st(&mut h.app);
        assert_eq!((s.d.board.width, s.d.board.height), (62.0, 41.0), "{}", s.status.0);
        assert_eq!(s.origin, "5.00 6.00 10.00");
    }

    #[test]
    fn a_long_message_does_not_widen_the_editor() {
        let mut h = crate::scenario::Harness::new();
        let wide = |h: &mut crate::scenario::Harness, text: String| {
            h.app.mechatronics.ui.ecad.status = (text, false);
            for _ in 0..4 {
                let input = egui::RawInput { screen_rect: Some(Rect::from_min_size(Pos2::ZERO, vec2(1700.0, 1000.0))), ..Default::default() };
                h.ctx.clone().run_ui(input, |ui| editor(&mut h.app, ui.ctx())).textures_delta.clear();
            }
            let area = h.ctx.memory(|m| m.area_rect(egui::Id::unique("mech-ecad-editor")));
            area.expect("the editor is on screen").width()
        };
        (st(&mut h.app).loaded, st(&mut h.app).open, st(&mut h.app).view) = (true, true, 1);
        h.frame();
        let before = wide(&mut h, "Saved.".into());
        assert_eq!(wide(&mut h, "A long message about the board. ".repeat(20)), before);
    }

    #[test]
    fn fit_shows_the_whole_drawing() {
        let mut d = Design::default();
        assert!(sch_bounds(&d).is_none());
        d.wires.push(Wire { a: [-10.0, 5.0], b: [190.0, 5.0] });
        d.labels.push(Label { name: "SDA".into(), at: [40.0, 85.0] });
        let Some((lo, hi)) = sch_bounds(&d) else { panic!("nothing found") };
        assert_eq!((lo, hi), ([-10.0, 5.0], [190.0, 85.0]));
        let (zoom, mid) = fit_view(vec2(860.0, 480.0), lo, hi);
        assert_eq!((zoom, mid), (4.0, [90.0, 45.0]));
    }
    #[test]
    fn another_board_starts_without_the_last_ones_findings() {
        let mut s = State { erc: vec!["R1 pin 1 is not connected".into()], fit: vec!["Lid hits U1".into()], bom_sel: Some(3), ..Default::default() };
        forget_findings(&mut s);
        assert!(s.erc.is_empty() && s.drc.is_empty() && s.fit.is_empty() && s.bom_sel.is_none());
    }
}
