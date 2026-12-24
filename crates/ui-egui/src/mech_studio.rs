//! The Studio panel: industrial-design surfacing in the manner of Autodesk Alias, on the app's own
//! curve, surface and inspection commands.
//!
//! * Curves & surfaces: the class-A toolset in one place (CV, fit, blend and 3D curves, conics;
//!   boundary, loft, sweep, patch, blend, extend, match to G1/G2/G3, fair, trim, stitch, SubD forms).
//! * Checks: zebra stripes, highlight (environment) reflection, curvature map, curvature combs,
//!   isoparms, draft, seam continuity, and a class-A report of a body: every edge's achieved
//!   continuity (G0…G3) with the worst gap, angle and curvature jump, the smallest radius, and
//!   control-net findings of its B-spline faces.
//! * Sketch: a concept sketch pad (pencil, marker, line, ellipse, eraser; mirror symmetry,
//!   two-point perspective guides, the model view as an underlay) placed in the model as a canvas.
//! * Review: shots of the view, review pins (markups) and their status, turntable, display
//!   styles, A/B body comparison, and a review sheet (HTML) with the shots and the open points.
use std::path::PathBuf;

use egui::{Color32, Pos2, Rect, Stroke, pos2, vec2};
use serde_json::{Value, json};

use crate::SolveApp;
use crate::ui_kit;

const W: f32 = 1200.0;
const H: f32 = 800.0;

#[derive(Clone, Copy, PartialEq, Eq, Default)]
enum Tool {
    #[default]
    Pencil,
    Marker,
    Line,
    Ellipse,
    Eraser,
}

#[derive(Clone)]
struct SketchStroke {
    points: Vec<(Pos2, f32)>,
    color: Color32,
    alpha: f32,
}

#[derive(Default)]
pub struct State {
    tab: usize,
    status: (String, bool),
    bodies: Vec<String>,
    body: usize,
    // checks
    zebra: bool,
    highlight: bool,
    curvature: bool,
    combs: bool,
    iso: bool,
    draft: bool,
    seams: bool,
    stripes: String,
    radius: String,
    draft_angle: String,
    pull: usize,
    report: Vec<[String; 6]>,
    findings: Vec<[String; 3]>,
    summary: String,
    // sketch
    strokes: Vec<SketchStroke>,
    redo: Vec<SketchStroke>,
    current: Option<SketchStroke>,
    anchor: Option<Pos2>,
    tool: Tool,
    color: usize,
    size: f32,
    mirror: bool,
    perspective: bool,
    horizon: f32,
    underlay: Option<egui::TextureHandle>,
    underlay_on: bool,
    big: bool,
    sketch_name: String,
    plane: usize,
    width_mm: String,
    // review
    shots: Vec<(String, PathBuf)>,
    shot_name: String,
    note: String,
    markups: Vec<[String; 4]>,
    markups_loaded: bool,
    picked_markup: Option<String>,
    spin: bool,
    style: usize,
    a: usize,
    b: usize,
    compare: String,
}

const COLOURS: &[(&str, Color32)] = &[
    ("Graphite", Color32::from_rgb(40, 42, 46)),
    ("Blue pencil", Color32::from_rgb(52, 110, 200)),
    ("Red", Color32::from_rgb(205, 50, 40)),
    ("Cool grey marker", Color32::from_rgb(150, 160, 172)),
    ("Warm grey marker", Color32::from_rgb(170, 160, 150)),
    ("Amber", Color32::from_rgb(242, 178, 41)),
    ("White highlight", Color32::from_rgb(255, 255, 255)),
];
const PLANES: &[&str] = &["XY", "XZ", "YZ"];
const PULLS: &[(&str, [f64; 3])] = &[("+Z", [0.0, 0.0, 1.0]), ("+Y", [0.0, 1.0, 0.0]), ("+X", [1.0, 0.0, 0.0])];
const STYLES: &[&str] = &["shaded_with_edges", "shaded", "wireframe", "shaded_with_hidden_edges"];

