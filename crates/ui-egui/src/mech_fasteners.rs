//! The Fasteners panel: screws, bolts, nuts and lock nuts, washers, heat-set inserts, standoffs, pins,
//! clips and rivets, kept apart from the parts library.
//!
//! The catalogue is `<bundle>/fasteners/catalog.json`, written at install time by
//! `workbench.fasteners.export`: every family with its standard, sizes, dimensions, lengths, the holes
//! it wants (ISO 273 clearance, tap drill, heat-set insert hole and depth, circlip groove …) and, for the
//! families the kernel lacks, a STEP file per size and length. Without the bundle the panel still lists
//! the kernel's own families from `parts.library`.
//!
//! Placing: the kernel's families go in with `parts.insert` (seated in the picked holes with a joint,
//! length from the hole stack); the others with `parts.seats` on the picked holes and
//! `file.insert_step` placed by a matrix built from each seat (z = the hole's outward axis, so a screw's
//! head, a nut's base and an insert's top sit on the picked end of the hole).
use std::path::PathBuf;

use serde_json::{Value, json};

use crate::SolveApp;
use crate::ui_kit;

/// Names exactly as the kernel's `material.list` gives them; `parts.insert` refuses any other name
/// (checked 2026-12-20, each one inserts an M4 cap screw).
const MATERIALS: &[&str] = &["Steel", "Stainless Steel", "Brass", "Aluminum", "Titanium"];
const CLASSES: &[&str] = &["(none)", "4.6", "5.6", "8.8", "10.9", "12.9"];
const FITS: &[&str] = &["close", "normal", "loose"];

#[derive(Default)]
pub struct State {
    loaded: bool,
    /// The catalogue's families (each {key, name, category, standard, kernel, notes, source, sizes: [...]}).
    families: Vec<Value>,
    /// Where the catalogue's STEP paths are relative to.
    root: Option<PathBuf>,
    from_kernel_only: bool,
    query: String,
    category: usize,
    picked: Option<usize>,
    size: usize,
    length: usize,
    material: usize,
    class: usize,
    modeled: bool,
    auto_length: bool,
    flip: bool,
    hole_kind: usize,
    fit: usize,
    bom: Vec<Vec<String>>,
    status: (String, bool),
}

fn st(app: &mut SolveApp) -> &mut State {
    &mut app.mechatronics.ui.fasteners
}

fn run(app: &mut SolveApp, command: &str, params: Value) -> Result<Value, String> {
    crate::control::execute(app, command, params)
}

fn say(app: &mut SolveApp, text: impl Into<String>, bad: bool) {
    st(app).status = (text.into(), bad);
}

fn s(v: &Value) -> String {
    match v {
        Value::String(t) => t.clone(),
        Value::Number(n) => {
            let f = n.as_f64().unwrap_or(0.0);
            if (f - f.round()).abs() < 1e-9 { format!("{f:.0}") } else { format!("{}", (f * 1000.0).round() / 1000.0) }
        }
        Value::Null => String::new(),
        other => other.to_string(),
    }
}

fn row(ui: &mut egui::Ui, label: &str, add: impl FnOnce(&mut egui::Ui)) {
    ui.horizontal(|ui| {
        ui.add_sized([110.0, 20.0], egui::Label::new(label).truncate());
        add(ui);
    });
}

fn note(ui: &mut egui::Ui, text: &str) {
    ui_kit::text(ui, text, ui_kit::Text::Note("mech-fasteners-note"));
}

