//! The Systems panel: the parts of CATIA's way of working that a mechatronics design needs, on the
//! app's own commands.
//!
//! * Knowledge: parameters and formulas, checks (expressions over parameters and measured values
//!   that must hold, with a pass/fail report), reactions (if a condition holds, set a parameter),
//!   the design table (configurations) and templates: a design published with its parameters and
//!   instantiated into another with new values (`component.insert_design` with `parameters`).
//! * Tubing: tube and pipe lines routed through picked points at the spec's bend radius, with the
//!   bend table a tube bender works from (LRA: length, rotation, angle), developed length, weight,
//!   fluid volume, working pressure (Barlow) and pressure drop at a flow (Darcy–Weisbach).
//! * Composites: a ply stack (material, angle), its laminate stiffness by classical laminate
//!   theory (A, B, D; Ex, Ey, Gxy, νxy), symmetry and balance, first-ply failure under in-plane
//!   loads (Tsai–Wu), and the laminate applied to a surface as a thickened body.
//! * DMU: big-assembly review: counts and mass, clash and clearance checks, sections, clashes
//!   through a motion study, isolate display, and where-used across a folder of designs.
use std::collections::BTreeMap;
use std::path::PathBuf;

use serde_json::{Value, json};

use crate::SolveApp;
use crate::ui_kit;

// ------------------------------------------------------------------------------------------ data

/// (name, OD mm, wall mm)
const TUBES: &[(&str, f64, f64)] = &[
    ("Tube 6 × 1", 6.0, 1.0),
    ("Tube 8 × 1", 8.0, 1.0),
    ("Tube 10 × 1", 10.0, 1.0),
    ("Tube 12 × 1.5", 12.0, 1.5),
    ("Tube 16 × 1.5", 16.0, 1.5),
    ("Tube 20 × 2", 20.0, 2.0),
    ("Tube 25 × 2", 25.0, 2.0),
    ("Tube 1/4\" × 0.035\"", 6.35, 0.89),
    ("Tube 3/8\" × 0.035\"", 9.53, 0.89),
    ("Tube 1/2\" × 0.049\"", 12.7, 1.24),
    ("Pipe 1/2\" sch 40", 21.3, 2.77),
    ("Pipe 3/4\" sch 40", 26.7, 2.87),
    ("Pipe 1\" sch 40", 33.4, 3.38),
    ("Pipe 2\" sch 40", 60.3, 3.91),
];
/// (name, allowable stress MPa, density g/cm³)
const TUBE_MATERIALS: &[(&str, f64, f64)] = &[
    ("Stainless 316L", 115.0, 8.0),
    ("Carbon steel", 138.0, 7.85),
    ("Copper", 41.0, 8.94),
    ("Aluminium 6061-T6", 60.0, 2.70),
    ("Nylon PA12", 12.0, 1.01),
    ("PTFE", 5.0, 2.17),
];
/// (name, density kg/m³, viscosity Pa·s)
const FLUIDS: &[(&str, f64, f64)] = &[
    ("Water 20 °C", 998.0, 1.0e-3),
    ("Hydraulic oil ISO VG 46", 870.0, 0.040),
    ("Coolant (50 % glycol)", 1070.0, 3.5e-3),
    ("Air 6 bar", 7.2, 1.8e-5),
    ("Diesel", 830.0, 3.0e-3),
];

/// A ply material: (name, E1, E2, G12 MPa, ν12, ply t mm, density g/cm³, Xt, Xc, Yt, Yc, S MPa)
struct PlyMat {
    name: &'static str,
    e1: f64,
    e2: f64,
    g12: f64,
    nu12: f64,
    t: f64,
    rho: f64,
    xt: f64,
    xc: f64,
    yt: f64,
    yc: f64,
    s: f64,
}
const PLY_MATERIALS: &[PlyMat] = &[
    PlyMat {
        name: "Carbon/epoxy UD (T300)",
        e1: 181000.0,
        e2: 10300.0,
        g12: 7170.0,
        nu12: 0.28,
        t: 0.125,
        rho: 1.60,
        xt: 1500.0,
        xc: 1500.0,
        yt: 40.0,
        yc: 246.0,
        s: 68.0,
    },
    PlyMat {
        name: "Carbon/epoxy woven 3K",
        e1: 70000.0,
        e2: 70000.0,
        g12: 5000.0,
        nu12: 0.10,
        t: 0.25,
        rho: 1.55,
        xt: 600.0,
        xc: 570.0,
        yt: 600.0,
        yc: 570.0,
        s: 90.0,
    },
    PlyMat {
        name: "E-glass/epoxy UD",
        e1: 38600.0,
        e2: 8270.0,
        g12: 4140.0,
        nu12: 0.26,
        t: 0.15,
        rho: 1.80,
        xt: 1062.0,
        xc: 610.0,
        yt: 31.0,
        yc: 118.0,
        s: 72.0,
    },
    PlyMat {
        name: "E-glass woven",
        e1: 20000.0,
        e2: 20000.0,
        g12: 3000.0,
        nu12: 0.13,
        t: 0.20,
        rho: 1.85,
        xt: 300.0,
        xc: 250.0,
        yt: 300.0,
        yc: 250.0,
        s: 50.0,
    },
    PlyMat {
        name: "Aramid/epoxy UD (Kevlar 49)",
        e1: 76000.0,
        e2: 5500.0,
        g12: 2300.0,
        nu12: 0.34,
        t: 0.125,
        rho: 1.38,
        xt: 1400.0,
        xc: 235.0,
        yt: 12.0,
        yc: 53.0,
        s: 34.0,
    },
    PlyMat {
        name: "Flax/epoxy UD",
        e1: 30000.0,
        e2: 4000.0,
        g12: 2000.0,
        nu12: 0.33,
        t: 0.20,
        rho: 1.30,
        xt: 280.0,
        xc: 120.0,
        yt: 20.0,
        yc: 80.0,
        s: 35.0,
    },
    PlyMat {
        name: "PVC foam core 80 kg/m³, 5 mm",
        e1: 70.0,
        e2: 70.0,
        g12: 27.0,
        nu12: 0.30,
        t: 5.0,
        rho: 0.08,
        xt: 1.6,
        xc: 1.0,
        yt: 1.6,
        yc: 1.0,
        s: 1.0,
    },
];

#[derive(Default)]
pub struct State {
    tab: usize,
    status: (String, bool),
    loaded_for: Option<String>,
    bodies: Vec<String>,
    // knowledge
    params: Vec<[String; 4]>,
    p_name: String,
    p_expr: String,
    p_unit: String,
    checks: Vec<(String, String)>,
    check_results: Vec<[String; 3]>,
    c_name: String,
    c_expr: String,
    reactions: Vec<(String, String, String)>,
    r_if: String,
    r_param: String,
    r_expr: String,
    configs: Vec<String>,
    config_active: String,
    templates: Vec<(String, PathBuf, String)>,
    t_name: String,
    t_values: String,
    picked_template: Option<usize>,
    picked_check: Option<usize>,
    picked_reaction: Option<usize>,
    knowledge_tab: usize,
    // tubing
    tube: usize,
    tube_material: usize,
    fluid: usize,
    bend_factor: String,
    flow: String,
    pressure: String,
    line_name: String,
    lines: Vec<String>,
    picked_line: Option<usize>,
    bends: Vec<[String; 5]>,
    line_report: Vec<(String, String)>,
    // composites
    plies: Vec<(usize, f64)>,
    ply_material: usize,
    ply_angle: String,
    picked_ply: Option<usize>,
    nx: String,
    ny: String,
    nxy: String,
    laminate: Vec<(String, String)>,
    ply_results: Vec<[String; 4]>,
    lam_body: usize,
    // dmu
    dmu: Vec<(String, String)>,
    clashes: Vec<[String; 4]>,
    clearance: String,
    section_plane: usize,
    section_at: String,
    studies: Vec<String>,
    study: usize,
    where_root: String,
    where_used: Vec<[String; 2]>,
}

fn st(app: &mut SolveApp) -> &mut State {
    &mut app.mechatronics.ui.systems
}

fn run(app: &mut SolveApp, command: &str, params: Value) -> Result<Value, String> {
    crate::control::execute(app, command, params)
}

fn num(v: &str, d: f64) -> f64 {
    v.trim().parse::<f64>().ok().filter(|x| x.is_finite()).unwrap_or(d)
}

fn say(app: &mut SolveApp, text: impl Into<String>, bad: bool) {
    st(app).status = (text.into(), bad);
}

fn home() -> PathBuf {
    std::env::var_os(if cfg!(windows) { "USERPROFILE" } else { "HOME" }).map(PathBuf::from).unwrap_or_default()
}

fn design_key(app: &SolveApp) -> String {
    let name: String = app.session.doc.name.chars().map(|c| if c.is_alphanumeric() || c == '-' || c == '_' { c } else { '_' }).collect();
    if name.is_empty() { "design".into() } else { name }
}

fn systems_dir(app: &SolveApp) -> PathBuf {
    home().join("mstudio-team").join("systems").join(design_key(app))
}

fn templates_dir() -> PathBuf {
    home().join("mstudio-team").join("templates")
}

fn row(ui: &mut egui::Ui, label: &str, add: impl FnOnce(&mut egui::Ui)) {
    ui.horizontal(|ui| {
        ui.add_sized([130.0, 20.0], egui::Label::new(label).truncate());
        add(ui);
    });
}

fn text_field(ui: &mut egui::Ui, label: &str, value: &mut String, hint: &str) {
    row(ui, label, |ui| {
        ui_kit::text_field(ui, value, hint);
    });
}

fn dropdown(ui: &mut egui::Ui, label: &str, id: &str, index: &mut usize, names: &[&str]) {
    row(ui, label, |ui| {
        ui_kit::dropdown(ui, id, index, if names.is_empty() { &["(none)"] } else { names });
    });
}

fn note(ui: &mut egui::Ui, text: &str) {
    ui_kit::text(ui, text, ui_kit::Text::Note("mech-systems-note"));
}

fn heading(ui: &mut egui::Ui, text: &str) {
    ui.add_space(6.0);
    ui_kit::text(ui, text, ui_kit::Text::Heading(text));
}