fn st(app: &mut SolveApp) -> &mut State {
    &mut app.mechatronics.ui.studio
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

fn studio_dir(app: &SolveApp) -> PathBuf {
    let home = std::env::var_os(if cfg!(windows) { "USERPROFILE" } else { "HOME" }).map(PathBuf::from).unwrap_or_default();
    let name: String = app.session.doc.name.chars().map(|c| if c.is_alphanumeric() || c == '-' || c == '_' { c } else { '_' }).collect();
    home.join("mstudio-team").join("studio").join(if name.is_empty() { "design".into() } else { name })
}

fn safe_name(name: &str) -> String {
    name.chars().map(|c| if c.is_alphanumeric() || c == '-' || c == '_' || c == ' ' { c } else { '_' }).collect()
}

fn refresh_bodies(app: &mut SolveApp) {
    if let Ok(v) = run(app, "document.inspect", json!({})) {
        let bodies: Vec<String> = v["bodies"]
            .as_array()
            .into_iter()
            .flatten()
            .filter(|b| b["visible"].as_bool() != Some(false))
            .filter_map(|b| b["name"].as_str().map(str::to_owned))
            .collect();
        let s = st(app);
        s.body = s.body.min(bodies.len().saturating_sub(1));
        s.a = s.a.min(bodies.len().saturating_sub(1));
        s.b = s.b.min(bodies.len().saturating_sub(1));
        s.bodies = bodies;
    }
}

fn body(app: &SolveApp) -> Option<String> {
    let s = &app.mechatronics.ui.studio;
    s.bodies.get(s.body).cloned()
}

/// Points on the selected faces or edges (for combs, isoparms and review pins).
fn picked_points(app: &mut SolveApp) -> Vec<Value> {
    run(app, "selection.get", json!({}))
        .ok()
        .and_then(|v| v["items"].as_array().cloned())
        .unwrap_or_default()
        .into_iter()
        .filter_map(|i| i.get("point").cloned())
        .collect()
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

fn note(ui: &mut egui::Ui, text: &str) {
    ui_kit::text(ui, text, ui_kit::Text::Note("mech-studio-note"));
}

fn heading(ui: &mut egui::Ui, text: &str) {
    ui.add_space(6.0);
    ui_kit::text(ui, text, ui_kit::Text::Heading(text));
}

fn grid_buttons(ui: &mut egui::Ui, items: &[(&str, &'static str, &str)]) -> Option<&'static str> {
    let mut hit = None;
    ui.horizontal_wrapped(|ui| {
        for (label, id, tip) in items {
            if ui_kit::button(ui, *label, ui_kit::Button::Normal).on_hover_text(*tip).clicked() {
                hit = Some(*id);
            }
        }
    });
    hit
}

fn body_choice(app: &mut SolveApp, ui: &mut egui::Ui, label: &str, which: u8) {
    let bodies = st(app).bodies.clone();
    let names: Vec<&str> = bodies.iter().map(String::as_str).collect();
    let mut i = match which {
        0 => st(app).body,
        1 => st(app).a,
        _ => st(app).b,
    };
    row(ui, label, |ui| {
        ui_kit::dropdown(ui, &format!("mech-studio-body-{which}"), &mut i, if names.is_empty() { &["(no bodies)"] } else { &names });
    });
    match which {
        0 => st(app).body = i,
        1 => st(app).a = i,
        _ => st(app).b = i,
    }
}

fn table(ui: &mut egui::Ui, id: &str, headers: &[&str], rows: &[Vec<String>], empty: &str) -> Option<usize> {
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
                let response = t.row(ui, &i.to_string(), false, |cells| {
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

// ------------------------------------------------------------------------------------------ panel

pub fn draw(app: &mut SolveApp, ui: &mut egui::Ui) {
    if st(app).bodies.is_empty() {
        refresh_bodies(app);
    }
    let (msg, bad) = st(app).status.clone();
    if !msg.is_empty() {
        ui_kit::text(ui, &msg, ui_kit::Text::Report("mech-studio-status", bad));
    }
    let mut tab = st(app).tab;
    ui.push_id("mech-studio-tabs", |ui| ui_kit::segmented(ui, &mut tab, &["Curves & surfaces", "Checks", "Sketch", "Review"], Default::default()));
    st(app).tab = tab;
    match tab {
        0 => surfacing(app, ui),
        1 => checks(app, ui),
        2 => sketch(app, ui),
        _ => review(app, ui),
    }
    if st(app).big {
        big_sketch(app, ui.ctx());
    }
}

// ------------------------------------------------------------------------------------------ curves & surfaces

fn surfacing(app: &mut SolveApp, ui: &mut egui::Ui) {
    heading(ui, "Curves");
    let curves = [
        ("CV curve", "sketch.spline.control_point", "Place control vertices; few CVs and a low degree, the way class-A curves are built"),
        ("CV curve, degree 5", "sketch.spline.control_point_5", "A single-span degree-5 curve"),
        ("Edit point curve", "sketch.spline.fit_point", "A curve through points"),
        ("3D CV curve", "sketch.spline3d.control_point", "A control-vertex curve in space"),
        ("Blend curve", "sketch.blend_curve", "Join two curves with G1/G2/G3 continuity"),
        ("3D blend curve", "sketch.blend_curve3d", "Blend between edges or curves in space"),
        ("Conic", "sketch.conic", "A conic with its rho value"),
        ("Show CVs", "sketch.spline.control_polygon", "Show the control polygon of the curve being edited"),
        ("Insert CV", "sketch.spline.insert_point", "Add a control vertex"),
        ("Remove CV", "sketch.spline.remove_point", "Remove a control vertex"),
        ("Curve from section", "sketch.fit_curves_to_section", "Fit curves to a section through a mesh or scan"),
    ];
    if let Some(id) = grid_buttons(ui, &curves) {
        app.start(id);
    }
    heading(ui, "Surfaces");
    let surfaces = [
        ("Boundary", "surface.boundary", "A surface from three or four boundary curves, with continuity to neighbours"),
        ("Loft", "surface.loft", "Through a set of sections"),
        ("Sweep", "surface.sweep", "A profile along a rail"),
        ("Patch", "surface.patch", "Fill a closed loop of edges"),
        ("Blend", "surface.blend", "A blend surface between two surfaces"),
        ("Extend", "surface.extend", "Extend an edge naturally or linearly"),
        ("Match", "surface.match", "Rebuild a face so its seam meets another surface in G1, G2 or G3"),
        ("Fair", "surface.fair", "Smooth the control net while edges stay put"),
        ("Trim", "surface.trim", "Trim with curves or surfaces"),
        ("Untrim", "surface.untrim", "Back to the natural surface"),
        ("Stitch", "surface.stitch", "Join surfaces into a quilt or a solid"),
        ("Offset", "surface.offset", "Offset a surface"),
        ("Thicken", "surface.thicken", "Give a surface a wall"),
        ("Fillet", "surface.fillet", "Rolling-ball fillet between surfaces"),
    ];
    if let Some(id) = grid_buttons(ui, &surfaces) {
        app.start(id);
    }
    heading(ui, "Forms (SubD)");
    let forms = [
        ("New form", "form.prototype", "Start a subdivision form from a primitive"),
        ("Edit form", "form.edit", "Push and pull faces, edges and vertices"),
        ("Pipe form", "form.pipe", "A form along a path"),
        ("Blend forms", "form.blend", "Bridge two forms"),
        ("Form to surface", "form.surface", "Convert the form to B-spline surfaces"),
        ("Repair form", "form.repair", "Fix a form so it converts"),
    ];
    if let Some(id) = grid_buttons(ui, &forms) {
        app.start(id);
    }
    note(
        ui,
        "A class-A habit: keep curves to few CVs and a low degree, build surfaces from boundaries rather than \
         fillets, match seams to G2 or G3 where light runs across them, and check zebra and combs after every \
         change (Checks).",
    );
}

// ------------------------------------------------------------------------------------------ checks

fn toggle(app: &mut SolveApp, flag: fn(&mut State) -> &mut bool, command: &str, on_params: Value, on_text: &str) {
    let on = !*flag(st(app));
    let r = if on { run(app, command, on_params) } else { run(app, command, json!({"clear": true})) };
    match r {
        Ok(_) => {
            *flag(st(app)) = on;
            say(app, if on { on_text.to_owned() } else { "Analysis off.".to_owned() }, false);
        }
        Err(e) => say(app, e, true),
    }
}

fn checks(app: &mut SolveApp, ui: &mut egui::Ui) {
    body_choice(app, ui, "Body", 0);
    text_field(ui, "Zebra stripes", &mut st(app).stripes, "12");
    text_field(ui, "Curvature map radius (mm)", &mut st(app).radius, "auto");
    let mut pull = st(app).pull;
    row(ui, "Draft pull", |ui| {
        let names: Vec<&str> = PULLS.iter().map(|p| p.0).collect();
        ui_kit::dropdown(ui, "mech-studio-pull", &mut pull, &names);
    });
    st(app).pull = pull;
    text_field(ui, "Draft angle (°)", &mut st(app).draft_angle, "1");
    let s = &app.mechatronics.ui.studio;
    let mark = |on: bool, label: &str| if on { format!("● {label}") } else { label.to_owned() };
    let labels = [
        mark(s.zebra, "Zebra"),
        mark(s.highlight, "Highlight"),
        mark(s.curvature, "Curvature"),
        mark(s.combs, "Combs"),
        mark(s.iso, "Isoparms"),
        mark(s.draft, "Draft"),
        mark(s.seams, "Seams"),
    ];
    let mut hit = None;
    ui.horizontal_wrapped(|ui| {
        for (i, l) in labels.iter().enumerate() {
            if ui_kit::button(ui, l, ui_kit::Button::Normal).clicked() {
                hit = Some(i);
            }
        }
        if ui_kit::button(ui, "Refresh bodies", ui_kit::Button::Normal).clicked() {
            hit = Some(99);
        }
    });
    match hit {
        Some(0) => {
            let n = num(&st(app).stripes, 12.0);
            toggle(
                app,
                |s| &mut s.zebra,
                "inspect.zebra",
                json!({"stripes": n}),
                "Zebra on: stripes that kink at a seam mean G1 or worse there; at G2 they run on smoothly.",
            );
        }
        Some(1) => toggle(
            app,
            |s| &mut s.highlight,
            "inspect.environment_map",
            json!({}),
            "Highlight reflection on: turn the view and watch the reflections flow.",
        ),
        Some(2) => {
            let r = num(&st(app).radius, 0.0);
            let p = if r > 0.0 { json!({"radius": r}) } else { json!({}) };
            toggle(app, |s| &mut s.curvature, "inspect.curvature_map", p, "Curvature map on: red marks tight radii.");
        }
        Some(3) => {
            let pts = picked_points(app);
            let p = if pts.is_empty() { json!({}) } else { json!({"faces": pts, "count": 6}) };
            toggle(app, |s| &mut s.combs, "inspect.curvature_comb", p, "Combs on: the comb outline should flow without dents or flat spots.");
        }
        Some(4) => {
            let pts = picked_points(app);
            if pts.is_empty() && !st(app).iso {
                say(app, "Select one or more faces first, then Isoparms.", true);
            } else {
                toggle(
                    app,
                    |s| &mut s.iso,
                    "inspect.isocurve",
                    json!({"faces": pts, "count": 10}),
                    "Isoparms shown: spans should run evenly with no bunching.",
                );
            }
        }
        Some(5) => {
            let pull = PULLS[st(app).pull].1;
            let a = num(&st(app).draft_angle, 1.0);
            toggle(
                app,
                |s| &mut s.draft,
                "inspect.draft",
                json!({"pull": pull, "angle": a}),
                "Draft shown: faces under the angle need more draft to release from the tool.",
            );
        }
        Some(6) => {
            let p = body(app).map(|b| json!({"body": b})).unwrap_or_else(|| json!({}));
            toggle(app, |s| &mut s.seams, "inspect.continuity", p, "Seams coloured by the continuity they reach.");
        }
        Some(99) => refresh_bodies(app),
        _ => {}
    }
    ui.add_space(4.0);
    if ui_kit::button(ui, "Class-A report", ui_kit::Button::Primary).clicked() {
        class_a_report(app);
    }
    let summary = st(app).summary.clone();
    if !summary.is_empty() {
        note(ui, &summary);
    }
    let rows: Vec<Vec<String>> = st(app).report.iter().map(|r| r.to_vec()).collect();
    table(ui, "mech-studio-report", &["Edge", "Length mm", "Reaches", "Gap mm", "Angle °", "Curvature jump"], &rows, "Run Class-A report.");
    let findings: Vec<Vec<String>> = st(app).findings.iter().map(|r| r.to_vec()).collect();
    if !findings.is_empty() {
        heading(ui, "Control nets");
        table(ui, "mech-studio-findings", &["Face", "Finding", "Where"], &findings, "");
    }
}

fn g(v: &Value, key: &str) -> f64 {
    v[key]["value"].as_f64().unwrap_or(0.0)
}

fn class_a_report(app: &mut SolveApp) {
    refresh_bodies(app);
    let Some(b) = body(app) else {
        say(app, "No body to check.", true);
        return;
    };
    let cont = match run(app, "inspect.continuity", json!({"body": b, "angle_tolerance_deg": 0.1, "samples": 65})) {
        Ok(v) => v,
        Err(e) => return say(app, e, true),
    };
    let mut rows = Vec::new();
    let mut counts = [0usize; 4];
    for bd in cont["bodies"].as_array().into_iter().flatten() {
        for e in bd["edges"].as_array().into_iter().flatten() {
            let order = e["order"].as_str().unwrap_or("").to_lowercase();
            let k = match order.as_str() {
                "g3" => 3,
                "g2" => 2,
                "g1" => 1,
                _ => 0,
            };
            counts[k] += 1;
            rows.push((
                k,
                [
                    e["edge"].to_string(),
                    format!("{:.1}", e["length_mm"].as_f64().unwrap_or(0.0)),
                    if order.is_empty() { e["verdict"].as_str().unwrap_or("").replace('_', " ") } else { order.to_uppercase() },
                    format!("{:.4}", g(e, "gap_mm")),
                    format!("{:.3}", g(e, "normal_angle_deg")),
                    format!("{:.4}", g(e, "curvature_jump_per_mm")),
                ],
            ));
        }
    }
    rows.sort_by_key(|r| r.0);
    let radius = run(app, "inspect.minimum_radius", json!({})).ok().and_then(|v| v["min_radius"].as_f64());
    let mut findings = Vec::new();
    let mut spline_faces = 0;
    for k in 0..400 {
        match run(app, "inspect.control_net_check", json!({"face": {"index": k}, "body": b, "preset": "machine"})) {
            Ok(v) => {
                spline_faces += 1;
                for f in v["findings"].as_array().into_iter().flatten() {
                    let at = f["at"].as_array().map(|a| a.iter().filter_map(Value::as_f64).map(|x| format!("{x:.1}")).collect::<Vec<_>>().join(" "));
                    findings.push([format!("face {k}"), f["kind"].as_str().unwrap_or("").replace('_', " "), at.unwrap_or_default()]);
                }
            }
            Err(e) if e.contains("B-spline") || e.contains("control net") => {}
            Err(_) => break,
        }
    }
    let total: usize = counts.iter().sum();
    let s = st(app);
    s.summary = format!(
        "{b}: {total} edges; {} sharp (G0), {} tangent (G1), {} curvature-continuous (G2), {} G3. Smallest radius {}. {spline_faces} B-spline faces, {} control-net findings.",
        counts[0],
        counts[1],
        counts[2],
        counts[3],
        radius.map(|r| format!("{r:.2} mm")).unwrap_or_else(|| "none (flat faces only)".into()),
        findings.len()
    );
    s.report = rows.into_iter().map(|r| r.1).collect();
    s.findings = findings;
    s.status = ("Class-A report done. G0 and G1 seams under visible light paths are the ones to rebuild with Match (G2/G3).".into(), false);
}

// ------------------------------------------------------------------------------------------ sketch

fn sketch(app: &mut SolveApp, ui: &mut egui::Ui) {
    sketch_tools(app, ui);
    let width = ui.available_width();
    canvas(app, ui, vec2(width, width * H / W));
    sketch_place(app, ui);
}

fn sketch_tools(app: &mut SolveApp, ui: &mut egui::Ui) {
    let mut action = None;
    {
        let s = st(app);
        if s.size <= 0.0 {
            s.size = 3.0;
            s.horizon = 0.42;
        }
        ui.horizontal_wrapped(|ui| {
            for (t, label) in
                [(Tool::Pencil, "Pencil"), (Tool::Marker, "Marker"), (Tool::Line, "Line"), (Tool::Ellipse, "Ellipse"), (Tool::Eraser, "Eraser")]
            {
                let style = if s.tool == t { ui_kit::Button::Primary } else { ui_kit::Button::Normal };
                if ui_kit::button(ui, label, style).clicked() {
                    s.tool = t;
                }
            }
        });
        ui.horizontal_wrapped(|ui| {
            let names: Vec<&str> = COLOURS.iter().map(|c| c.0).collect();
            ui_kit::dropdown(ui, "mech-studio-colour", &mut s.color, &names);
            ui_kit::slider(ui, &mut s.size, 0.5..=40.0, ui_kit::Slider { format: |v| format!("size {v:.1}"), ..Default::default() });
        });
        ui.horizontal_wrapped(|ui| {
            ui_kit::checkbox(ui, "Mirror", &mut s.mirror);
            ui_kit::checkbox(ui, "Perspective", &mut s.perspective);
            if s.perspective {
                ui_kit::slider(ui, &mut s.horizon, 0.1..=0.9, ui_kit::Slider { show_value: false, ..Default::default() });
            }
            ui_kit::checkbox(ui, "Model underlay", &mut s.underlay_on);
            for (label, id) in [("Undo", "undo"), ("Redo", "redo"), ("Clear", "clear"), ("Grab view", "grab"), ("Big canvas", "big")] {
                if ui_kit::button(ui, label, ui_kit::Button::Normal).clicked() {
                    action = Some(id);
                }
            }
        });
        match action {
            Some("undo") => {
                if let Some(x) = s.strokes.pop() {
                    s.redo.push(x);
                }
            }
            Some("redo") => {
                if let Some(x) = s.redo.pop() {
                    s.strokes.push(x);
                }
            }
            Some("clear") => s.redo = std::mem::take(&mut s.strokes),
            Some("big") => s.big = !s.big,
            _ => {}
        }
    }
    if action == Some("grab") {
        grab_view(app, ui.ctx());
    }
}

fn grab_view(app: &mut SolveApp, ctx: &egui::Context) {
    match crate::control::view_rgba(app, W as u32, H as u32) {
        Ok(rgba) => {
            let image = egui::ColorImage::from_rgba_unmultiplied([W as usize, H as usize], &rgba);
            let s = st(app);
            s.underlay = Some(ctx.load_texture("mech-studio-underlay", image, egui::TextureOptions::LINEAR));
            s.underlay_on = true;
            s.status = ("The current view is under the sketch: draw over the model.".into(), false);
        }
        Err(e) => say(app, e, true),
    }
}

fn to_canvas(r: Rect, p: Pos2) -> Pos2 {
    pos2((p.x - r.left()) / r.width() * W, (p.y - r.top()) / r.height() * H)
}

fn to_screen(r: Rect, p: Pos2) -> Pos2 {
    pos2(r.left() + p.x / W * r.width(), r.top() + p.y / H * r.height())
}

fn ellipse(a: Pos2, b: Pos2, width: f32) -> Vec<(Pos2, f32)> {
    let c = pos2((a.x + b.x) / 2.0, (a.y + b.y) / 2.0);
    let (rx, ry) = ((b.x - a.x).abs() / 2.0, (b.y - a.y).abs() / 2.0);
    (0..=72)
        .map(|k| {
            let t = std::f32::consts::TAU * k as f32 / 72.0;
            (pos2(c.x + rx * t.cos(), c.y + ry * t.sin()), width)
        })
        .collect()
}

fn canvas(app: &mut SolveApp, ui: &mut egui::Ui, size: egui::Vec2) {
    let (rect, response) = ui.allocate_exact_size(size, egui::Sense::click_and_drag());
    let painter = ui.painter_at(rect);
    painter.rect_filled(rect, 4.0, Color32::from_rgb(250, 249, 246));
    let s = st(app);
    if s.underlay_on
        && let Some(t) = &s.underlay
    {
        painter.image(t.id(), rect, Rect::from_min_max(pos2(0.0, 0.0), pos2(1.0, 1.0)), Color32::from_white_alpha(90));
    }
    if s.perspective {
        let y = rect.top() + rect.height() * s.horizon;
        let guide = Stroke::new(1.0, Color32::from_rgba_unmultiplied(52, 110, 200, 60));
        painter.line_segment([pos2(rect.left(), y), pos2(rect.right(), y)], Stroke::new(1.2, Color32::from_rgba_unmultiplied(52, 110, 200, 110)));
        let (vl, vr) = (pos2(rect.left() - rect.width() * 0.35, y), pos2(rect.right() + rect.width() * 0.35, y));
        for k in 0..=12 {
            let yy = rect.top() + rect.height() * k as f32 / 12.0;
            painter.line_segment([vl, pos2(rect.right(), yy)], guide);
            painter.line_segment([vr, pos2(rect.left(), yy)], guide);
        }
    }
    if s.mirror {
        let x = rect.center().x;
        painter.line_segment([pos2(x, rect.top()), pos2(x, rect.bottom())], Stroke::new(1.0, Color32::from_rgba_unmultiplied(205, 50, 40, 70)));
    }
    let colour = COLOURS[s.color.min(COLOURS.len() - 1)].1;
    let (width, alpha) = match s.tool {
        Tool::Marker => (s.size * 4.0, 0.35),
        _ => (s.size, 1.0),
    };
    let pointer = response.interact_pointer_pos();
    if response.drag_started()
        && let Some(p) = pointer
    {
        let c = to_canvas(rect, p);
        s.anchor = Some(c);
        if s.tool != Tool::Eraser {
            s.current = Some(SketchStroke { points: vec![(c, width * 0.6)], color: colour, alpha });
        }
    }
    if response.dragged()
        && let Some(p) = pointer
    {
        let c = to_canvas(rect, p);
        match s.tool {
            Tool::Pencil | Tool::Marker => {
                if let Some(cur) = s.current.as_mut() {
                    let (last, prev) = cur.points.last().copied().unwrap_or((c, width));
                    let d = last.distance(c);
                    if d > 1.2 {
                        // Faster strokes thin out, as a pencil's do.
                        let w = width * (1.35 - d / 30.0).clamp(0.45, 1.35);
                        cur.points.push((c, prev * 0.6 + w * 0.4));
                    }
                }
            }
            Tool::Line => {
                if let (Some(a), Some(cur)) = (s.anchor, s.current.as_mut()) {
                    cur.points = vec![(a, width), (c, width)];
                }
            }
            Tool::Ellipse => {
                if let (Some(a), Some(cur)) = (s.anchor, s.current.as_mut()) {
                    cur.points = ellipse(a, c, width);
                }
            }
            Tool::Eraser => {
                let r = s.size * 4.0 + 6.0;
                let mirror = s.mirror;
                s.strokes.retain(|x| !x.points.iter().any(|(q, _)| q.distance(c) < r || (mirror && pos2(W - q.x, q.y).distance(c) < r)));
            }
        }
    }
    if response.drag_stopped() {
        if let Some(cur) = s.current.take()
            && cur.points.len() > 1
        {
            s.strokes.push(cur);
            s.redo.clear();
        }
        s.anchor = None;
    }
    let scale = rect.width() / W;
    let draw = |x: &SketchStroke, mirror: bool| {
        let c = Color32::from_rgba_unmultiplied(x.color.r(), x.color.g(), x.color.b(), (x.alpha * 255.0) as u8);
        for w in x.points.windows(2) {
            let (a, b) = if mirror { (pos2(W - w[0].0.x, w[0].0.y), pos2(W - w[1].0.x, w[1].0.y)) } else { (w[0].0, w[1].0) };
            painter.line_segment([to_screen(rect, a), to_screen(rect, b)], Stroke::new(((w[0].1 + w[1].1) / 2.0 * scale).max(0.6), c));
        }
    };
    for x in s.strokes.iter().chain(s.current.iter()) {
        draw(x, false);
        if s.mirror {
            draw(x, true);
        }
    }
    painter.rect_stroke(rect, 4.0, Stroke::new(1.0, Color32::from_gray(190)), egui::StrokeKind::Inside);
}

fn big_sketch(app: &mut SolveApp, ctx: &egui::Context) {
    let mut open = true;
    egui::Window::new("Concept sketch").open(&mut open).default_size([980.0, 760.0]).resizable(true).show(ctx, |ui| {
        sketch_tools(app, ui);
        let w = ui.available_width().min((ui.available_height() - 60.0).max(200.0) * W / H);
        canvas(app, ui, vec2(w, w * H / W));
        sketch_place(app, ui);
    });
    if !open {
        st(app).big = false;
    }
}

fn svg(s: &State) -> String {
    let mut out = format!(
        "<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"{W}\" height=\"{H}\" viewBox=\"0 0 {W} {H}\">\n<rect width=\"{W}\" height=\"{H}\" fill=\"#faf9f6\"/>\n"
    );
    let path = |x: &SketchStroke, mirror: bool| {
        let mut d = String::new();
        for (i, (p, _)) in x.points.iter().enumerate() {
            let px = if mirror { W - p.x } else { p.x };
            d.push_str(&format!("{}{:.1} {:.1} ", if i == 0 { "M" } else { "L" }, px, p.y));
        }
        let w = x.points.iter().map(|p| p.1).sum::<f32>() / x.points.len().max(1) as f32;
        format!(
            "<path d=\"{}\" fill=\"none\" stroke=\"#{:02x}{:02x}{:02x}\" stroke-opacity=\"{:.2}\" stroke-width=\"{:.2}\" stroke-linecap=\"round\" stroke-linejoin=\"round\"/>\n",
            d.trim(),
            x.color.r(),
            x.color.g(),
            x.color.b(),
            x.alpha,
            w
        )
    };
    for x in &s.strokes {
        out.push_str(&path(x, false));
        if s.mirror {
            out.push_str(&path(x, true));
        }
    }
    out.push_str("</svg>\n");
    out
}

fn sketch_place(app: &mut SolveApp, ui: &mut egui::Ui) {
    let mut action = None;
    {
        let s = st(app);
        text_field(ui, "Name", &mut s.sketch_name, "Concept 1");
        let mut plane = s.plane;
        row(ui, "Place on plane", |ui| {
            ui_kit::dropdown(ui, "mech-studio-plane", &mut plane, PLANES);
        });
        s.plane = plane;
        text_field(ui, "Width in the model (mm)", &mut s.width_mm, "300");
        ui.horizontal_wrapped(|ui| {
            if ui_kit::button(ui, "Place in model", ui_kit::Button::Primary).clicked() {
                action = Some("place");
            }
            if ui_kit::button(ui, "Save SVG", ui_kit::Button::Normal).clicked() {
                action = Some("save");
            }
        });
    }
    let Some(action) = action else { return };
    let s = &app.mechatronics.ui.studio;
    if s.strokes.is_empty() {
        return say(app, "Draw something first.", true);
    }
    let name = if s.sketch_name.trim().is_empty() { "Concept 1".to_owned() } else { s.sketch_name.trim().to_owned() };
    let text = svg(s);
    let (plane, width) = (PLANES[s.plane.min(PLANES.len() - 1)], num(&s.width_mm, 300.0));
    let dir = studio_dir(app).join("sketches");
    let path = dir.join(format!("{}.svg", safe_name(&name)));
    if let Err(e) = std::fs::create_dir_all(&dir).and_then(|_| std::fs::write(&path, text)) {
        return say(app, e.to_string(), true);
    }
    if action == "save" {
        return say(app, format!("Saved {}", path.display()), false);
    }
    match run(
        app,
        "canvas.insert",
        json!({"path": path.display().to_string(), "plane": plane, "width": width, "opacity": 0.7, "name": name, "resolution": 2048}),
    ) {
        Ok(_) => say(app, format!("{name} is on the {plane} plane as a canvas: trace it with CV curves (Curves & surfaces)."), false),
        Err(e) => say(app, e, true),
    }
}

// ------------------------------------------------------------------------------------------ review

fn refresh_markups(app: &mut SolveApp) {
    if let Ok(v) = run(app, "markup.list", json!({})) {
        let rows = v["markups"]
            .as_array()
            .into_iter()
            .flatten()
            .map(|m| {
                [
                    m["id"].to_string().trim_matches('"').to_owned(),
                    m["status"].as_str().unwrap_or("").to_owned(),
                    m["note"].as_str().unwrap_or("").to_owned(),
                    m["by"].as_str().unwrap_or("").to_owned(),
                ]
            })
            .collect();
        st(app).markups = rows;
    }
    st(app).markups_loaded = true;
}

fn review(app: &mut SolveApp, ui: &mut egui::Ui) {
    if !st(app).markups_loaded {
        refresh_markups(app);
    }
    let mut action = None;
    ui.horizontal_wrapped(|ui| {
        for (label, id) in [("Take shot", "shot"), ("Turntable", "spin"), ("Review pins", "pins"), ("Review sheet", "sheet"), ("Refresh", "refresh")]
        {
            let style = if id == "shot" { ui_kit::Button::Primary } else { ui_kit::Button::Normal };
            if ui_kit::button(ui, label, style).clicked() {
                action = Some(id);
            }
        }
    });
    text_field(ui, "Shot name", &mut st(app).shot_name, "Front three-quarter");
    let mut style = st(app).style;
    let before = style;
    row(ui, "Display", |ui| {
        ui_kit::dropdown(ui, "mech-studio-style", &mut style, &["Shaded with edges", "Shaded", "Wireframe", "Hidden edges"]);
    });
    st(app).style = style;
    if style != before {
        let _ = run(app, "view.visual_style", json!({"style": STYLES[style]}));
    }
    match action {
        Some("shot") => take_shot(app),
        Some("spin") => {
            let on = !st(app).spin;
            if run(app, "view.spin", json!({"on": on})).is_ok() {
                st(app).spin = on;
            }
        }
        Some("pins") => {
            let _ = run(app, "view.review", json!({}));
            refresh_markups(app);
        }
        Some("sheet") => review_sheet(app, ui.ctx()),
        Some("refresh") => {
            refresh_markups(app);
            refresh_bodies(app);
        }
        _ => {}
    }
    heading(ui, "Review points");
    text_field(ui, "Point", &mut st(app).note, "The shoulder line breaks under the highlight");
    let mut act = None;
    ui.horizontal_wrapped(|ui| {
        for (label, id) in [("Pin at selection", "add"), ("Resolve", "resolve"), ("Reject", "reject"), ("Reopen", "reopen")] {
            if ui_kit::button(ui, label, ui_kit::Button::Normal).clicked() {
                act = Some(id);
            }
        }
    });
    match act {
        Some("add") => {
            let text = st(app).note.trim().to_owned();
            if text.is_empty() {
                say(app, "Write the point first.", true);
            } else {
                let p = match picked_points(app).into_iter().next() {
                    Some(at) => json!({"text": text, "at": at, "by": "Studio review"}),
                    None => json!({"text": text, "by": "Studio review"}),
                };
                match run(app, "markup.add", p) {
                    Ok(_) => {
                        st(app).note.clear();
                        refresh_markups(app);
                        say(app, "Pinned.", false);
                    }
                    Err(e) => say(app, e, true),
                }
            }
        }
        Some(cmd) => {
            if let Some(id) = st(app).picked_markup.clone() {
                let id_value = id.parse::<i64>().map(Value::from).unwrap_or(Value::from(id));
                if let Err(e) = run(app, &format!("markup.{cmd}"), json!({"markup": id_value})) {
                    say(app, e, true);
                }
                refresh_markups(app);
            } else {
                say(app, "Pick a review point in the list first.", true);
            }
        }
        None => {}
    }
    let rows: Vec<Vec<String>> = st(app).markups.iter().map(|r| vec![r[0].clone(), r[1].clone(), r[2].clone()]).collect();
    if let Some(i) = table(ui, "mech-studio-markups", &["#", "Status", "Point"], &rows, "No review points yet.") {
        st(app).picked_markup = st(app).markups.get(i).map(|r| r[0].clone());
    }
    heading(ui, "Shots");
    let rows: Vec<Vec<String>> = st(app).shots.iter().map(|(n, p)| vec![n.clone(), p.display().to_string()]).collect();
    table(ui, "mech-studio-shots", &["Shot", "File"], &rows, "No shots yet.");
    heading(ui, "Compare A and B");
    body_choice(app, ui, "A", 1);
    body_choice(app, ui, "B", 2);
    if ui_kit::button(ui, "Compare", ui_kit::Button::Normal).clicked() {
        let (bodies, a, b) = (st(app).bodies.clone(), st(app).a, st(app).b);
        if let (Some(a), Some(b)) = (bodies.get(a), bodies.get(b)) {
            st(app).compare = match run(app, "inspect.compare", json!({"a": a, "b": b, "tolerance": 0.05})) {
                Ok(v) => match v["max_deviation_mm"].as_f64().or_else(|| v["max_mm"].as_f64()) {
                    Some(m) => format!("{a} against {b}: largest deviation {m:.3} mm; the model shows where they differ."),
                    None => format!("{a} against {b}: the model shows where they differ."),
                },
                Err(e) => e,
            };
        }
    }
    let c = st(app).compare.clone();
    if !c.is_empty() {
        note(ui, &c);
    }
}

fn take_shot(app: &mut SolveApp) {
    let name = {
        let s = st(app);
        if s.shot_name.trim().is_empty() { format!("Shot {}", s.shots.len() + 1) } else { s.shot_name.trim().to_owned() }
    };
    let dir = studio_dir(app).join("review");
    let path = dir.join(format!("{}.png", safe_name(&name)));
    match crate::control::view_png(app, 1920, 1200) {
        Ok(png) => {
            if let Err(e) = std::fs::create_dir_all(&dir).and_then(|_| std::fs::write(&path, png)) {
                return say(app, e.to_string(), true);
            }
            // A picked review point gets the shot as its picture.
            if let Some(id) = st(app).picked_markup.clone() {
                let id_value = id.parse::<i64>().map(Value::from).unwrap_or(Value::from(id));
                let _ = run(app, "markup.image", json!({"markup": id_value, "file": path.display().to_string(), "name": name}));
            }
            let s = st(app);
            s.shots.retain(|(n, _)| *n != name);
            s.shots.push((name.clone(), path.clone()));
            s.shot_name.clear();
            say(app, format!("{name} saved to {}", path.display()), false);
        }
        Err(e) => say(app, e, true),
    }
}

fn esc(s: &str) -> String {
    s.replace('&', "&amp;").replace('<', "&lt;").replace('>', "&gt;").replace('"', "&quot;")
}

fn file_url(p: &std::path::Path) -> String {
    format!("file:///{}", p.display().to_string().replace('\\', "/").trim_start_matches('/'))
}

fn review_sheet(app: &mut SolveApp, ctx: &egui::Context) {
    refresh_markups(app);
    let s = &app.mechatronics.ui.studio;
    let design = esc(&app.session.doc.name);
    let mut html = format!(
        "<!DOCTYPE html><html><head><meta charset=\"utf-8\"><title>Design review: {design}</title><style>\
         body{{font-family:Archivo,'Segoe UI',sans-serif;margin:32px;color:#24282e;background:#f6f5f2;max-width:1400px}}\
         h1{{font-weight:600;margin:0 0 4px}} .meta{{color:#6b7280;margin-bottom:24px}}\
         .shots{{display:grid;grid-template-columns:repeat(auto-fill,minmax(420px,1fr));gap:18px}}\
         figure{{margin:0;background:#fff;border:1px solid #ddd;border-radius:6px;overflow:hidden}}\
         figure img{{width:100%;display:block}} figcaption{{padding:8px 12px}}\
         table{{border-collapse:collapse;width:100%;background:#fff;margin-top:12px}}\
         td,th{{border-bottom:1px solid #e5e5e5;padding:8px 10px;text-align:left}} th{{background:#efeee9}}\
         .open{{color:#b45309}} .resolved{{color:#15803d}} .rejected{{color:#6b7280}}</style></head><body>\
         <h1>Design review: {design}</h1><div class=\"meta\">Mechatronics Studio, {}</div><h2>Shots</h2><div class=\"shots\">",
        today()
    );
    for (n, p) in &s.shots {
        html.push_str(&format!("<figure><img src=\"{}\"><figcaption>{}</figcaption></figure>", esc(&file_url(p)), esc(n)));
    }
    html.push_str("</div><h2>Review points</h2><table><tr><th>#</th><th>Status</th><th>Point</th><th>By</th></tr>");
    for m in &s.markups {
        html.push_str(&format!(
            "<tr><td>{}</td><td class=\"{}\">{}</td><td>{}</td><td>{}</td></tr>",
            esc(&m[0]),
            esc(&m[1]),
            esc(&m[1]),
            esc(&m[2]),
            esc(&m[3])
        ));
    }
    html.push_str("</table>");
    if !s.summary.is_empty() {
        html.push_str(&format!("<h2>Surface quality</h2><p>{}</p>", esc(&s.summary)));
    }
    html.push_str("</body></html>\n");
    let dir = studio_dir(app).join("review");
    let path = dir.join("review-sheet.html");
    match std::fs::create_dir_all(&dir).and_then(|_| std::fs::write(&path, html)) {
        Ok(()) => {
            ctx.open_url(egui::OpenUrl::new_tab(file_url(&path)));
            say(app, format!("Review sheet written to {} and opened in the browser (print it to PDF from there).", path.display()), false);
        }
        Err(e) => say(app, e.to_string(), true),
    }
}

/// Today's date, YYYY-MM-DD (UTC).
fn today() -> String {
    let secs = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map(|d| d.as_secs()).unwrap_or_default();
    // Days since 1970 to a civil date (Howard Hinnant's algorithm).
    let z = (secs / 86_400) as i64 + 719_468;
    let era = z.div_euclid(146_097);
    let doe = z - era * 146_097;
    let yoe = (doe - doe / 1460 + doe / 36_524 - doe / 146_096) / 365;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let d = doy - (153 * mp + 2) / 5 + 1;
    let m = if mp < 10 { mp + 3 } else { mp - 9 };
    let y = yoe + era * 400 + i64::from(m <= 2);
    format!("{y}-{m:02}-{d:02}")
}