fn heading(ui: &mut egui::Ui, text: &str) {
    ui.add_space(6.0);
    ui_kit::text(ui, text, ui_kit::Text::Heading(text));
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

// ------------------------------------------------------------------------------------------ catalogue

fn load(app: &mut SolveApp) {
    if st(app).loaded {
        return;
    }
    st(app).loaded = true;
    st(app).auto_length = true;
    st(app).fit = 1;
    st(app).class = 3;
    if let Some(root) = crate::mechatronics::bundle_dir().map(|d| d.join("fasteners"))
        && let Ok(text) = std::fs::read_to_string(root.join("catalog.json"))
        && let Ok(v) = serde_json::from_str::<Value>(&text)
    {
        let fams = v["families"].as_array().cloned().unwrap_or_default();
        let s = st(app);
        s.families = fams;
        s.root = Some(root);
        s.from_kernel_only = false;
        return;
    }
    // No bundle: the kernel's own families still work.
    let Ok(v) = run(app, "parts.library", json!({})) else {
        return say(app, "The fastener catalogue is not installed and the kernel's library did not answer.", true);
    };
    let fams: Vec<Value> = v["families"]
        .as_array()
        .into_iter()
        .flatten()
        .filter(|f| f["family"].as_str() != Some("bearing"))
        .map(|f| {
            let key = f["family"].as_str().unwrap_or("").to_owned();
            let cat = if key.contains("nut") {
                "Nuts"
            } else if key.contains("washer") {
                "Washers"
            } else if key.contains("pin") {
                "Pins and clips"
            } else {
                "Screws and bolts"
            };
            let sizes: Vec<Value> = f["sizes"]
                .as_array()
                .into_iter()
                .flatten()
                .map(|z| {
                    let mut dims = z.clone();
                    if let Some(o) = dims.as_object_mut() {
                        o.remove("size");
                    }
                    json!({"size": z["size"], "dims": dims, "lengths": f["lengths"]})
                })
                .collect();
            json!({"key": key, "name": f["name"], "category": cat, "standard": "", "kernel": key, "source": "standard", "notes": "", "sizes": sizes})
        })
        .collect();
    let s = st(app);
    s.families = fams;
    s.from_kernel_only = true;
}

fn categories(families: &[Value]) -> Vec<String> {
    let mut out = vec!["All".to_owned()];
    for f in families {
        let c = f["category"].as_str().unwrap_or("").to_owned();
        if !c.is_empty() && !out.contains(&c) {
            out.push(c);
        }
    }
    out
}

fn visible(state: &State) -> Vec<usize> {
    let cats = categories(&state.families);
    let cat = cats.get(state.category).filter(|c| *c != "All").cloned();
    let words: Vec<String> = state.query.to_lowercase().split_whitespace().map(str::to_owned).collect();
    state
        .families
        .iter()
        .enumerate()
        .filter(|(_, f)| cat.as_deref().is_none_or(|c| f["category"].as_str() == Some(c)))
        .filter(|(_, f)| {
            let hay = format!(
                "{} {} {} {} {}",
                s(&f["key"]),
                s(&f["name"]),
                s(&f["standard"]),
                s(&f["category"]),
                f["sizes"].as_array().map(|z| z.iter().map(|x| s(&x["size"])).collect::<Vec<_>>().join(" ")).unwrap_or_default()
            )
            .to_lowercase();
            words.iter().all(|w| hay.contains(w.as_str()))
        })
        .map(|(i, _)| i)
        .collect()
}

fn family(s: &State) -> Option<&Value> {
    s.picked.and_then(|i| s.families.get(i))
}

fn size_entry(s: &State) -> Option<&Value> {
    family(s)?["sizes"].as_array()?.get(s.size)
}

fn lengths(s: &State) -> Vec<f64> {
    size_entry(s).and_then(|z| z["lengths"].as_array()).map(|l| l.iter().filter_map(Value::as_f64).collect()).unwrap_or_default()
}

/// The thread size a family's size label names ("M3 × 5.7" → "M3", "M4" → "M4"; "" for "Ø4").
fn thread_of(label: &str) -> String {
    let first = label.split_whitespace().next().unwrap_or("");
    if first.starts_with('M') && first[1..].parse::<f64>().is_ok() { first.to_owned() } else { String::new() }
}

// ------------------------------------------------------------------------------------------ drawing

pub fn draw(app: &mut SolveApp, ui: &mut egui::Ui) {
    load(app);
    let (msg, bad) = st(app).status.clone();
    if !msg.is_empty() {
        ui_kit::text(ui, &msg, ui_kit::Text::Report("mech-fasteners-status", bad));
    }
    if st(app).from_kernel_only {
        note(
            ui,
            "Showing the kernel's standard fasteners only: the full catalogue (lock nuts, inserts, standoffs, clips, rivets …) comes with the engineering install.",
        );
    }

    // ---- find
    let cats = categories(&st(app).families);
    let cat_refs: Vec<&str> = cats.iter().map(String::as_str).collect();
    {
        let s = st(app);
        row(ui, "Find", |ui| {
            ui_kit::text_field(ui, &mut s.query, "nyloc m4, brass insert m3, circlip 8 …");
        });
        row(ui, "Category", |ui| {
            ui_kit::dropdown(ui, "mech-fast-cat", &mut s.category, &cat_refs);
        });
    }
    let vis = visible(st(app));
    let rows: Vec<Vec<String>> = vis
        .iter()
        .map(|&i| {
            let f = &st(app).families[i];
            vec![s(&f["name"]), s(&f["standard"])]
        })
        .collect();
    let picked_row = st(app).picked.and_then(|p| vis.iter().position(|&i| i == p));
    egui::ScrollArea::vertical().id_salt("mech-fast-families").max_height(220.0).show(ui, |ui| {
        if let Some(r) = table(ui, "mech-fast-fam", &["Fastener", "Standard"], &rows, picked_row, "Nothing matches.") {
            let s = st(app);
            if s.picked != Some(vis[r]) {
                s.picked = Some(vis[r]);
                s.size = 0;
                s.length = 0;
                s.hole_kind = 0;
            }
        }
    });
    let Some(f) = family(st(app)).cloned() else {
        note(ui, "Pick a fastener to see its sizes, holes and how to place it.");
        bom_section(app, ui);
        return;
    };
    let kernel = f["kernel"].as_str().filter(|k| !k.is_empty()).map(str::to_owned);

    // ---- size, length, options
    heading(ui, &s(&f["name"]));
    let sizes: Vec<String> = f["sizes"].as_array().into_iter().flatten().map(|z| s(&z["size"])).collect();
    let size_refs: Vec<&str> = sizes.iter().map(String::as_str).collect();
    {
        let st_ = st(app);
        row(ui, "Size", |ui| {
            ui_kit::dropdown(ui, "mech-fast-size", &mut st_.size, &size_refs);
        });
    }
    let ls = lengths(st(app));
    if !ls.is_empty() {
        let names: Vec<String> = ls.iter().map(|l| format!("{} mm", s(&json!(l)))).collect();
        let refs: Vec<&str> = names.iter().map(String::as_str).collect();
        let st_ = st(app);
        st_.length = st_.length.min(ls.len() - 1);
        row(ui, "Length", |ui| {
            ui_kit::dropdown(ui, "mech-fast-len", &mut st_.length, &refs);
            if kernel.is_some() {
                ui_kit::checkbox(ui, "From the hole", &mut st_.auto_length)
                    .on_hover_text("Seated in a hole, take the shortest standard length that engages the thread 1.5 d.");
            }
        });
    }
    if kernel.is_some() {
        let screw = ls.len() > 1 && !f["key"].as_str().unwrap_or("").contains("pin");
        let st_ = st(app);
        row(ui, "Material", |ui| {
            ui_kit::dropdown(ui, "mech-fast-mat", &mut st_.material, MATERIALS);
        });
        if screw && thread_of(&sizes.get(st_.size).cloned().unwrap_or_default()).starts_with('M') {
            row(ui, "Property class", |ui| {
                ui_kit::dropdown(ui, "mech-fast-class", &mut st_.class, CLASSES);
            });
        }
        row(ui, "Thread", |ui| {
            ui_kit::checkbox(ui, "Modelled (slower)", &mut st_.modeled).on_hover_text("Off: a cosmetic thread on the face; on: cut into the body.");
        });
    }
    {
        let st_ = st(app);
        row(ui, "", |ui| {
            ui_kit::checkbox(ui, "Turn over", &mut st_.flip).on_hover_text("Seat it the other way round in the hole.");
        });
    }

    // ---- card
    if let Some(z) = size_entry(st(app)).cloned() {
        let mut kv: Vec<Vec<String>> = Vec::new();
        if let Some(o) = z["dims"].as_object() {
            for (k, v) in o {
                if k == "default_length" {
                    continue;
                }
                kv.push(vec![k.replace('_', " "), s(v)]);
            }
        }
        if let Some(o) = z["holes"].as_object() {
            for (k, v) in o {
                match v {
                    Value::Object(m) => {
                        let t = m.iter().map(|(a, b)| format!("{a} {}", s(b))).collect::<Vec<_>>().join(", ");
                        kv.push(vec![k.replace('_', " "), t]);
                    }
                    _ => kv.push(vec![k.replace('_', " "), s(v)]),
                }
            }
        }
        if !kv.is_empty() {
            table(ui, "mech-fast-card", &["Dimension or hole", "Value"], &kv, None, "");
        }
        let notes = s(&f["notes"]);
        if !notes.is_empty() {
            note(ui, &notes);
        }
        if f["source"].as_str() == Some("typical") {
            note(ui, "Typical dimensions: makers differ by a few tenths. Check your supplier's drawing before a tight fit.");
        }
    }

    // ---- place
    heading(ui, "Place");
    ui.horizontal_wrapped(|ui| {
        if ui_kit::button(ui, "Insert at selected holes", ui_kit::Button::Primary)
            .on_hover_text("Select hole walls or rims (Ctrl-click several), then insert one in each.")
            .clicked()
        {
            insert(app, true);
        }
        if ui_kit::button(ui, "Insert at origin", ui_kit::Button::Normal).clicked() {
            insert(app, false);
        }
    });

    // ---- hole
    let options = hole_options(&f, size_entry(st(app)));
    if !options.is_empty() {
        heading(ui, "Hole for it");
        let names: Vec<&str> = options.iter().map(|o| o.0.as_str()).collect();
        let st_ = st(app);
        st_.hole_kind = st_.hole_kind.min(options.len() - 1);
        row(ui, "Hole", |ui| {
            ui_kit::dropdown(ui, "mech-fast-hole", &mut st_.hole_kind, &names);
        });
        if options[st_.hole_kind].1.get("clearance").is_some() {
            row(ui, "Fit (ISO 273)", |ui| {
                ui_kit::dropdown(ui, "mech-fast-fit", &mut st_.fit, FITS);
            });
        }
        if ui_kit::button(ui, "Cut hole at the selected point", ui_kit::Button::Normal)
            .on_hover_text("Click a face where the hole goes, then cut. Through all unless a depth is given.")
            .clicked()
        {
            let (_, params) = options[st(app).hole_kind].clone();
            cut_hole(app, params);
        }
    }
    bom_section(app, ui);
}

fn bom_section(app: &mut SolveApp, ui: &mut egui::Ui) {
    heading(ui, "Fastener BOM");
    if ui_kit::button(ui, "Count the fasteners in the design", ui_kit::Button::Normal).clicked() {
        bom(app);
    }
    let rows = st(app).bom.clone();
    if !rows.is_empty() {
        table(ui, "mech-fast-bom", &["Qty", "Fastener", "Size", "Length", "Note"], &rows, None, "");
    }
}

// ------------------------------------------------------------------------------------------ actions

fn picks(app: &mut SolveApp) -> Vec<Value> {
    let sel = run(app, "selection.get", json!({})).unwrap_or(Value::Null);
    sel["items"].as_array().into_iter().flatten().filter(|i| i.get("point").is_some()).cloned().collect()
}

fn insert(app: &mut SolveApp, at_holes: bool) {
    let Some(f) = family(st(app)).cloned() else { return };
    let Some(z) = size_entry(st(app)).cloned() else { return };
    let size = s(&z["size"]);
    let ls = lengths(st(app));
    let length = ls.get(st(app).length.min(ls.len().saturating_sub(1))).copied();
    let items = if at_holes { picks(app) } else { Vec::new() };
    if at_holes && items.is_empty() {
        return say(app, "Select the hole walls or rims first (Ctrl-click for several holes).", true);
    }
    let name = format!("{} {}{}", s(&f["name"]), size, length.map(|l| format!(" × {}", s(&json!(l)))).unwrap_or_default());

    if let Some(kernel) = f["kernel"].as_str().filter(|k| !k.is_empty()) {
        let st_ = st(app);
        let mut p = json!({"family": kernel, "size": size, "material": MATERIALS[st_.material.min(MATERIALS.len() - 1)],
                           "thread": if st_.modeled { "modeled" } else { "cosmetic" }, "flip": st_.flip});
        if st_.class > 0 && thread_of(&size).starts_with('M') && ls.len() > 1 {
            p["property_class"] = json!(CLASSES[st_.class]);
        }
        let auto = at_holes && st_.auto_length && !ls.is_empty();
        if auto {
            p["auto_length"] = json!(true);
        } else if let Some(l) = length {
            p["length"] = json!(l);
        }
        if at_holes {
            p["at"] = Value::Array(items.iter().map(|i| i["point"].clone()).collect());
        } else {
            p["point"] = json!([0.0, 0.0, 0.0]);
            p["direction"] = json!([0.0, 0.0, 1.0]);
        }
        match run(app, "parts.insert", p) {
            Ok(r) => {
                let n = r["occurrences"].as_array().map_or(1, Vec::len);
                let warn = r["warnings"].as_array().map(|w| w.iter().map(s).collect::<Vec<_>>().join(" ")).unwrap_or_default();
                let len = r["length_mm"].as_f64().map(|l| format!(", {} mm long", s(&json!(l)))).unwrap_or_default();
                say(app, format!("Inserted {n} × {name}{len}. {warn}").trim().to_owned(), !warn.is_empty());
            }
            Err(e) => say(app, format!("Could not insert {name}: {e}"), true),
        }
        return;
    }

    // a built family: its STEP, placed on each seat
    let key = length.map(|l| s(&json!(l))).unwrap_or_default();
    let Some(rel) = z["steps"].get(&key).and_then(Value::as_str).map(str::to_owned) else {
        return say(app, "This fastener's model is not built: reinstall with the fasteners, or ask the agent (fasteners_get builds it).", true);
    };
    let Some(path) = st(app).root.clone().map(|r| r.join(rel)) else { return };
    if !path.is_file() {
        return say(app, format!("Missing file {}", path.display()), true);
    }
    let flip = st(app).flip;
    let mut placements: Vec<[f64; 12]> = Vec::new();
    if at_holes {
        match run(app, "parts.seats", json!({"picks": items})) {
            Ok(r) => {
                for seat in r["seats"].as_array().into_iter().flatten() {
                    let v = |k: &str| -> [f64; 3] {
                        let a = seat[k].as_array().cloned().unwrap_or_default();
                        [
                            a.first().and_then(Value::as_f64).unwrap_or(0.0),
                            a.get(1).and_then(Value::as_f64).unwrap_or(0.0),
                            a.get(2).and_then(Value::as_f64).unwrap_or(0.0),
                        ]
                    };
                    let (p, mut zx, x) = (v("point"), v("normal"), v("x_dir"));
                    if flip {
                        zx = [-zx[0], -zx[1], -zx[2]];
                    }
                    let y = [zx[1] * x[2] - zx[2] * x[1], zx[2] * x[0] - zx[0] * x[2], zx[0] * x[1] - zx[1] * x[0]];
                    placements.push([x[0], y[0], zx[0], p[0], x[1], y[1], zx[1], p[1], x[2], y[2], zx[2], p[2]]);
                }
            }
            Err(e) => return say(app, format!("Pick hole walls or rims: {e}"), true),
        }
    } else {
        let d = if flip { -1.0 } else { 1.0 };
        placements.push([1.0, 0.0, 0.0, 0.0, 0.0, d, 0.0, 0.0, 0.0, 0.0, d, 0.0]);
    }
    let mut done = 0;
    let mut err = String::new();
    for m in &placements {
        match run(app, "file.insert_step", json!({"path": path.to_string_lossy(), "name": name, "matrix": m.to_vec()})) {
            Ok(_) => done += 1,
            Err(e) => err = e,
        }
    }
    if err.is_empty() {
        say(app, format!("Inserted {done} × {name}."), false);
    } else {
        say(app, format!("Inserted {done} of {} × {name}: {err}", placements.len()), true);
    }
}

/// The holes the picked fastener wants: (label, solid.hole params without the position).
fn hole_options(f: &Value, z: Option<&Value>) -> Vec<(String, Value)> {
    let Some(z) = z else { return Vec::new() };
    let key = f["key"].as_str().unwrap_or("");
    let size = s(&z["size"]);
    let thread = thread_of(&size);
    let dims = &z["dims"];
    let holes = &z["holes"];
    let num = |v: &Value| v.as_f64();
    let mut out: Vec<(String, Value)> = Vec::new();
    match key {
        "heat_set_insert" => {
            if let (Some(d), Some(depth)) = (num(&holes["insert_hole_mm"]), num(&holes["hole_depth_mm"])) {
                out.push((format!("Insert hole Ø{} × {} deep", s(&json!(d)), s(&json!(depth))), json!({"diameter": d, "depth": depth})));
            }
        }
        "rivet_nut" => {
            if let Some(d) = num(&holes["sheet_hole_mm"]) {
                out.push((format!("Sheet hole Ø{}", s(&json!(d))), json!({"diameter": d})));
            }
        }
        "helicoil" => {
            if let (Some(d), Some(depth)) = (num(&holes["drill_mm"]), num(&holes["depth_mm"])) {
                out.push((format!("Drill Ø{} × {} deep, then STI tap", s(&json!(d)), s(&json!(depth))), json!({"diameter": d, "depth": depth})));
            }
        }
        "plastic_screw" => {
            if let (Some(d), Some(e)) = (num(&holes["boss_hole_mm"]), num(&holes["engagement_mm"])) {
                out.push((format!("Pilot hole Ø{} × {} deep", s(&json!(d)), s(&json!(e + 1.0))), json!({"diameter": d, "depth": e + 1.0})));
            }
        }
        "self_tapping" => {
            if let Some(d) = num(&holes["pilot_hole_steel_sheet_mm"]) {
                out.push((format!("Pilot hole Ø{} (sheet steel)", s(&json!(d))), json!({"diameter": d})));
            }
        }
        "spring_pin" | "cotter_pin" => {
            let d = num(&dims["d"]).or_else(|| num(&holes["hole_mm"]));
            if let Some(d) = num(&holes["hole_mm"]).or(d) {
                out.push((format!("Pin hole Ø{}", s(&json!(d))), json!({"diameter": d})));
            }
        }
        k if k.starts_with("dowel_pin") => {
            if let Ok(d) = size.parse::<f64>() {
                out.push((format!("Pin hole Ø{} (ream to H7)", s(&json!(d))), json!({"diameter": d})));
            }
        }
        "shoulder_screw" => {
            if let (Ok(d), Some(t)) = (size.parse::<f64>(), num(&dims["thread"])) {
                out.push((format!("Tapped M{} for the thread", s(&json!(t))), json!({"thread": format!("M{}", s(&json!(t)))})));
                out.push((format!("Shoulder hole Ø{} (H8)", s(&json!(d))), json!({"diameter": d})));
            }
        }
        k if k.starts_with("circlip") || k == "e_clip" => {}
        _ => {}
    }
    if out.is_empty() && thread.starts_with('M') {
        let head = match key {
            "socket_head_cap_screw" | "low_head_cap" => Some("ISO 4762"),
            "button_head_cap_screw" | "button_flanged" => Some("ISO 7380-1"),
            "countersunk_socket_screw" => Some("ISO 10642"),
            _ => None,
        };
        let is_set = key.starts_with("set_screw");
        if !is_set {
            out.push((format!("Clearance {thread}"), json!({"clearance": thread})));
            if let Some(h) = head {
                let what = if h == "ISO 10642" { "countersink" } else { "counterbore" };
                out.push((format!("Clearance {thread} with {what} for the head"), json!({"clearance": thread, "head": h})));
            }
        }
        if !key.contains("nut") && !key.contains("washer") {
            out.push((format!("Tapped {thread}"), json!({"thread": thread})));
        }
    }
    out
}

fn cut_hole(app: &mut SolveApp, mut params: Value) {
    let items = picks(app);
    if items.is_empty() {
        return say(app, "Click the face where the hole goes first.", true);
    }
    if params.get("clearance").is_some() {
        params["fit"] = json!(FITS[st(app).fit.min(FITS.len() - 1)]);
    }
    let mut made = 0;
    let mut err = String::new();
    for it in items.iter() {
        let mut p = params.clone();
        p["position"] = it["point"].clone();
        match run(app, "solid.hole", p) {
            Ok(_) => made += 1,
            Err(e) => err = e,
        }
    }
    if err.is_empty() {
        say(app, format!("Cut {made} hole{}.", if made == 1 { "" } else { "s" }), false);
    } else {
        say(app, format!("Cut {made} of {}: {err}", items.len()), true);
    }
}

fn bom(app: &mut SolveApp) {
    let mut rows: Vec<Vec<String>> = Vec::new();
    let mut parts: Vec<String> = Vec::new();
    let mut bad = false;
    match run(app, "inspect.fastener_rationalize", json!({})) {
        Ok(r) => {
            rows.extend(
                r["skus"]
                    .as_array()
                    .into_iter()
                    .flatten()
                    .map(|k| vec![s(&k["count"]), s(&k["family"]).replace('_', " "), s(&k["size"]), s(&k["length"]), s(&k["thread"])]),
            );
            for c in r["consolidation_candidates"].as_array().into_iter().flatten().filter(|c| c["safe_verified"].as_bool() == Some(true)) {
                rows.push(vec![
                    String::new(),
                    format!("Could use {}", s(&c["to_sku"])),
                    String::new(),
                    String::new(),
                    format!("instead of {}", s(&c["from_sku"])),
                ]);
            }
            let total = r["total_fasteners"].as_u64().unwrap_or(0);
            parts.push(format!("{total} kernel fastener{}, {} different", if total == 1 { "" } else { "s" }, s(&r["unique_skus"])));
        }
        Err(e) => {
            bad = true;
            parts.push(format!("Could not count the kernel fasteners: {e}"));
        }
    }
    match run(app, "component.list", json!({})) {
        Ok(list) => {
            let step = step_rows(&st(app).families, &list);
            let n: usize = step.iter().filter_map(|r| r.first().and_then(|q| q.parse::<usize>().ok())).sum();
            parts.push(if n == 1 { "1 placed from a STEP file".to_owned() } else { format!("{n} placed from STEP files") });
            rows.extend(step);
        }
        Err(e) => {
            bad = true;
            parts.push(format!("could not list the components: {e}"));
        }
    }
    st(app).bom = rows;
    say(app, format!("{}.", parts.join("; ")), bad);
}

/// BOM rows (qty, fastener, size, length, "STEP file") for fasteners placed from the catalogue's STEP
/// files. Those go in as components named "<family name> <size> × <length>" (see `insert`), so a
/// component counts when its name starts with a built family's name followed by one of its sizes.
/// Kernel families are left out: `inspect.fastener_rationalize` counts them.
fn step_rows(families: &[Value], list: &Value) -> Vec<Vec<String>> {
    let mut counts: Vec<((String, String, String), usize)> = Vec::new();
    for c in list["components"].as_array().into_iter().flatten() {
        let n = c["occurrences"].as_array().map_or(0, Vec::len);
        let Some(name) = c["name"].as_str().filter(|_| n > 0) else { continue };
        let Some(key) = match_step_fastener(families, name) else { continue };
        match counts.iter_mut().find(|(k, _)| *k == key) {
            Some((_, q)) => *q += n,
            None => counts.push((key, n)),
        }
    }
    counts.into_iter().map(|((f, z, l), q)| vec![q.to_string(), f, z, l, "STEP file".to_owned()]).collect()
}

/// (family name, size, length) when `name` is a built fastener's component name.
fn match_step_fastener(families: &[Value], name: &str) -> Option<(String, String, String)> {
    let name = name.trim();
    // a repeated name may get " (2)" added
    let name = match name.rsplit_once(" (") {
        Some((head, tail)) if tail.strip_suffix(')').is_some_and(|d| !d.is_empty() && d.bytes().all(|b| b.is_ascii_digit())) => head,
        _ => name,
    };
    let mut best: Option<(String, String, String)> = None;
    for f in families.iter().filter(|f| f["kernel"].as_str().is_none_or(str::is_empty)) {
        let Some(fam) = f["name"].as_str().filter(|n| !n.is_empty()) else { continue };
        let Some(rest) = name.strip_prefix(fam).and_then(|r| r.strip_prefix(' ')) else { continue };
        let (size, tail) = rest.split_once(' ').unwrap_or((rest, ""));
        if !f["sizes"].as_array().into_iter().flatten().any(|z| s(&z["size"]) == size) {
            continue;
        }
        if best.as_ref().is_some_and(|(b, _, _)| b.len() >= fam.len()) {
            continue;
        }
        // the length is what follows the "×", whatever the separator came through as
        let length = tail.trim_start_matches(|ch: char| !ch.is_ascii_digit()).trim().to_owned();
        best = Some((fam.to_owned(), size.to_owned(), length));
    }
    best
}

#[cfg(test)]
mod tests {
    use super::*;

    fn fams() -> Vec<Value> {
        vec![
            json!({"name": "Hex nut", "kernel": "hex_nut", "sizes": [{"size": "M4"}]}),
            json!({"name": "Pan head screw", "kernel": null, "sizes": [{"size": "M2"}, {"size": "M3"}]}),
            json!({"name": "Pan head screw, cross recess", "kernel": "", "sizes": [{"size": "M2"}]}),
            json!({"name": "Heat-set brass insert", "sizes": [{"size": "M3"}]}),
        ]
    }

    #[test]
    fn step_fasteners_are_counted_by_their_component_names() {
        let list = json!({"components": [
            {"name": "Untitled", "occurrences": []},
            {"name": "Pan head screw, cross recess M2 × 6", "occurrences": [{"id": 2}]},
            {"name": "Pan head screw, cross recess M2 × 6", "occurrences": [{"id": 5}, {"id": 6}]},
            {"name": "Pan head screw M3 × 10 (2)", "occurrences": [{"id": 9}]},
            {"name": "Heat-set brass insert M3", "occurrences": [{"id": 11}]},
            {"name": "Hex nut M4", "occurrences": [{"id": 12}]},
            {"name": "Pan head screw M5 × 10", "occurrences": [{"id": 13}]},
            {"name": "Bracket", "occurrences": [{"id": 14}]},
        ]});
        let rows = step_rows(&fams(), &list);
        let want = |q: &str, f: &str, z: &str, l: &str| vec![q.to_owned(), f.to_owned(), z.to_owned(), l.to_owned(), "STEP file".to_owned()];
        assert_eq!(
            rows,
            vec![
                want("3", "Pan head screw, cross recess", "M2", "6"),
                want("1", "Pan head screw", "M3", "10"),
                want("1", "Heat-set brass insert", "M3", ""),
            ]
        );
    }
}