fn buttons(ui: &mut egui::Ui, items: &[(&str, &'static str)], primary: Option<&str>) -> Option<&'static str> {
    let mut hit = None;
    ui.horizontal_wrapped(|ui| {
        for (label, id) in items {
            let style = if primary == Some(*id) { ui_kit::Button::Primary } else { ui_kit::Button::Normal };
            if ui_kit::button(ui, *label, style).clicked() {
                hit = Some(*id);
            }
        }
    });
    hit
}

fn table(ui: &mut egui::Ui, id: &str, headers: &[&str], rows: &[Vec<String>], picked: Option<usize>, empty: &str) -> Option<usize> {
    let cols: Vec<ui_kit::Column> = headers
        .iter()
        .enumerate()
        .map(|(i, h)| if i == headers.len() - 1 { ui_kit::Column::new(h, 1.0).flex() } else { ui_kit::Column::new(h, 0.0) })
        .collect();
    let mut clicked = None;
    ui.push_id(id, |ui| {
        ui_kit::table_custom(ui, id, &cols, empty, |ui, t| {
            t.headers(ui, |_, _| false);
            for (i, r) in rows.iter().enumerate() {
                let response = t.row(ui, &i.to_string(), picked == Some(i), |cells| {
                    for c in r {
                        cells.cell(|ui| ui_kit::text(ui, c, ui_kit::Text::Cell));
                    }
                });
                if response.clicked() {
                    clicked = Some(i);
                }
            }
        });
    });
    clicked
}

fn kv_table(ui: &mut egui::Ui, id: &str, rows: &[(String, String)]) {
    let rows: Vec<Vec<String>> = rows.iter().map(|(a, b)| vec![a.clone(), b.clone()]).collect();
    table(ui, id, &["Quantity", "Value"], &rows, None, "");
}

// ------------------------------------------------------------------------------------------ persistence

fn load(app: &mut SolveApp) {
    let key = design_key(app);
    if st(app).loaded_for.as_deref() == Some(key.as_str()) {
        return;
    }
    let file = systems_dir(app).join("systems.json");
    let v: Value = std::fs::read_to_string(&file).ok().and_then(|t| serde_json::from_str(&t).ok()).unwrap_or(Value::Null);
    let s = st(app);
    s.loaded_for = Some(key);
    let pair = |x: &Value, a: &str, b: &str| (x[a].as_str().unwrap_or("").to_owned(), x[b].as_str().unwrap_or("").to_owned());
    s.checks = v["checks"].as_array().into_iter().flatten().map(|x| pair(x, "name", "expr")).collect();
    s.reactions = v["reactions"]
        .as_array()
        .into_iter()
        .flatten()
        .map(|x| {
            (x["if"].as_str().unwrap_or("").to_owned(), x["param"].as_str().unwrap_or("").to_owned(), x["expr"].as_str().unwrap_or("").to_owned())
        })
        .collect();
    s.lines = v["lines"].as_array().into_iter().flatten().filter_map(|x| x.as_str().map(str::to_owned)).collect();
    s.plies = v["plies"]
        .as_array()
        .into_iter()
        .flatten()
        .filter_map(|x| Some((x[0].as_u64()? as usize, x[1].as_f64()?)))
        .filter(|p| p.0 < PLY_MATERIALS.len())
        .collect();
    if s.bend_factor.is_empty() {
        s.bend_factor = "3".into();
        s.flow = "10".into();
        s.pressure = "10".into();
        s.nx = "100".into();
        s.ny = "0".into();
        s.nxy = "0".into();
        s.clearance = "1".into();
    }
}

fn save(app: &mut SolveApp) {
    let s = &app.mechatronics.ui.systems;
    let v = json!({
        "checks": s.checks.iter().map(|(n, e)| json!({"name": n, "expr": e})).collect::<Vec<_>>(),
        "reactions": s.reactions.iter().map(|(i, p, e)| json!({"if": i, "param": p, "expr": e})).collect::<Vec<_>>(),
        "lines": s.lines,
        "plies": s.plies.iter().map(|(m, a)| json!([m, a])).collect::<Vec<_>>(),
    });
    let dir = systems_dir(app);
    let _ =
        std::fs::create_dir_all(&dir).and_then(|_| std::fs::write(dir.join("systems.json"), serde_json::to_string_pretty(&v).unwrap_or_default()));
}

fn refresh_bodies(app: &mut SolveApp) {
    if let Ok(v) = run(app, "document.inspect", json!({})) {
        st(app).bodies = v["bodies"]
            .as_array()
            .into_iter()
            .flatten()
            .filter(|b| b["visible"].as_bool() != Some(false))
            .filter_map(|b| b["name"].as_str().map(str::to_owned))
            .collect();
    }
}

// ------------------------------------------------------------------------------------------ panel

pub fn draw(app: &mut SolveApp, ui: &mut egui::Ui) {
    load(app);
    if st(app).bodies.is_empty() {
        refresh_bodies(app);
    }
    let (msg, bad) = st(app).status.clone();
    if !msg.is_empty() {
        ui_kit::text(ui, &msg, ui_kit::Text::Report("mech-systems-status", bad));
    }
    let mut tab = st(app).tab;
    ui.push_id("mech-systems-tabs", |ui| ui_kit::segmented(ui, &mut tab, &["Knowledge", "Tubing", "Composites", "DMU"], Default::default()));
    st(app).tab = tab;
    match tab {
        0 => knowledge(app, ui),
        1 => tubing(app, ui),
        2 => composites(app, ui),
        _ => dmu(app, ui),
    }
}

// ------------------------------------------------------------------------------------------ knowledge

fn refresh_params(app: &mut SolveApp) {
    if let Ok(v) = run(app, "parameters.list", json!({"filter": "user"})) {
        st(app).params = v["parameters"]
            .as_array()
            .into_iter()
            .flatten()
            .map(|p| {
                [
                    p["name"].as_str().unwrap_or("").to_owned(),
                    p["expression"].as_str().map(str::to_owned).unwrap_or_else(|| p["expression"].to_string()),
                    p["display_value"].as_str().map(str::to_owned).unwrap_or_else(|| p["value"].to_string()),
                    p["comment"].as_str().unwrap_or("").to_owned(),
                ]
            })
            .collect();
    }
    if let Ok(v) = run(app, "config.table", json!({})) {
        let s = st(app);
        s.configs = v["rows"].as_array().into_iter().flatten().filter_map(|r| r["name"].as_str().map(str::to_owned)).collect();
        s.config_active = v["active"].as_str().or_else(|| v["active_row"].as_str()).unwrap_or("").to_owned();
    }
    refresh_templates(app);
}

/// Every value a check or reaction can name: the user parameters (mm/deg) and measured ones
/// (`mass_kg`, `size_x`/`size_y`/`size_z` mm, `volume_mm3`, `bodies`).
fn variables(app: &mut SolveApp) -> BTreeMap<String, f64> {
    let mut vars = BTreeMap::new();
    if let Ok(v) = run(app, "parameters.list", json!({"filter": "all"})) {
        for p in v["parameters"].as_array().into_iter().flatten() {
            if let (Some(n), Some(x)) = (p["name"].as_str(), p["value"].as_f64()) {
                vars.insert(n.to_owned(), x);
            }
        }
    }
    if let Ok(v) = run(app, "assembly.mass_properties", json!({})) {
        if let Some(m) = v["mass"]["mass_kg"].as_f64() {
            vars.insert("mass_kg".into(), m);
        }
        let vol: f64 = v["occurrences"]
            .as_array()
            .into_iter()
            .flatten()
            .flat_map(|o| o["bodies"].as_array().into_iter().flatten())
            .filter_map(|b| b["volume_mm3"].as_f64())
            .sum();
        vars.insert("volume_mm3".into(), vol);
    }
    // `document.inspect` names the bodies only; their boxes come from measuring them.
    if let Ok(v) = run(app, "inspect.measure", json!({})) {
        let bodies = v["bodies"].as_array().cloned().unwrap_or_default();
        vars.insert("bodies".into(), bodies.len() as f64);
        let (mut lo, mut hi) = ([f64::MAX; 3], [f64::MIN; 3]);
        for b in &bodies {
            if let (Some(a), Some(c)) = (b["bbox"]["min"].as_array(), b["bbox"]["max"].as_array()) {
                for k in 0..3 {
                    lo[k] = lo[k].min(a.get(k).and_then(Value::as_f64).unwrap_or(f64::MAX));
                    hi[k] = hi[k].max(c.get(k).and_then(Value::as_f64).unwrap_or(f64::MIN));
                }
            }
        }
        if lo[0] < hi[0] {
            for (k, n) in ["size_x", "size_y", "size_z"].iter().enumerate() {
                vars.insert((*n).into(), hi[k] - lo[k]);
            }
        }
    }
    vars
}

fn knowledge(app: &mut SolveApp, ui: &mut egui::Ui) {
    if st(app).params.is_empty() && st(app).templates.is_empty() {
        refresh_params(app);
    }
    let mut sub = st(app).knowledge_tab;
    ui.push_id("mech-systems-ktabs", |ui| {
        ui_kit::segmented(ui, &mut sub, &["Parameters", "Checks", "Reactions", "Design table", "Templates"], Default::default())
    });
    st(app).knowledge_tab = sub;
    match sub {
        0 => {
            match buttons(ui, &[("Add", "add"), ("Change", "change"), ("Refresh", "refresh")], Some("add")) {
                Some("refresh") => refresh_params(app),
                Some(op) => {
                    let s = st(app);
                    let (name, expr, unit) = (s.p_name.trim().to_owned(), s.p_expr.trim().to_owned(), s.p_unit.trim().to_owned());
                    if name.is_empty() || expr.is_empty() {
                        say(app, "Give the parameter a name and an expression (a number with a unit, or a formula of other parameters).", true);
                    } else {
                        let mut p = json!({"name": name, "expression": expr});
                        if !unit.is_empty() {
                            p["unit"] = json!(unit);
                        }
                        match run(app, if op == "add" { "parameters.add" } else { "parameters.change" }, p) {
                            Ok(_) => {
                                say(app, format!("{name} = {expr}"), false);
                                refresh_params(app);
                            }
                            Err(e) => say(app, e, true),
                        }
                    }
                }
                None => {}
            }
            let s = st(app);
            text_field(ui, "Name", &mut s.p_name, "wall_t");
            text_field(ui, "Expression", &mut s.p_expr, "2.5 mm, or a formula: length / 20");
            text_field(ui, "Unit", &mut s.p_unit, "mm");
            let rows: Vec<Vec<String>> = s.params.iter().map(|r| r.to_vec()).collect();
            if let Some(i) = table(ui, "mech-sys-params", &["Name", "Formula", "Value", "Comment"], &rows, None, "No user parameters yet.") {
                let p = s.params[i].clone();
                s.p_name = p[0].clone();
                s.p_expr = p[1].clone();
            }
            note(ui, "A formula ties a parameter to others (rib_t = wall_t * 0.6); features and dimensions that use it follow.");
        }
        1 => {
            match buttons(ui, &[("Run checks", "run"), ("Add check", "add"), ("Delete", "del")], Some("run")) {
                Some("add") => {
                    let s = st(app);
                    let (n, e) = (s.c_name.trim().to_owned(), s.c_expr.trim().to_owned());
                    if e.is_empty() {
                        say(app, "Write the condition, such as wall_t >= 2 or mass_kg < 1.2.", true);
                    } else {
                        s.checks.push((if n.is_empty() { format!("Check {}", s.checks.len() + 1) } else { n }, e));
                        s.c_name.clear();
                        s.c_expr.clear();
                        save(app);
                    }
                }
                Some("del") => {
                    let s = st(app);
                    if let Some(i) = s.picked_check.take().filter(|i| *i < s.checks.len()) {
                        s.checks.remove(i);
                        save(app);
                    }
                }
                Some("run") => run_checks(app),
                _ => {}
            }
            let s = st(app);
            text_field(ui, "Name", &mut s.c_name, "Minimum wall");
            text_field(ui, "Must hold", &mut s.c_expr, "wall_t >= 2 and mass_kg < 1.2");
            let rows: Vec<Vec<String>> = s.checks.iter().map(|(n, e)| vec![n.clone(), e.clone()]).collect();
            if let Some(i) = table(ui, "mech-sys-checks", &["Check", "Condition"], &rows, s.picked_check, "No checks yet.") {
                s.picked_check = Some(i);
            }
            let rows: Vec<Vec<String>> = s.check_results.iter().map(|r| r.to_vec()).collect();
            if !rows.is_empty() {
                heading(ui, "Report");
                table(ui, "mech-sys-check-results", &["Check", "Result", "Values"], &rows, None, "");
            }
            note(
                ui,
                "Names: any parameter, plus mass_kg, volume_mm3, size_x, size_y, size_z (mm), bodies. Operators: + - * / ^, \
                 < <= > >= == !=, and, or, not; min(), max(), abs(), sqrt().",
            );
        }
        2 => {
            match buttons(ui, &[("Apply reactions", "run"), ("Add reaction", "add"), ("Delete", "del")], Some("run")) {
                Some("add") => {
                    let s = st(app);
                    let (c, p, e) = (s.r_if.trim().to_owned(), s.r_param.trim().to_owned(), s.r_expr.trim().to_owned());
                    if p.is_empty() || e.is_empty() {
                        say(app, "Give the parameter to set and its new value.", true);
                    } else {
                        s.reactions.push((if c.is_empty() { "true".into() } else { c }, p, e));
                        save(app);
                    }
                }
                Some("del") => {
                    let s = st(app);
                    if let Some(i) = s.picked_reaction.take().filter(|i| *i < s.reactions.len()) {
                        s.reactions.remove(i);
                        save(app);
                    }
                }
                Some("run") => apply_reactions(app),
                _ => {}
            }
            let s = st(app);
            text_field(ui, "If", &mut s.r_if, "length > 300");
            text_field(ui, "Set parameter", &mut s.r_param, "rib_count");
            text_field(ui, "To", &mut s.r_expr, "4");
            let rows: Vec<Vec<String>> = s.reactions.iter().map(|(c, p, e)| vec![c.clone(), p.clone(), e.clone()]).collect();
            if let Some(i) = table(ui, "mech-sys-reactions", &["If", "Set", "To"], &rows, s.picked_reaction, "No reactions yet.") {
                s.picked_reaction = Some(i);
            }
            note(ui, "Reactions run in order; the value is sent as an expression, so it can be a formula of other parameters (with units).");
        }
        3 => {
            let s = st(app);
            let names: Vec<String> = s.configs.clone();
            let active = s.config_active.clone();
            let mut picked = None;
            let rows: Vec<Vec<String>> = names.iter().map(|n| vec![if *n == active { "●".into() } else { String::new() }, n.clone()]).collect();
            if let Some(i) = table(ui, "mech-sys-configs", &["", "Row"], &rows, None, "No design table yet: add a row from the current values.") {
                picked = Some(i);
            }
            text_field(ui, "New row", &mut s.t_name, "Long version");
            match buttons(ui, &[("Add row from current values", "add"), ("Columns: all user parameters", "cols"), ("Refresh", "refresh")], None) {
                Some("add") => {
                    let n = st(app).t_name.trim().to_owned();
                    if !n.is_empty() {
                        match run(app, "config.row", json!({"name": n, "reply": "short"})) {
                            Ok(_) => say(app, format!("Row {n} added."), false),
                            Err(e) => say(app, e, true),
                        }
                        refresh_params(app);
                    }
                }
                Some("cols") => {
                    let names: Vec<String> = st(app).params.iter().map(|p| p[0].clone()).collect();
                    for n in &names {
                        let _ = run(app, "config.column", json!({"param": n}));
                    }
                    say(app, format!("{} parameter columns in the design table.", names.len()), false);
                }
                Some(_) => refresh_params(app),
                None => {}
            }
            if let Some(i) = picked
                && let Some(n) = names.get(i)
            {
                match run(app, "config.activate", json!({"row": n})) {
                    Ok(_) => say(app, format!("{n} is active."), false),
                    Err(e) => say(app, e, true),
                }
                refresh_params(app);
            }
            note(ui, "Click a row to make it active. Edit cells in Assemble › Configurations; Checks can be run on every row in turn.");
        }
        _ => templates(app, ui),
    }
}

fn run_checks(app: &mut SolveApp) {
    let vars = variables(app);
    let checks = st(app).checks.clone();
    let mut rows = Vec::new();
    let (mut pass, mut fail) = (0, 0);
    for (name, expr) in checks {
        let used: Vec<String> = idents(&expr).into_iter().filter_map(|n| vars.get(&n).map(|v| format!("{n} = {}", fmt(*v)))).collect();
        let result = match eval(&expr, &vars) {
            Ok(v) if v != 0.0 => {
                pass += 1;
                "pass".to_owned()
            }
            Ok(_) => {
                fail += 1;
                "FAIL".to_owned()
            }
            Err(e) => {
                fail += 1;
                format!("error: {e}")
            }
        };
        rows.push([name, result, used.join(", ")]);
    }
    let s = st(app);
    s.check_results = rows;
    s.status = (format!("{pass} pass, {fail} fail."), fail > 0);
}

fn apply_reactions(app: &mut SolveApp) {
    let reactions = st(app).reactions.clone();
    let mut done = Vec::new();
    for (cond, param, expr) in reactions {
        let vars = variables(app);
        match eval(&cond, &vars) {
            Ok(v) if v != 0.0 => match run(app, "parameters.change", json!({"name": param, "expression": expr})) {
                Ok(_) => done.push(format!("{param} = {expr}")),
                Err(e) => return say(app, format!("{param}: {e}"), true),
            },
            Ok(_) => {}
            Err(e) => return say(app, format!("If {cond}: {e}"), true),
        }
    }
    refresh_params(app);
    say(app, if done.is_empty() { "No reaction's condition held; nothing changed.".into() } else { format!("Set {}.", done.join("; ")) }, false);
}

fn refresh_templates(app: &mut SolveApp) {
    let mut out = Vec::new();
    if let Ok(dir) = std::fs::read_dir(templates_dir()) {
        for e in dir.flatten() {
            let p = e.path();
            if p.extension().and_then(|x| x.to_str()).is_some_and(mstudio_engine::io::is_design_ext) {
                let params = std::fs::read_to_string(p.with_extension("params.txt")).unwrap_or_default();
                out.push((p.file_stem().and_then(|x| x.to_str()).unwrap_or("").to_owned(), p, params.trim().to_owned()));
            }
        }
    }
    out.sort_by(|a, b| a.0.cmp(&b.0));
    st(app).templates = out;
}

fn templates(app: &mut SolveApp, ui: &mut egui::Ui) {
    match buttons(ui, &[("Insert template", "insert"), ("Publish this design", "publish"), ("Refresh", "refresh")], Some("insert")) {
        Some("publish") => publish_template(app),
        Some("insert") => insert_template(app),
        Some(_) => refresh_templates(app),
        None => {}
    }
    let s = st(app);
    let rows: Vec<Vec<String>> = s.templates.iter().map(|(n, _, p)| vec![n.clone(), p.clone()]).collect();
    if let Some(i) = table(
        ui,
        "mech-sys-templates",
        &["Template", "Parameters"],
        &rows,
        s.picked_template,
        "No templates yet: publish a design with user parameters.",
    ) {
        s.picked_template = Some(i);
        s.t_values = s.templates[i].2.clone();
    }
    text_field(ui, "Values", &mut s.t_values, "length=120 mm, width=40 mm");
    note(
        ui,
        "A template is a design whose user parameters drive it (a bracket, a flange, a clamp). Publish saves this design \
         into your templates folder with its parameters; Insert places the picked one here, built with the values above, \
         as a linked component.",
    );
}

fn publish_template(app: &mut SolveApp) {
    let Some(path) = app.session.path.clone() else {
        return say(app, "Save the design first, then publish it.", true);
    };
    if let Err(e) = run(app, "file.save", json!({})) {
        return say(app, e, true);
    }
    refresh_params(app);
    let params: Vec<String> = st(app).params.iter().map(|p| format!("{}={}", p[0], p[1])).collect();
    if params.is_empty() {
        return say(app, "This design has no user parameters: add some (Parameters) so a template can be sized.", true);
    }
    let dir = templates_dir();
    let name = design_key(app);
    let dest = dir.join(format!("{name}.mstudio"));
    let r = std::fs::create_dir_all(&dir)
        .and_then(|_| std::fs::copy(&path, &dest).map(|_| ()))
        .and_then(|_| std::fs::write(dest.with_extension("params.txt"), params.join(", ")));
    match r {
        Ok(()) => {
            refresh_templates(app);
            say(app, format!("Published as template {name} ({} parameters).", params.len()), false);
        }
        Err(e) => say(app, e.to_string(), true),
    }
}

fn insert_template(app: &mut SolveApp) {
    let s = &app.mechatronics.ui.systems;
    let Some((name, path, _)) = s.picked_template.and_then(|i| s.templates.get(i)).cloned() else {
        return say(app, "Pick a template first.", true);
    };
    let mut values = serde_json::Map::new();
    for part in s.t_values.split(',') {
        if let Some((k, v)) = part.split_once('=')
            && !k.trim().is_empty()
        {
            values.insert(k.trim().to_owned(), json!(v.trim()));
        }
    }
    match run(app, "component.insert_design", json!({"path": path.display().to_string(), "parameters": values, "name": name})) {
        Ok(_) => say(app, format!("{name} inserted with its values; move it into place or add joints."), false),
        Err(e) => say(app, e, true),
    }
}

// ------------------------------------------------------------------------------------------ expressions

#[derive(Clone, Debug, PartialEq)]
enum Tok {
    Num(f64),
    Id(String),
    Op(String),
}

fn lex(s: &str) -> Result<Vec<Tok>, String> {
    let c: Vec<char> = s.chars().collect();
    let mut i = 0;
    let mut out = Vec::new();
    while i < c.len() {
        let ch = c[i];
        if ch.is_whitespace() {
            i += 1;
        } else if ch.is_ascii_digit() || (ch == '.' && c.get(i + 1).is_some_and(char::is_ascii_digit)) {
            let start = i;
            while i < c.len()
                && (c[i].is_ascii_digit()
                    || c[i] == '.'
                    || ((c[i] == 'e' || c[i] == 'E') && c.get(i + 1).is_some_and(|n| n.is_ascii_digit() || *n == '-')))
            {
                if (c[i] == 'e' || c[i] == 'E') && c.get(i + 1) == Some(&'-') {
                    i += 1;
                }
                i += 1;
            }
            let t: String = c[start..i].iter().collect();
            out.push(Tok::Num(t.parse().map_err(|_| format!("bad number {t}"))?));
        } else if ch.is_alphabetic() || ch == '_' {
            let start = i;
            while i < c.len() && (c[i].is_alphanumeric() || c[i] == '_' || c[i] == '.') {
                i += 1;
            }
            out.push(Tok::Id(c[start..i].iter().collect()));
        } else {
            let two: String = c[i..(i + 2).min(c.len())].iter().collect();
            if ["<=", ">=", "==", "!=", "&&", "||"].contains(&two.as_str()) {
                out.push(Tok::Op(two));
                i += 2;
            } else if "+-*/^()<>,!".contains(ch) {
                out.push(Tok::Op(ch.to_string()));
                i += 1;
            } else {
                return Err(format!("unexpected '{ch}'"));
            }
        }
    }
    Ok(out)
}

fn idents(s: &str) -> Vec<String> {
    lex(s).unwrap_or_default().into_iter().filter_map(|t| if let Tok::Id(n) = t { Some(n) } else { None }).collect()
}

struct Parser<'a> {
    t: Vec<Tok>,
    i: usize,
    vars: &'a BTreeMap<String, f64>,
}

impl Parser<'_> {
    fn peek_op(&self, op: &str) -> bool {
        matches!(self.t.get(self.i), Some(Tok::Op(o)) if o == op) || matches!(self.t.get(self.i), Some(Tok::Id(o)) if o == op)
    }
    fn eat(&mut self, op: &str) -> bool {
        let hit = self.peek_op(op);
        if hit {
            self.i += 1;
        }
        hit
    }
    fn or(&mut self) -> Result<f64, String> {
        let mut v = self.and()?;
        while self.eat("or") || self.eat("||") {
            let r = self.and()?;
            v = f64::from(v != 0.0 || r != 0.0);
        }
        Ok(v)
    }
    fn and(&mut self) -> Result<f64, String> {
        let mut v = self.not()?;
        while self.eat("and") || self.eat("&&") {
            let r = self.not()?;
            v = f64::from(v != 0.0 && r != 0.0);
        }
        Ok(v)
    }
    fn not(&mut self) -> Result<f64, String> {
        if self.eat("not") || self.eat("!") {
            return Ok(f64::from(self.not()? == 0.0));
        }
        self.cmp()
    }
    fn cmp(&mut self) -> Result<f64, String> {
        let a = self.add()?;
        for op in ["<=", ">=", "==", "!=", "<", ">"] {
            if self.eat(op) {
                let b = self.add()?;
                let tol = 1e-9 * (a.abs() + b.abs()).max(1.0);
                return Ok(f64::from(match op {
                    "<=" => a <= b + tol,
                    ">=" => a + tol >= b,
                    "==" => (a - b).abs() <= tol,
                    "!=" => (a - b).abs() > tol,
                    "<" => a < b,
                    _ => a > b,
                }));
            }
        }
        Ok(a)
    }
    fn add(&mut self) -> Result<f64, String> {
        let mut v = self.mul()?;
        loop {
            if self.eat("+") {
                v += self.mul()?;
            } else if self.eat("-") {
                v -= self.mul()?;
            } else {
                return Ok(v);
            }
        }
    }
    fn mul(&mut self) -> Result<f64, String> {
        let mut v = self.pow()?;
        loop {
            if self.eat("*") {
                v *= self.pow()?;
            } else if self.eat("/") {
                v /= self.pow()?;
            } else {
                return Ok(v);
            }
        }
    }
    fn pow(&mut self) -> Result<f64, String> {
        let b = self.unary()?;
        if self.eat("^") { Ok(b.powf(self.pow()?)) } else { Ok(b) }
    }
    fn unary(&mut self) -> Result<f64, String> {
        if self.eat("-") {
            return Ok(-self.unary()?);
        }
        if self.eat("+") {
            return self.unary();
        }
        self.atom()
    }
    fn atom(&mut self) -> Result<f64, String> {
        match self.t.get(self.i).cloned() {
            Some(Tok::Num(n)) => {
                self.i += 1;
                // A unit after a number is read as the unit parameters use (mm, deg, kg …): skip it.
                if let Some(Tok::Id(u)) = self.t.get(self.i)
                    && ["mm", "deg", "kg", "g", "N", "MPa", "s"].contains(&u.as_str())
                {
                    self.i += 1;
                }
                Ok(n)
            }
            Some(Tok::Id(name)) => {
                self.i += 1;
                if self.eat("(") {
                    let mut args = vec![self.or()?];
                    while self.eat(",") {
                        args.push(self.or()?);
                    }
                    if !self.eat(")") {
                        return Err("missing )".into());
                    }
                    return match name.as_str() {
                        "min" => Ok(args.iter().copied().fold(f64::MAX, f64::min)),
                        "max" => Ok(args.iter().copied().fold(f64::MIN, f64::max)),
                        "abs" => Ok(args[0].abs()),
                        "sqrt" => Ok(args[0].sqrt()),
                        _ => Err(format!("unknown function {name}")),
                    };
                }
                match name.as_str() {
                    "true" => Ok(1.0),
                    "false" => Ok(0.0),
                    "pi" => Ok(std::f64::consts::PI),
                    _ => self.vars.get(&name).copied().ok_or_else(|| format!("no value named {name}")),
                }
            }
            Some(Tok::Op(o)) if o == "(" => {
                self.i += 1;
                let v = self.or()?;
                if !self.eat(")") {
                    return Err("missing )".into());
                }
                Ok(v)
            }
            other => Err(format!("unexpected {other:?}")),
        }
    }
}

fn eval(expr: &str, vars: &BTreeMap<String, f64>) -> Result<f64, String> {
    let mut p = Parser { t: lex(expr)?, i: 0, vars };
    let v = p.or()?;
    if p.i != p.t.len() {
        return Err("extra text at the end".into());
    }
    Ok(v)
}

fn fmt(v: f64) -> String {
    if v.abs() >= 1000.0 || v == v.trunc() { format!("{v:.0}") } else { format!("{v:.3}") }
}

// ------------------------------------------------------------------------------------------ tubing

fn sub(a: [f64; 3], b: [f64; 3]) -> [f64; 3] {
    [a[0] - b[0], a[1] - b[1], a[2] - b[2]]
}
fn dot(a: [f64; 3], b: [f64; 3]) -> f64 {
    a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}
fn cross(a: [f64; 3], b: [f64; 3]) -> [f64; 3] {
    [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
}
fn norm(a: [f64; 3]) -> f64 {
    dot(a, a).sqrt()
}
fn unit(a: [f64; 3]) -> [f64; 3] {
    let n = norm(a).max(1e-12);
    [a[0] / n, a[1] / n, a[2] / n]
}

/// A bend table (LRA) of a centreline through `pts` with bend radius `r` at every corner:
/// for each bend the straight before it, the rotation of its plane from the last bend's and its
/// angle; then the last straight. Returns (rows, developed length, number of bends, warnings).
fn bend_table(pts: &[[f64; 3]], r: &[f64]) -> (Vec<[String; 5]>, f64, usize, Vec<String>) {
    let mut rows = Vec::new();
    let mut warn = Vec::new();
    if pts.len() < 2 {
        return (rows, 0.0, 0, warn);
    }
    let dirs: Vec<[f64; 3]> = pts.windows(2).map(|w| unit(sub(w[1], w[0]))).collect();
    let lens: Vec<f64> = pts.windows(2).map(|w| norm(sub(w[1], w[0]))).collect();
    let n = pts.len();
    let mut angle = vec![0.0; n];
    let mut tangent = vec![0.0; n];
    for i in 1..n - 1 {
        let a = dot(dirs[i - 1], dirs[i]).clamp(-1.0, 1.0).acos();
        angle[i] = a;
        tangent[i] = r[i] * (a / 2.0).tan();
    }
    let mut developed = 0.0;
    let mut prev_normal: Option<[f64; 3]> = None;
    let mut bends = 0;
    for i in 0..n - 1 {
        let straight = lens[i] - tangent[i] - tangent[i + 1];
        if straight < -1e-6 {
            warn.push(format!("span {} is too short for its bends ({straight:.1} mm): open the radius or move a point", i + 1));
        }
        developed += straight.max(0.0);
        if i + 1 < n - 1 && angle[i + 1] > 1e-4 {
            bends += 1;
            let normal = unit(cross(dirs[i], dirs[i + 1]));
            let rot = match prev_normal {
                None => 0.0,
                Some(pn) => {
                    let c = dot(pn, normal).clamp(-1.0, 1.0);
                    let s = dot(cross(pn, normal), dirs[i]);
                    s.atan2(c).to_degrees()
                }
            };
            prev_normal = Some(normal);
            let arc = r[i + 1] * angle[i + 1];
            developed += arc;
            rows.push([
                format!("{bends}"),
                format!("{:.1}", straight.max(0.0)),
                format!("{rot:.1}"),
                format!("{:.1}", angle[i + 1].to_degrees()),
                format!("R{:.1}, arc {arc:.1}", r[i + 1]),
            ]);
        } else if i == n - 2 {
            rows.push(["end".into(), format!("{:.1}", straight.max(0.0)), String::new(), String::new(), String::new()]);
        }
    }
    (rows, developed, bends, warn)
}

fn route_points(app: &mut SolveApp, name: &str) -> Option<(Vec<[f64; 3]>, Vec<f64>, f64)> {
    let v = run(app, "route.list", json!({})).ok()?;
    let route = v["routes"].as_array()?.iter().find(|r| r["name"].as_str() == Some(name))?.clone();
    let mut pts = Vec::new();
    let mut radii = Vec::new();
    for a in route["anchors"].as_array()? {
        let at = a["at"].as_array()?;
        pts.push([at.first()?.as_f64()?, at.get(1)?.as_f64()?, at.get(2)?.as_f64()?]);
        radii.push(a["radius"].as_f64().unwrap_or(0.0));
    }
    Some((pts, radii, route["od"].as_f64().unwrap_or(0.0)))
}

fn tubing(app: &mut SolveApp, ui: &mut egui::Ui) {
    let action = buttons(
        ui,
        &[("Route line", "route"), ("Analyse line", "analyse"), ("Export bend table", "export"), ("Delete line", "delete")],
        Some("route"),
    );
    {
        let s = st(app);
        text_field(ui, "Line name", &mut s.line_name, "HYD-01");
        let tubes: Vec<&str> = TUBES.iter().map(|t| t.0).collect();
        dropdown(ui, "Size", "mech-sys-tube", &mut s.tube, &tubes);
        let mats: Vec<&str> = TUBE_MATERIALS.iter().map(|t| t.0).collect();
        dropdown(ui, "Material", "mech-sys-tube-mat", &mut s.tube_material, &mats);
        text_field(ui, "Bend radius (× OD)", &mut s.bend_factor, "3");
        let fluids: Vec<&str> = FLUIDS.iter().map(|t| t.0).collect();
        dropdown(ui, "Fluid", "mech-sys-fluid", &mut s.fluid, &fluids);
        text_field(ui, "Flow (L/min)", &mut s.flow, "10");
        text_field(ui, "Pressure (bar)", &mut s.pressure, "10");
    }
    match action {
        Some("route") => route_line(app),
        Some("analyse") => analyse_line(app),
        Some("export") => export_bends(app),
        Some("delete") => {
            let s = &app.mechatronics.ui.systems;
            if let Some(name) = s.picked_line.and_then(|i| s.lines.get(i)).cloned() {
                let _ = run(app, "route.delete", json!({"route": name}));
                let s = st(app);
                s.lines.retain(|l| *l != name);
                s.picked_line = None;
                s.bends.clear();
                s.line_report.clear();
                save(app);
            }
        }
        _ => {}
    }
    heading(ui, "Lines");
    let s = st(app);
    let rows: Vec<Vec<String>> = s.lines.iter().map(|l| vec![l.clone()]).collect();
    if let Some(i) = table(ui, "mech-sys-lines", &["Line"], &rows, s.picked_line, "No lines yet.") {
        s.picked_line = Some(i);
        analyse_line(app);
    }
    let s = &app.mechatronics.ui.systems;
    if !s.line_report.is_empty() {
        heading(ui, "Line");
        kv_table(ui, "mech-sys-line-report", &s.line_report.clone());
        heading(ui, "Bend table (LRA)");
        let rows: Vec<Vec<String>> = s.bends.iter().map(|r| r.to_vec()).collect();
        table(ui, "mech-sys-bends", &["Bend", "Straight before (L) mm", "Rotation (R) °", "Angle (A) °", "Bend"], &rows, None, "");
    }
    note(
        ui,
        "Route line: select the start face, Ctrl-click points or faces the line passes, end on the last face, then Route line. \
         Corners get the spec's bend radius.",
    );
}

fn route_line(app: &mut SolveApp) {
    let sel = run(app, "selection.get", json!({})).unwrap_or(Value::Null);
    let picks: Vec<Value> = sel["items"].as_array().into_iter().flatten().filter(|i| i.get("point").is_some()).cloned().collect();
    if picks.len() < 2 {
        return say(app, "Select at least two points or faces for the line (start, any via points, end).", true);
    }
    let s = &app.mechatronics.ui.systems;
    let (_, od, _) = TUBES[s.tube.min(TUBES.len() - 1)];
    let r = od * num(&s.bend_factor, 3.0);
    let name = if s.line_name.trim().is_empty() { format!("Line {}", s.lines.len() + 1) } else { s.line_name.trim().to_owned() };
    let paths: Vec<Value> = picks.iter().map(|p| p.get("occurrence_path").cloned().unwrap_or(Value::Null)).collect();
    let common = paths.first().cloned().unwrap_or(Value::Null);
    let anchors: Vec<Value> = picks
        .iter()
        .enumerate()
        .map(|(k, p)| {
            let occ = if paths[k].is_null() { common.clone() } else { paths[k].clone() };
            let mut a = json!({"point": p["point"]});
            if !occ.is_null() {
                a["occurrence"] = occ;
            } else if let Some(b) = p["body"].as_str() {
                a["occurrence"] = json!(b);
            }
            if k > 0 && k + 1 < picks.len() {
                a["radius"] = json!(r);
                a["round"] = json!(true);
            }
            a
        })
        .collect();
    let _ = run(app, "route.delete", json!({"route": name}));
    match run(app, "route.create", json!({"anchors": anchors, "name": name, "od": od})) {
        Ok(_) => {
            let s = st(app);
            if !s.lines.contains(&name) {
                s.lines.push(name.clone());
            }
            s.picked_line = s.lines.iter().position(|l| *l == name);
            s.line_name.clear();
            save(app);
            analyse_line(app);
        }
        Err(e) => say(app, e, true),
    }
}

fn analyse_line(app: &mut SolveApp) {
    let s = &app.mechatronics.ui.systems;
    let Some(name) = s.picked_line.and_then(|i| s.lines.get(i)).cloned() else {
        return say(app, "Pick a line.", true);
    };
    let (tube_name, od0, wall) = TUBES[s.tube.min(TUBES.len() - 1)];
    let (mat, allow, rho_t) = TUBE_MATERIALS[s.tube_material.min(TUBE_MATERIALS.len() - 1)];
    let (fluid, rho, mu) = FLUIDS[s.fluid.min(FLUIDS.len() - 1)];
    let factor = num(&s.bend_factor, 3.0);
    let (flow, p_bar) = (num(&s.flow, 10.0), num(&s.pressure, 10.0));
    let Some((pts, mut radii, od_route)) = route_points(app, &name) else {
        return say(app, format!("{name} is not in the model any more (or an anchor broke)."), true);
    };
    let od = if od_route > 0.0 { od_route } else { od0 };
    for r in radii.iter_mut() {
        if *r <= 0.0 {
            *r = od * factor;
        }
    }
    let (rows, length, bends, warn) = bend_table(&pts, &radii);
    let id = (od - 2.0 * wall).max(0.1);
    let area_m2 = std::f64::consts::PI * (id / 1000.0).powi(2) / 4.0;
    let metal_mm2 = std::f64::consts::PI * (od * od - id * id) / 4.0;
    let mass_kg = metal_mm2 * length * rho_t / 1.0e6;
    let volume_l = area_m2 * length / 1000.0 * 1000.0;
    let working_bar = 2.0 * allow * wall / od * 10.0;
    let v = flow / 60000.0 / area_m2;
    let re = rho * v * id / 1000.0 / mu;
    let f = if re < 2300.0 {
        64.0 / re.max(1.0)
    } else {
        let e = 1.5e-6 / (id / 1000.0);
        0.25 / ((e / 3.7 + 5.74 / re.powf(0.9)).log10()).powi(2)
    };
    let k_bends = bends as f64 * if factor >= 3.0 { 0.2 } else { 0.35 };
    let dp_bar = (f * (length / id) + k_bends) * rho * v * v / 2.0 / 1.0e5;
    let min_r = radii[1..radii.len().saturating_sub(1)].iter().copied().fold(f64::MAX, f64::min);
    let mut report = vec![
        ("Line".into(), format!("{name}: {tube_name}, {mat}")),
        ("Developed (cut) length".into(), format!("{length:.1} mm, {bends} bends")),
        ("Tube mass".into(), format!("{:.3} kg", mass_kg)),
        ("Fluid in the line".into(), format!("{:.3} L of {fluid}", volume_l)),
        (
            "Working pressure (Barlow, allowable stress)".into(),
            format!("{working_bar:.0} bar against {p_bar:.0} bar asked: {}", if working_bar >= p_bar { "OK" } else { "TOO LOW" }),
        ),
        ("Velocity".into(), format!("{v:.2} m/s (Reynolds {re:.0}, {})", if re < 2300.0 { "laminar" } else { "turbulent" })),
        ("Pressure drop".into(), format!("{dp_bar:.3} bar at {flow} L/min")),
    ];
    if min_r < f64::MAX {
        report.push(("Tightest bend".into(), format!("R{min_r:.1} ({:.1} × OD; under 1.5 × OD needs a mandrel)", min_r / od)));
    }
    if v > 5.0 && rho > 500.0 {
        report.push(("Note".into(), "Liquid above 5 m/s: noisy and erosive; go up a size for a pressure line, more for a return line.".into()));
    }
    for w in &warn {
        report.push(("Warning".into(), w.clone()));
    }
    let s = st(app);
    s.bends = rows;
    s.line_report = report;
    s.status = (format!("{name}: {length:.0} mm, {bends} bends."), !warn.is_empty() || working_bar < p_bar);
}

fn export_bends(app: &mut SolveApp) {
    let s = &app.mechatronics.ui.systems;
    let Some(name) = s.picked_line.and_then(|i| s.lines.get(i)).cloned() else {
        return say(app, "Pick a line.", true);
    };
    let mut csv = String::from("bend,straight_before_mm,rotation_deg,angle_deg,radius\n");
    for r in &s.bends {
        csv.push_str(&format!("{},{},{},{},\"{}\"\n", r[0], r[1], r[2], r[3], r[4]));
    }
    csv.push('\n');
    for (k, v) in &s.line_report {
        csv.push_str(&format!("\"{k}\",\"{v}\"\n"));
    }
    let dir = systems_dir(app).join("tubing");
    let file: String = name.chars().map(|c| if c.is_alphanumeric() || c == '-' || c == '_' { c } else { '_' }).collect();
    let path = dir.join(format!("{file}-bends.csv"));
    match std::fs::create_dir_all(&dir).and_then(|_| std::fs::write(&path, csv)) {
        Ok(()) => say(app, format!("Bend table saved to {}", path.display()), false),
        Err(e) => say(app, e.to_string(), true),
    }
}

// ------------------------------------------------------------------------------------------ composites

type M3 = [[f64; 3]; 3];

fn q_bar(m: &PlyMat, theta_deg: f64) -> M3 {
    let nu21 = m.nu12 * m.e2 / m.e1;
    let d = 1.0 - m.nu12 * nu21;
    let (q11, q22, q12, q66) = (m.e1 / d, m.e2 / d, m.nu12 * m.e2 / d, m.g12);
    let t = theta_deg.to_radians();
    let (c, s) = (t.cos(), t.sin());
    let (c2, s2) = (c * c, s * s);
    let b11 = q11 * c2 * c2 + 2.0 * (q12 + 2.0 * q66) * c2 * s2 + q22 * s2 * s2;
    let b22 = q11 * s2 * s2 + 2.0 * (q12 + 2.0 * q66) * c2 * s2 + q22 * c2 * c2;
    let b12 = (q11 + q22 - 4.0 * q66) * c2 * s2 + q12 * (c2 * c2 + s2 * s2);
    let b66 = (q11 + q22 - 2.0 * q12 - 2.0 * q66) * c2 * s2 + q66 * (c2 * c2 + s2 * s2);
    let b16 = (q11 - q12 - 2.0 * q66) * c2 * c * s - (q22 - q12 - 2.0 * q66) * c * s2 * s;
    let b26 = (q11 - q12 - 2.0 * q66) * c * s2 * s - (q22 - q12 - 2.0 * q66) * c2 * c * s;
    [[b11, b12, b16], [b12, b22, b26], [b16, b26, b66]]
}

fn invert(mut a: Vec<Vec<f64>>) -> Option<Vec<Vec<f64>>> {
    let n = a.len();
    let mut inv: Vec<Vec<f64>> = (0..n).map(|i| (0..n).map(|j| f64::from(i == j)).collect()).collect();
    for c in 0..n {
        let p = (c..n).max_by(|x, y| a[*x][c].abs().total_cmp(&a[*y][c].abs()))?;
        if a[p][c].abs() < 1e-14 {
            return None;
        }
        a.swap(c, p);
        inv.swap(c, p);
        let d = a[c][c];
        for j in 0..n {
            a[c][j] /= d;
            inv[c][j] /= d;
        }
        for r in 0..n {
            if r != c {
                let f = a[r][c];
                for j in 0..n {
                    a[r][j] -= f * a[c][j];
                    inv[r][j] -= f * inv[c][j];
                }
            }
        }
    }
    Some(inv)
}

/// Classical laminate theory of `plies` (material index, angle) under in-plane loads N (N/mm):
/// laminate rows, and per ply (ply, material and angle, Tsai–Wu index, reserve factor).
fn laminate(plies: &[(usize, f64)], n: [f64; 3]) -> (Vec<(String, String)>, Vec<[String; 4]>) {
    let h: f64 = plies.iter().map(|(m, _)| PLY_MATERIALS[*m].t).sum();
    let mut a = [[0.0; 3]; 3];
    let mut b = [[0.0; 3]; 3];
    let mut d = [[0.0; 3]; 3];
    let mut z = -h / 2.0;
    let mut zs = Vec::new();
    for (m, ang) in plies {
        let q = q_bar(&PLY_MATERIALS[*m], *ang);
        let (z0, z1) = (z, z + PLY_MATERIALS[*m].t);
        for i in 0..3 {
            for j in 0..3 {
                a[i][j] += q[i][j] * (z1 - z0);
                b[i][j] += q[i][j] * (z1 * z1 - z0 * z0) / 2.0;
                d[i][j] += q[i][j] * (z1 * z1 * z1 - z0 * z0 * z0) / 3.0;
            }
        }
        zs.push((z0 + z1) / 2.0);
        z = z1;
    }
    let mut rows = Vec::new();
    let areal: f64 = plies.iter().map(|(m, _)| PLY_MATERIALS[*m].t * PLY_MATERIALS[*m].rho * 1000.0).sum();
    rows.push(("Plies, thickness".into(), format!("{}, {h:.3} mm", plies.len())));
    rows.push(("Areal mass".into(), format!("{areal:.0} g/m²")));
    let Some(ai) = invert(a.iter().map(|r| r.to_vec()).collect()) else {
        return (rows, Vec::new());
    };
    rows.push(("Ex, Ey (membrane)".into(), format!("{:.0} MPa, {:.0} MPa", 1.0 / (h * ai[0][0]), 1.0 / (h * ai[1][1]))));
    rows.push(("Gxy, νxy".into(), format!("{:.0} MPa, {:.3}", 1.0 / (h * ai[2][2]), -ai[0][1] / ai[0][0])));
    rows.push(("D11, D22, D66 (bending)".into(), format!("{:.0}, {:.0}, {:.0} N·mm", d[0][0], d[1][1], d[2][2])));
    let bmax = b.iter().flatten().fold(0.0_f64, |m, x| m.max(x.abs()));
    let amax = a.iter().flatten().fold(0.0_f64, |m, x| m.max(x.abs()));
    rows.push((
        "Symmetric (B = 0)".into(),
        if bmax <= 1e-6 * amax * h { "yes".into() } else { "no: it will warp on curing and couple bending with stretch".into() },
    ));
    rows.push((
        "Balanced (A16 = A26 = 0)".into(),
        if a[0][2].abs() <= 1e-6 * amax && a[1][2].abs() <= 1e-6 * amax { "yes".into() } else { "no: stretching it shears it".into() },
    ));
    // Full ABD inverse: mid-plane strains and curvatures under N (no moments).
    let mut abd = vec![vec![0.0; 6]; 6];
    for i in 0..3 {
        for j in 0..3 {
            abd[i][j] = a[i][j];
            abd[i][j + 3] = b[i][j];
            abd[i + 3][j] = b[i][j];
            abd[i + 3][j + 3] = d[i][j];
        }
    }
    let mut plies_out = Vec::new();
    if let Some(inv) = invert(abd) {
        let load = [n[0], n[1], n[2], 0.0, 0.0, 0.0];
        let ek: Vec<f64> = (0..6).map(|i| (0..6).map(|j| inv[i][j] * load[j]).sum()).collect();
        let mut worst = f64::MAX;
        for (k, ((m, ang), zm)) in plies.iter().zip(zs).enumerate() {
            let mat = &PLY_MATERIALS[*m];
            let e = [ek[0] + zm * ek[3], ek[1] + zm * ek[4], ek[2] + zm * ek[5]];
            let q = q_bar(mat, *ang);
            let sg: Vec<f64> = (0..3).map(|i| (0..3).map(|j| q[i][j] * e[j]).sum()).collect();
            let t = ang.to_radians();
            let (c, s) = (t.cos(), t.sin());
            let s1 = c * c * sg[0] + s * s * sg[1] + 2.0 * c * s * sg[2];
            let s2 = s * s * sg[0] + c * c * sg[1] - 2.0 * c * s * sg[2];
            let t12 = -c * s * sg[0] + c * s * sg[1] + (c * c - s * s) * sg[2];
            let (f1, f2) = (1.0 / mat.xt - 1.0 / mat.xc, 1.0 / mat.yt - 1.0 / mat.yc);
            let (f11, f22, f66) = (1.0 / (mat.xt * mat.xc), 1.0 / (mat.yt * mat.yc), 1.0 / (mat.s * mat.s));
            let f12 = -0.5 * (f11 * f22).sqrt();
            let qa = f11 * s1 * s1 + f22 * s2 * s2 + f66 * t12 * t12 + 2.0 * f12 * s1 * s2;
            let qb = f1 * s1 + f2 * s2;
            let r = if qa > 1e-18 {
                (-qb + (qb * qb + 4.0 * qa).sqrt()) / (2.0 * qa)
            } else if qb > 1e-18 {
                1.0 / qb
            } else {
                f64::INFINITY
            };
            worst = worst.min(r);
            plies_out.push([
                format!("{}", k + 1),
                format!("{} at {ang:.0}°", mat.name),
                if r.is_finite() { format!("{:.3}", 1.0 / r) } else { "0".into() },
                if r.is_finite() { format!("{r:.2}") } else { "∞".into() },
            ]);
        }
        if n.iter().any(|x| *x != 0.0) && worst.is_finite() {
            rows.push((
                "First-ply failure (Tsai–Wu)".into(),
                format!(
                    "reserve factor {worst:.2}: {}",
                    if worst >= 1.5 {
                        "OK with a 1.5 margin"
                    } else if worst >= 1.0 {
                        "holds, but under a 1.5 margin"
                    } else {
                        "FAILS"
                    }
                ),
            ));
        }
    }
    (rows, plies_out)
}

fn composites(app: &mut SolveApp, ui: &mut egui::Ui) {
    let action = buttons(
        ui,
        &[
            ("Add ply", "add"),
            ("Delete ply", "del"),
            ("Mirror (make symmetric)", "mirror"),
            ("[0/45/−45/90]s", "qi"),
            ("[0/90]2s", "cross"),
            ("[±45]2s", "shear"),
            ("Clear", "clear"),
        ],
        Some("add"),
    );
    {
        let s = st(app);
        let mats: Vec<&str> = PLY_MATERIALS.iter().map(|m| m.name).collect();
        dropdown(ui, "Material", "mech-sys-ply-mat", &mut s.ply_material, &mats);
        text_field(ui, "Angle (°)", &mut s.ply_angle, "0");
        let m = s.ply_material.min(PLY_MATERIALS.len() - 1);
        let preset = |angles: &[f64]| -> Vec<(usize, f64)> {
            let mut v: Vec<(usize, f64)> = angles.iter().map(|a| (m, *a)).collect();
            let back: Vec<(usize, f64)> = v.iter().rev().copied().collect();
            v.extend(back);
            v
        };
        match action {
            Some("add") => {
                let a = num(&s.ply_angle, 0.0);
                s.plies.push((m, a));
            }
            Some("del") => {
                if let Some(i) = s.picked_ply.take().filter(|i| *i < s.plies.len()) {
                    s.plies.remove(i);
                }
            }
            Some("mirror") => {
                let back: Vec<(usize, f64)> = s.plies.iter().rev().copied().collect();
                s.plies.extend(back);
            }
            Some("qi") => s.plies = preset(&[0.0, 45.0, -45.0, 90.0]),
            Some("cross") => s.plies = preset(&[0.0, 90.0, 0.0, 90.0]),
            Some("shear") => s.plies = preset(&[45.0, -45.0, 45.0, -45.0]),
            Some("clear") => s.plies.clear(),
            _ => {}
        }
        heading(ui, "Loads (in-plane, per width)");
        text_field(ui, "Nx (N/mm)", &mut s.nx, "100");
        text_field(ui, "Ny (N/mm)", &mut s.ny, "0");
        text_field(ui, "Nxy (N/mm)", &mut s.nxy, "0");
    }
    if action.is_some() {
        save(app);
    }
    let s = st(app);
    let n = [num(&s.nx, 0.0), num(&s.ny, 0.0), num(&s.nxy, 0.0)];
    if s.plies.is_empty() {
        s.laminate.clear();
        s.ply_results.clear();
    } else {
        let (lam, pr) = laminate(&s.plies, n);
        s.laminate = lam;
        s.ply_results = pr;
    }
    heading(ui, "Stack (tool side first)");
    let rows: Vec<Vec<String>> = s
        .plies
        .iter()
        .enumerate()
        .map(|(k, (m, a))| {
            let r = s.ply_results.get(k);
            vec![
                format!("{}", k + 1),
                PLY_MATERIALS[*m].name.to_owned(),
                format!("{a:.0}°"),
                format!("{:.3}", PLY_MATERIALS[*m].t),
                r.map(|r| r[3].clone()).unwrap_or_default(),
            ]
        })
        .collect();
    if let Some(i) =
        table(ui, "mech-sys-plies", &["Ply", "Material", "Angle", "t mm", "Reserve"], &rows, s.picked_ply, "No plies: add some, or pick a stack.")
    {
        s.picked_ply = Some(i);
    }
    if !s.laminate.is_empty() {
        heading(ui, "Laminate");
        let lam = s.laminate.clone();
        kv_table(ui, "mech-sys-laminate", &lam);
    }
    heading(ui, "Apply to a surface");
    let bodies = st(app).bodies.clone();
    let names: Vec<&str> = bodies.iter().map(String::as_str).collect();
    let mut b = st(app).lam_body;
    dropdown(ui, "Surface body", "mech-sys-lam-body", &mut b, &names);
    st(app).lam_body = b;
    match buttons(ui, &[("Thicken by the laminate", "apply"), ("Export ply book", "book")], None) {
        Some("apply") => apply_laminate(app),
        Some("book") => ply_book(app),
        _ => {}
    }
    note(
        ui,
        "Classical laminate theory with typical cured-ply data. Angles are from the part's 0° direction, the first ply on the \
         tool. Check reserve factors against the knock-downs your process needs (hot/wet, impact, scatter).",
    );
}

fn apply_laminate(app: &mut SolveApp) {
    let s = &app.mechatronics.ui.systems;
    let Some(body) = s.bodies.get(s.lam_body).cloned() else {
        return say(app, "Pick the surface body to lay the laminate on.", true);
    };
    if s.plies.is_empty() {
        return say(app, "Add plies first.", true);
    }
    let h: f64 = s.plies.iter().map(|(m, _)| PLY_MATERIALS[*m].t).sum();
    let rho = s.plies.iter().map(|(m, _)| PLY_MATERIALS[*m].t * PLY_MATERIALS[*m].rho).sum::<f64>() / h;
    let name = format!("Laminate {} plies {h:.2} mm", s.plies.len());
    if let Err(e) = run(app, "surface.thicken", json!({"bodies": [body], "thickness": format!("{h:.4} mm"), "operation": "new"})) {
        return say(app, e, true);
    }
    let _ = run(app, "material.create", json!({"name": name, "density_g_cm3": rho, "color": "#2b2f36"}));
    refresh_bodies(app);
    let newest = st(app).bodies.last().cloned();
    if let Some(nb) = newest {
        let _ = run(app, "material.assign", json!({"bodies": [nb], "material": name}));
    }
    say(app, format!("{body} thickened by {h:.2} mm as a new body in {name} ({rho:.2} g/cm³)."), false);
}

fn ply_book(app: &mut SolveApp) {
    let s = &app.mechatronics.ui.systems;
    let mut csv = String::from("ply,material,angle_deg,thickness_mm,tsai_wu_index,reserve_factor\n");
    for (k, (m, a)) in s.plies.iter().enumerate() {
        let r = s.ply_results.get(k);
        csv.push_str(&format!(
            "{},\"{}\",{a},{},{},{}\n",
            k + 1,
            PLY_MATERIALS[*m].name,
            PLY_MATERIALS[*m].t,
            r.map(|r| r[2].clone()).unwrap_or_default(),
            r.map(|r| r[3].clone()).unwrap_or_default()
        ));
    }
    csv.push('\n');
    for (k, v) in &s.laminate {
        csv.push_str(&format!("\"{k}\",\"{v}\"\n"));
    }
    let dir = systems_dir(app).join("composites");
    let path = dir.join("ply-book.csv");
    match std::fs::create_dir_all(&dir).and_then(|_| std::fs::write(&path, csv)) {
        Ok(()) => say(app, format!("Ply book saved to {}", path.display()), false),
        Err(e) => say(app, e.to_string(), true),
    }
}

// ------------------------------------------------------------------------------------------ DMU

fn dmu(app: &mut SolveApp, ui: &mut egui::Ui) {
    let action = buttons(
        ui,
        &[("Overview", "overview"), ("Clash check", "clash"), ("Clearance check", "clear"), ("Section", "section"), ("Section off", "section_off")],
        Some("clash"),
    );
    {
        let s = st(app);
        text_field(ui, "Clearance wanted (mm)", &mut s.clearance, "1");
        dropdown(ui, "Section plane", "mech-sys-section", &mut s.section_plane, &["XY", "XZ", "YZ"]);
        text_field(ui, "Section at (mm)", &mut s.section_at, "0");
    }
    match action {
        Some("overview") => overview(app),
        Some("clash") => clash(app),
        Some("clear") => clearance(app),
        Some("section") => {
            let s = &app.mechatronics.ui.systems;
            let plane = ["XY", "XZ", "YZ"][s.section_plane.min(2)];
            let at = num(&s.section_at, 0.0);
            match run(app, "inspect.section", json!({"plane": plane, "at": at, "hatch": true})) {
                Ok(_) => say(app, format!("Section on {plane} at {at} mm."), false),
                Err(e) => say(app, e, true),
            }
        }
        Some("section_off") => {
            let _ = run(app, "inspect.section", json!({"clear": true}));
        }
        _ => {}
    }
    let s = &app.mechatronics.ui.systems;
    if !s.dmu.is_empty() {
        heading(ui, "Assembly");
        kv_table(ui, "mech-sys-dmu", &s.dmu.clone());
    }
    heading(ui, "Clashes and near misses");
    let rows: Vec<Vec<String>> = st(app).clashes.iter().map(|r| r.to_vec()).collect();
    table(ui, "mech-sys-clashes", &["A", "B", "Kind", "Amount"], &rows, None, "Run a clash or clearance check.");
    heading(ui, "Through a motion study");
    if st(app).studies.is_empty()
        && let Ok(v) = run(app, "motion.list", json!({}))
    {
        st(app).studies =
            v["studies"].as_array().or_else(|| v.as_array()).into_iter().flatten().filter_map(|x| x["name"].as_str().map(str::to_owned)).collect();
    }
    let studies = st(app).studies.clone();
    let names: Vec<&str> = studies.iter().map(String::as_str).collect();
    let mut k = st(app).study;
    dropdown(ui, "Study", "mech-sys-study", &mut k, &names);
    st(app).study = k;
    if ui_kit::button(ui, "Check the study for clashes", ui_kit::Button::Normal).clicked() {
        if let Some(study) = studies.get(k).cloned() {
            match run(app, "motion.interference", json!({"study": study})) {
                Ok(v) => {
                    let rows: Vec<[String; 4]> = v["collisions"]
                        .as_array()
                        .into_iter()
                        .flatten()
                        .map(|c| {
                            [
                                c["a"].as_str().unwrap_or("").to_owned(),
                                c["b"].as_str().unwrap_or("").to_owned(),
                                format!("steps {}–{}", c["first_step"], c["last_step"]),
                                c["volume_mm3"].as_f64().map(|x| format!("{x:.1} mm³")).unwrap_or_default(),
                            ]
                        })
                        .collect();
                    let clear = v["clear"].as_bool() == Some(true);
                    let n = rows.len();
                    st(app).clashes = rows;
                    say(app, if clear { format!("{study}: clear at every sample.") } else { format!("{study}: {n} pairs collide.") }, !clear);
                }
                Err(e) => say(app, e, true),
            }
        } else {
            say(app, "No motion studies in this design (Motion › study).", true);
        }
    }
    heading(ui, "Where used");
    text_field(ui, "Folder of designs", &mut st(app).where_root, &home().join("Documents").display().to_string());
    if ui_kit::button(ui, "Find where this design is used", ui_kit::Button::Normal).clicked() {
        where_used(app);
    }
    let rows: Vec<Vec<String>> = st(app).where_used.iter().map(|r| r.to_vec()).collect();
    table(ui, "mech-sys-where", &["Level", "Design"], &rows, None, "");
    ui.horizontal_wrapped(|ui| {
        for (label, mode) in [("Isolate: hide others", "hidden"), ("Isolate: see-through", "transparent"), ("Isolate: wireframe", "wireframe")] {
            if ui_kit::button(ui, label, ui_kit::Button::Normal).clicked() {
                let _ = run(app, "view.isolate_others", json!({"show": mode}));
            }
        }
    });
}

fn overview(app: &mut SolveApp) {
    let mut rows = Vec::new();
    if let Ok(v) = run(app, "component.list", json!({"compact": true})) {
        let comps = v["components"].as_array().map(Vec::len).unwrap_or(0);
        let occs = v["occurrences"].as_array().map(Vec::len).unwrap_or(0);
        rows.push(("Components, placements".into(), format!("{comps}, {occs}")));
    }
    if let Ok(v) = run(app, "document.inspect", json!({})) {
        rows.push(("Bodies".into(), format!("{}", v["bodies"].as_array().map(Vec::len).unwrap_or(0))));
    }
    if let Ok(v) = run(app, "assembly.mass_properties", json!({})) {
        if let Some(m) = v["mass"]["mass_kg"].as_f64() {
            rows.push(("Mass".into(), format!("{m:.3} kg")));
        }
        if let Some(c) = v["mass"]["center_of_mass_mm"].as_array() {
            rows.push((
                "Centre of mass".into(),
                c.iter().filter_map(Value::as_f64).map(|x| format!("{x:.1}")).collect::<Vec<_>>().join(", ") + " mm",
            ));
        }
        let groups = v["groups"].as_array().map(Vec::len).unwrap_or(0);
        rows.push(("Rigid groups".into(), format!("{groups}")));
    }
    if let Ok(v) = run(app, "joint.list", json!({"quiet": true})) {
        rows.push(("Joints".into(), format!("{}", v["joints"].as_array().map(Vec::len).unwrap_or(0))));
    }
    st(app).dmu = rows;
}

fn clash(app: &mut SolveApp) {
    match run(app, "inspect.interference", json!({"skip_within": "occurrence", "budget_s": 120})) {
        Ok(v) => {
            let mut rows: Vec<[String; 4]> = v["interferences"]
                .as_array()
                .into_iter()
                .flatten()
                .map(|c| {
                    [
                        c["a"].as_str().unwrap_or("").to_owned(),
                        c["b"].as_str().unwrap_or("").to_owned(),
                        "clash".into(),
                        c["volume_mm3"].as_f64().or_else(|| c["volume"].as_f64()).map(|x| format!("{x:.2} mm³")).unwrap_or_default(),
                    ]
                })
                .collect();
            for t in v["thread_engagements"].as_array().into_iter().flatten() {
                rows.push([t["a"].as_str().unwrap_or("").into(), t["b"].as_str().unwrap_or("").into(), "thread (intended)".into(), String::new()]);
            }
            let unchecked = v["unchecked"].as_array().map(Vec::len).unwrap_or(0);
            let n = v["interferences"].as_array().map(Vec::len).unwrap_or(0);
            st(app).clashes = rows;
            say(
                app,
                format!(
                    "{n} clashes{}.",
                    if unchecked > 0 { format!(", {unchecked} pairs not checked (mesh or open bodies)") } else { String::new() }
                ),
                n > 0,
            );
        }
        Err(e) => say(app, e, true),
    }
}

fn clearance(app: &mut SolveApp) {
    let c = num(&st(app).clearance, 1.0);
    match run(app, "inspect.clearance", json!({"clearance": c, "skip_within": "occurrence"})) {
        Ok(v) => {
            let mut rows: Vec<[String; 4]> = v["overlaps"]
                .as_array()
                .into_iter()
                .flatten()
                .map(|o| {
                    [
                        o["a"].as_str().unwrap_or("").into(),
                        o["b"].as_str().unwrap_or("").into(),
                        "clash".into(),
                        o["volume_mm3"].as_f64().map(|x| format!("{x:.2} mm³")).unwrap_or_default(),
                    ]
                })
                .collect();
            let near = v["near"].as_array().cloned().unwrap_or_default();
            for o in &near {
                let d = o["distance_mm"].as_f64().unwrap_or(0.0);
                rows.push([
                    o["a"].as_str().unwrap_or("").into(),
                    o["b"].as_str().unwrap_or("").into(),
                    if d <= 1e-6 { "contact".into() } else { "too close".into() },
                    format!("{d:.2} mm"),
                ]);
            }
            let n = rows.len();
            st(app).clashes = rows;
            say(
                app,
                if n == 0 { format!("Every pair is at least {c} mm apart.") } else { format!("{n} pairs clash or come closer than {c} mm.") },
                n > 0,
            );
        }
        Err(e) => say(app, e, true),
    }
}

fn where_used(app: &mut SolveApp) {
    let Some(path) = app.session.path.clone() else {
        return say(app, "Save the design first.", true);
    };
    let root = {
        let r = st(app).where_root.trim().to_owned();
        if r.is_empty() { home().join("Documents").display().to_string() } else { r }
    };
    match run(app, "inspect.where_used", json!({"path": path, "root": root})) {
        Ok(v) => {
            let rows: Vec<[String; 2]> = v["parents"]
                .as_array()
                .into_iter()
                .flatten()
                .map(|p| [p["depth"].to_string(), p["path"].as_str().unwrap_or("").to_owned()])
                .collect();
            let n = rows.len();
            st(app).where_used = rows;
            say(app, format!("Used in {n} designs under {root}."), false);
        }
        Err(e) => say(app, e, true),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn expressions() {
        let mut v = BTreeMap::new();
        v.insert("wall_t".to_owned(), 2.5);
        v.insert("mass_kg".to_owned(), 1.1);
        assert_eq!(eval("wall_t >= 2 and mass_kg < 1.2", &v), Ok(1.0));
        assert_eq!(eval("not (wall_t > 3) or false", &v), Ok(1.0));
        assert_eq!(eval("max(1, wall_t * 2) ^ 2", &v), Ok(25.0));
        assert_eq!(eval("2 mm + 3", &v), Ok(5.0));
        assert!(eval("nope > 1", &v).is_err());
    }

    #[test]
    fn checks_know_the_size_of_the_design() {
        let mut h = crate::scenario::Harness::new();
        for (name, corner) in [("Floor", [5.0, 6.0, 7.0]), ("Post", [57.0, 6.0, 10.0])] {
            let size = json!({"length": 10.0, "width": 41.0, "height": 3.0, "corner": corner, "body_name": name, "operation": "new"});
            run(&mut h.app, "solid.box", size).unwrap();
        }
        let v = variables(&mut h.app);
        assert_eq!(v.get("bodies"), Some(&2.0));
        for (name, size) in [("size_x", 62.0), ("size_y", 41.0), ("size_z", 6.0)] {
            assert!(v.get(name).is_some_and(|x| (x - size).abs() < 1e-6), "{name}: {:?}", v.get(name));
        }
        assert_eq!(eval("size_x <= 62.5 and size_z > 5", &v), Ok(1.0));
    }

    #[test]
    fn bends() {
        // An L: 100 along X, then 100 along Y, R10: one 90° bend, developed 2·(100−10) + 10·π/2.
        let (rows, len, n, warn) = bend_table(&[[0.0, 0.0, 0.0], [100.0, 0.0, 0.0], [100.0, 100.0, 0.0]], &[0.0, 10.0, 0.0]);
        assert_eq!(n, 1);
        assert!(warn.is_empty());
        assert!((len - (180.0 + 5.0 * std::f64::consts::PI)).abs() < 1e-6);
        assert_eq!(rows[0][3], "90.0");
        // A Z in two planes: the second bend's plane turns 90°.
        let pts = [[0.0, 0.0, 0.0], [100.0, 0.0, 0.0], [100.0, 100.0, 0.0], [100.0, 100.0, 100.0]];
        let (rows, _, n, _) = bend_table(&pts, &[0.0, 10.0, 10.0, 0.0]);
        assert_eq!(n, 2);
        assert_eq!(rows[1][2].trim_start_matches('-'), "90.0");
    }

    #[test]
    fn laminate_quasi_isotropic() {
        // [0/45/−45/90]s of one UD: symmetric, balanced, Ex = Ey.
        let plies: Vec<(usize, f64)> = [0.0, 45.0, -45.0, 90.0, 90.0, -45.0, 45.0, 0.0].iter().map(|a| (0, *a)).collect();
        let (rows, per) = laminate(&plies, [100.0, 0.0, 0.0]);
        let get = |k: &str| rows.iter().find(|r| r.0 == k).map(|r| r.1.clone()).unwrap_or_default();
        assert_eq!(get("Symmetric (B = 0)"), "yes");
        assert_eq!(get("Balanced (A16 = A26 = 0)"), "yes");
        let ex = get("Ex, Ey (membrane)");
        let parts: Vec<&str> = ex.split(", ").collect();
        assert_eq!(parts[0], parts[1]);
        assert_eq!(per.len(), 8);
    }
}
