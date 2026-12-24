//! The Motion and Make panels. Unlike the other engineering panels they need no engine: they run
//! the app's own commands on the open design.
//!
//! * Motion: the design's joints (`joint.list`), each driven live from a slider (`joint.drive`);
//!   a torque check that sweeps every moving joint through its range under gravity
//!   (`motion.simulate`) and names the smallest common motor that holds the peak with the safety
//!   factor; export as URDF (wrapped as a ROS 2 description package), MJCF or SDF (`file.export`).
//! * Make: printability of a body (bed fit, filament, rough time, overhangs, thin walls), the
//!   machining check (`inspect.machinability`), fit clearances for printed holes, and STL, 3MF and
//!   STEP export.
use std::path::PathBuf;

use serde_json::{Value, json};

use crate::SolveApp;
use crate::ui_kit;

#[derive(Clone, Default)]
struct Joint {
    id: i64,
    name: String,
    kind: String,
    value: f64,
    unit: String,
    limits: Option<(f64, f64)>,
}

#[derive(Default)]
pub struct State {
    joints: Vec<Joint>,
    picked_joint: Option<String>,
    move_time: String,
    sf: String,
    torque: Vec<[String; 5]>,
    motion_status: (String, bool),
    robot_name: String,
    export_dir: String,
    loaded: bool,
    tab_motion: usize,
    tab_make: usize,
    bodies: Vec<String>,
    picked_body: Option<String>,
    printer: usize,
    material: usize,
    infill: String,
    walls: String,
    nozzle: String,
    checks: Vec<[String; 3]>,
    make_status: (String, bool),
    overhang_on: bool,
    thin_on: bool,
    nominal: String,
}

/// (name, bed x, y, z mm, flow mm³/s)
const PRINTERS: &[(&str, f64, f64, f64, f64)] = &[
    ("Bambu Lab A1 mini", 180.0, 180.0, 180.0, 15.0),
    ("Bambu Lab A1 / P1S / X1C", 256.0, 256.0, 256.0, 20.0),
    ("Prusa MK4 / MK4S", 250.0, 210.0, 220.0, 15.0),
    ("Prusa MINI+", 180.0, 180.0, 180.0, 10.0),
    ("Creality Ender-3 V3", 220.0, 220.0, 250.0, 15.0),
    ("Creality K1", 220.0, 220.0, 250.0, 20.0),
    ("Voron 2.4 (350)", 350.0, 350.0, 340.0, 25.0),
    ("Elegoo Neptune 4 Pro", 225.0, 225.0, 265.0, 18.0),
];
/// (name, density g/cm³)
const MATERIALS: &[(&str, f64)] =
    &[("PLA", 1.24), ("PETG", 1.27), ("ABS", 1.04), ("ASA", 1.07), ("TPU 95A", 1.21), ("Nylon (PA12)", 1.01), ("PC", 1.20), ("PA-CF", 1.17)];
/// (motor, holding torque N·m, note)
const MOTORS: &[(&str, f64)] = &[
    ("SG90 micro servo", 0.18),
    ("MG90S metal micro servo", 0.22),
    ("MG996R servo", 1.0),
    ("DS3218 20 kg servo", 1.9),
    ("NEMA 17 (40 mm) stepper", 0.45),
    ("NEMA 17 + 5.18:1 planetary", 2.0),
    ("NEMA 23 (56 mm) stepper", 1.26),
    ("NEMA 17 + 19:1 planetary", 6.0),
    ("NEMA 23 + 10:1 planetary", 10.0),
    ("NEMA 23 + 50:1 planetary", 40.0),
];

fn s(v: &str, d: &str) -> String {
    if v.trim().is_empty() { d.to_owned() } else { v.trim().to_owned() }
}

fn num(v: &str, d: f64) -> f64 {
    v.trim().parse::<f64>().ok().filter(|x| x.is_finite()).unwrap_or(d)
}

fn st(app: &mut SolveApp) -> &mut State {
    &mut app.mechatronics.ui.native
}

fn exports_dir(app: &SolveApp) -> PathBuf {
    let set = app.mechatronics.ui.native.export_dir.trim();
    if !set.is_empty() {
        return PathBuf::from(set);
    }
    let home = std::env::var_os(if cfg!(windows) { "USERPROFILE" } else { "HOME" }).map(PathBuf::from).unwrap_or_default();
    let name: String = app.session.doc.name.chars().map(|c| if c.is_alphanumeric() || c == '-' || c == '_' { c } else { '_' }).collect();
    home.join("mstudio-team").join("exports").join(if name.is_empty() { "design".into() } else { name })
}

fn run(app: &mut SolveApp, command: &str, params: Value) -> Result<Value, String> {
    crate::control::execute(app, command, params)
}

// ------------------------------------------------------------------------------------------ motion

pub fn refresh_joints(app: &mut SolveApp) {
    match run(app, "joint.list", json!({"moving_only": true, "quiet": true})) {
        Ok(v) => {
            let mut joints = Vec::new();
            for j in v["joints"].as_array().into_iter().flatten() {
                if j["suppressed"].as_bool() == Some(true) {
                    continue;
                }
                let first = &j["values"][0];
                let limits = first["limits"].as_array().and_then(|l| Some((l.first()?.as_f64()?, l.get(1)?.as_f64()?)));
                joints.push(Joint {
                    id: j["id"].as_i64().unwrap_or_default(),
                    name: j["name"].as_str().unwrap_or("joint").to_owned(),
                    kind: j["type"].as_str().unwrap_or("").to_owned(),
                    value: first["value"].as_f64().unwrap_or(0.0),
                    unit: first["unit"].as_str().unwrap_or("").to_owned(),
                    limits,
                });
            }
            let n = joints.len();
            let state = st(app);
            state.joints = joints;
            state.motion_status = if n == 0 {
                ("No moving joints yet. In Assemble, join parts with revolute or slider joints, then Refresh.".into(), true)
            } else {
                (format!("{n} moving joints. Pick one to drive it, or run the torque check."), false)
            };
        }
        Err(e) => st(app).motion_status = (format!("Could not read the joints: {e}"), true),
    }
    st(app).loaded = true;
}

fn drive(app: &mut SolveApp, joint: &str, value: f64) {
    if let Err(e) = run(app, "joint.drive", json!({"joint": joint, "value": value, "continuous": true, "quiet": true})) {
        st(app).motion_status = (format!("{joint}: {e}"), true);
    }
}

/// Sweep each moving joint through its range (or ±90°/±50 mm) under gravity and size its motor.
pub fn torque_check(app: &mut SolveApp) {
    if !st(app).loaded {
        refresh_joints(app);
    }
    let joints = st(app).joints.clone();
    let time = num(&st(app).move_time, 1.0).clamp(0.05, 60.0);
    let sf = num(&st(app).sf, 2.0).clamp(1.0, 10.0);
    let mut rows = Vec::new();
    let mut failed = None;
    for j in &joints {
        let angular = j.unit == "deg";
        let (lo, hi) = j.limits.unwrap_or(if angular { (j.value - 90.0, j.value + 90.0) } else { (j.value - 50.0, j.value + 50.0) });
        let drives = json!([{"joint": j.id, "profile": {"type": "cycloidal", "from": j.value, "to": hi, "start": 0.0, "duration": time / 2.0}},
        ]);
        let mut peak_e: f64 = 0.0;
        let mut peak_v: f64 = 0.0;
        let mut peak_p: f64 = 0.0;
        for (from, to) in [(j.value, hi), (hi, lo)] {
            let mut d = drives.clone();
            d[0]["profile"] = json!({"type": "cycloidal", "from": from, "to": to, "start": 0.0, "duration": time / 2.0});
            match run(app, "motion.simulate", json!({"duration": time / 2.0, "drives": d, "output_interval": time / 80.0})) {
                Ok(v) => {
                    for sample in v["samples"].as_array().into_iter().flatten() {
                        for dr in sample["drives"].as_array().into_iter().flatten() {
                            peak_e = peak_e.max(dr["effort"].as_f64().unwrap_or(0.0).abs());
                            peak_v = peak_v.max(dr["velocity"].as_f64().unwrap_or(0.0).abs());
                            peak_p = peak_p.max(dr["power_w"].as_f64().unwrap_or(0.0).abs());
                        }
                    }
                }
                Err(e) => {
                    failed = Some(format!("{}: {e}", j.name));
                    break;
                }
            }
        }
        // Back to where it was.
        let _ = run(app, "joint.drive", json!({"joint": j.id, "value": j.value, "quiet": true}));
        let need = peak_e * sf;
        let motor = if angular {
            MOTORS
                .iter()
                .find(|(_, t)| *t >= need)
                .map_or("over 40 N·m: a geared servo motor or a cycloidal drive".to_owned(), |(m, t)| format!("{m} ({t} N·m)"))
        } else {
            format!("linear axis: {:.0} N needed", need)
        };
        let (eu, vu) = if angular { ("N·m", "°/s") } else { ("N", "mm/s") };
        rows.push([j.name.clone(), format!("{peak_e:.3} {eu}"), format!("{peak_v:.0} {vu}"), format!("{peak_p:.1} W"), motor]);
    }
    let state = st(app);
    state.torque = rows;
    state.motion_status = match failed {
        Some(e) => (format!("The torque check stopped: {e}"), true),
        None if joints.is_empty() => ("No moving joints to check.".into(), true),
        None => (format!("Each joint swept end to end in {time} s under gravity; motors chosen for {sf} × the peak."), false),
    };
    st(app).tab_motion = 1;
}

/// URDF (as a ROS 2 description package), MJCF or SDF of the whole design.
pub fn export_robot(app: &mut SolveApp, format: &str) {
    let name: String = {
        let doc = app.session.doc.name.clone();
        let raw = s(&app.mechatronics.ui.native.robot_name, &doc);
        let n: String = raw.to_lowercase().chars().map(|c| if c.is_ascii_alphanumeric() { c } else { '_' }).collect();
        if n.trim_matches('_').is_empty() { "robot".into() } else { n.trim_matches('_').to_owned() }
    };
    let base = exports_dir(app);
    let result = (|| -> Result<String, String> {
        match format {
            "urdf" => {
                let pkg = base.join(format!("{name}_description"));
                let urdf_dir = pkg.join("urdf");
                std::fs::create_dir_all(&urdf_dir).map_err(|e| e.to_string())?;
                std::fs::create_dir_all(pkg.join("launch")).map_err(|e| e.to_string())?;
                let urdf = urdf_dir.join(format!("{name}.urdf"));
                run(
                    app,
                    "file.export",
                    json!({"path": urdf.to_string_lossy(), "format": "urdf", "mesh_prefix": format!("package://{name}_description/urdf/"),
                           "pose": "reference"}),
                )?;
                write_ros_package(&pkg, &name).map_err(|e| e.to_string())?;
                Ok(format!(
                    "ROS 2 package {name}_description written to {}. Build it with colcon, then: ros2 launch {name}_description display.launch.py",
                    pkg.display()
                ))
            }
            other => {
                std::fs::create_dir_all(&base).map_err(|e| e.to_string())?;
                let ext = if other == "mjcf" { "xml" } else { "sdf" };
                let dir = base.join(format!("{name}_{other}"));
                std::fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
                let path = dir.join(format!("{name}.{ext}"));
                run(app, "file.export", json!({"path": path.to_string_lossy(), "format": other, "pose": "reference"}))?;
                Ok(format!("{} written to {}", other.to_uppercase(), path.display()))
            }
        }
    })();
    st(app).motion_status = match result {
        Ok(m) => (m, false),
        Err(e) => (format!("Export failed: {e}"), true),
    };
}

fn write_ros_package(pkg: &std::path::Path, name: &str) -> std::io::Result<()> {
    let pkgname = format!("{name}_description");
    std::fs::write(
        pkg.join("package.xml"),
        format!(
            r#"<?xml version="1.0"?>
<package format="3">
  <name>{pkgname}</name>
  <version>0.1.0</version>
  <description>Robot description of {name}, exported from Mechatronics Studio.</description>
  <maintainer email="you@example.com">you</maintainer>
  <license>Apache-2.0</license>
  <buildtool_depend>ament_cmake</buildtool_depend>
  <exec_depend>robot_state_publisher</exec_depend>
  <exec_depend>joint_state_publisher_gui</exec_depend>
  <exec_depend>rviz2</exec_depend>
  <exec_depend>xacro</exec_depend>
  <export><build_type>ament_cmake</build_type></export>
</package>
"#
        ),
    )?;
    std::fs::write(
        pkg.join("CMakeLists.txt"),
        format!(
            "cmake_minimum_required(VERSION 3.8)\nproject({pkgname})\nfind_package(ament_cmake REQUIRED)\ninstall(DIRECTORY urdf launch DESTINATION share/${{PROJECT_NAME}})\nament_package()\n"
        ),
    )?;
    std::fs::write(
        pkg.join("launch").join("display.launch.py"),
        format!(
            r#"import os
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch_ros.actions import Node


def generate_launch_description():
    share = get_package_share_directory("{pkgname}")
    with open(os.path.join(share, "urdf", "{name}.urdf")) as f:
        robot = f.read()
    return LaunchDescription([
        Node(package="robot_state_publisher", executable="robot_state_publisher", parameters=[{{"robot_description": robot}}]),
        Node(package="joint_state_publisher_gui", executable="joint_state_publisher_gui"),
        Node(package="rviz2", executable="rviz2"),
    ])
"#
        ),
    )?;
    Ok(())
}

pub fn motion(app: &mut SolveApp, ui: &mut egui::Ui) {
    if !st(app).loaded {
        refresh_joints(app);
    }
    let mut action = None;
    ui.horizontal_wrapped(|ui| {
        if ui_kit::button(ui, "Torque check", ui_kit::Button::Primary).clicked() {
            action = Some("torque");
        }
        if ui_kit::button(ui, "Export URDF (ROS 2)", ui_kit::Button::Normal).clicked() {
            action = Some("urdf");
        }
        if ui_kit::button(ui, "MJCF", ui_kit::Button::Normal).clicked() {
            action = Some("mjcf");
        }
        if ui_kit::button(ui, "SDF", ui_kit::Button::Normal).clicked() {
            action = Some("sdf");
        }
        if ui_kit::button(ui, "Refresh", ui_kit::Button::Ghost).clicked() {
            action = Some("refresh");
        }
    });
    match action {
        Some("torque") => torque_check(app),
        Some("refresh") => refresh_joints(app),
        Some(f) => export_robot(app, f),
        None => {}
    }
    let (msg, bad) = st(app).motion_status.clone();
    if !msg.is_empty() {
        ui_kit::text(ui, &msg, ui_kit::Text::Report("mech-motion-status", bad));
    }
    let mut tab = st(app).tab_motion;
    ui.push_id("mech-motion-tabs", |ui| ui_kit::segmented(ui, &mut tab, &["Joints", "Torque", "Export"], Default::default()));
    st(app).tab_motion = tab;
    match tab {
        0 => {
            let joints = st(app).joints.clone();
            let picked = st(app).picked_joint.clone();
            let cols = [
                ui_kit::Column::new("Joint", 0.0),
                ui_kit::Column::new("Type", 0.0),
                ui_kit::Column::new("Value", 0.0),
                ui_kit::Column::new("Range", 1.0).flex(),
            ];
            let mut clicked = None;
            ui_kit::table_custom(ui, "mech-motion-joints", &cols, "No moving joints.", |ui, t| {
                t.headers(ui, |_, _| false);
                for j in &joints {
                    let range = j.limits.map_or("free".to_owned(), |(a, b)| format!("{a:.0} … {b:.0} {}", j.unit));
                    let r = t.row(ui, &j.name, picked.as_deref() == Some(j.name.as_str()), |cells| {
                        cells.cell(|ui| ui_kit::text(ui, &j.name, ui_kit::Text::Cell));
                        cells.cell(|ui| ui_kit::text(ui, &j.kind, ui_kit::Text::Cell));
                        cells.cell(|ui| ui_kit::text(ui, &format!("{:.1} {}", j.value, j.unit), ui_kit::Text::Cell));
                        cells.cell(|ui| ui_kit::text(ui, &range, ui_kit::Text::Cell));
                    });
                    if r.clicked() {
                        clicked = Some(j.name.clone());
                    }
                }
            });
            if clicked.is_some() {
                st(app).picked_joint = clicked;
            }
            if let Some(name) = st(app).picked_joint.clone()
                && let Some(index) = st(app).joints.iter().position(|j| j.name == name)
            {
                let j = st(app).joints[index].clone();
                let angular = j.unit == "deg";
                let (lo, hi) = j.limits.unwrap_or(if angular { (-180.0, 180.0) } else { (j.value - 100.0, j.value + 100.0) });
                let mut v = j.value;
                ui.add_space(6.0);
                ui_kit::text(ui, &format!("Drive {name}"), ui_kit::Text::Heading("mech-drive"));
                let format: fn(f64) -> String = if angular { |v| format!("{v:.1} deg") } else { |v| format!("{v:.2} mm") };
                let changed = ui_kit::slider(ui, &mut v, lo..=hi, ui_kit::Slider { format, ..Default::default() }).changed();
                if changed {
                    st(app).joints[index].value = v;
                    drive(app, &name, v);
                }
            }
        }
        1 => {
            kv(app, ui, "Move time (s)", |s| &mut s.move_time, "1.0");
            kv(app, ui, "Safety factor", |s| &mut s.sf, "2");
            let rows = st(app).torque.clone();
            let cols = [
                ui_kit::Column::new("Joint", 0.0),
                ui_kit::Column::new("Peak torque", 0.0),
                ui_kit::Column::new("Peak speed", 0.0),
                ui_kit::Column::new("Power", 0.0),
                ui_kit::Column::new("Motor", 1.0).flex(),
            ];
            ui_kit::table_custom(ui, "mech-motion-torque", &cols, "Press Torque check.", |ui, t| {
                t.headers(ui, |_, _| false);
                for r in &rows {
                    t.row(ui, &r[0], false, |cells| {
                        for c in r {
                            cells.cell(|ui| ui_kit::text(ui, c, ui_kit::Text::Cell));
                        }
                    });
                }
            });
            ui_kit::text(
                ui,
                "Peaks include gravity and the inertia of the parts the joint carries, as modelled (give parts their material for real masses). Add the payload as a part.",
                ui_kit::Text::Note("mech-torque-note"),
            );
        }
        _ => {
            kv(app, ui, "Robot name", |s| &mut s.robot_name, "");
            let default = exports_dir(app).display().to_string();
            kv(app, ui, "Export folder", |s| &mut s.export_dir, &default);
            ui_kit::text(
                ui,
                "URDF writes a ROS 2 description package (package.xml, CMakeLists.txt, urdf/ with the meshes, launch/display.launch.py for RViz). Joints, limits and masses come from the assembly.",
                ui_kit::Text::Note("mech-urdf-note"),
            );
        }
    }
}

/// A labelled text field bound to a field of [`State`].
fn kv(app: &mut SolveApp, ui: &mut egui::Ui, label: &str, field: impl Fn(&mut State) -> &mut String, hint: &str) {
    ui.horizontal(|ui| {
        ui.add_sized([130.0, 20.0], egui::Label::new(label).truncate());
        let value = field(st(app));
        ui_kit::text_field(ui, value, hint);
    });
}

// ------------------------------------------------------------------------------------------ make

fn refresh_bodies(app: &mut SolveApp) {
    if let Ok(v) = run(app, "document.inspect", json!({})) {
        let bodies: Vec<String> = v["bodies"]
            .as_array()
            .into_iter()
            .flatten()
            .filter(|b| b["visible"].as_bool() != Some(false))
            .filter_map(|b| b["name"].as_str().map(str::to_owned))
            .collect();
        let state = st(app);
        if state.picked_body.as_ref().is_none_or(|p| !bodies.contains(p)) {
            state.picked_body = bodies.first().cloned();
        }
        state.bodies = bodies;
    }
}

pub fn print_check(app: &mut SolveApp) {
    refresh_bodies(app);
    let Some(body) = st(app).picked_body.clone() else {
        st(app).make_status = ("No body in the design to check.".into(), true);
        return;
    };
    let (pname, bx, by, bz, flow) = PRINTERS[st(app).printer.min(PRINTERS.len() - 1)];
    let (mname, density) = MATERIALS[st(app).material.min(MATERIALS.len() - 1)];
    let infill = num(&st(app).infill, 15.0).clamp(0.0, 100.0) / 100.0;
    let walls = num(&st(app).walls, 2.0).clamp(1.0, 10.0);
    let nozzle = num(&st(app).nozzle, 0.4).clamp(0.1, 1.2);
    let mut rows: Vec<[String; 3]> = Vec::new();
    match run(app, "inspect.measure", json!({"bodies": [body]})) {
        Ok(v) => {
            let b = &v["bodies"][0];
            let lo: Vec<f64> = b["bbox"]["min"].as_array().into_iter().flatten().filter_map(Value::as_f64).collect();
            let hi: Vec<f64> = b["bbox"]["max"].as_array().into_iter().flatten().filter_map(Value::as_f64).collect();
            if lo.len() == 3 && hi.len() == 3 {
                let size = [hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]];
                let mut dims = size;
                let mut bed = [bx, by];
                dims[..2].sort_by(f64::total_cmp);
                bed.sort_by(f64::total_cmp);
                let fits = dims[0] <= bed[0] && dims[1] <= bed[1] && dims[2] <= bz;
                rows.push([
                    "Fits the bed".into(),
                    format!("{:.0} × {:.0} × {:.0} mm on {bx:.0} × {by:.0} × {bz:.0}", size[0], size[1], size[2]),
                    if fits { "OK".into() } else { "Too big: split it or turn it".into() },
                ]);
            }
            let volume = b["volume_mm3"].as_f64().unwrap_or(0.0);
            let area = b["area_mm2"].as_f64().unwrap_or(0.0);
            let shell = (area * walls * nozzle * 1.05).min(volume);
            let printed = shell + (volume - shell).max(0.0) * infill;
            let grams = printed * density / 1000.0;
            let metres = printed / (std::f64::consts::PI * 0.875 * 0.875) / 1000.0;
            let hours = printed / flow / 3600.0 * 1.6 + 0.1;
            rows.push(["Filament".into(), format!("{grams:.0} g of {mname} ({metres:.1} m of 1.75 mm)"), "estimate".into()]);
            rows.push([
                "Print time".into(),
                format!("about {:.0} h {:02.0} min on the {pname}", hours.floor(), (hours.fract() * 60.0).round()),
                "rough".into(),
            ]);
        }
        Err(e) => rows.push(["Measure".into(), e, "failed".into()]),
    }
    match run(app, "inspect.machinability", json!({"bodies": [body], "min_wall_mm": (2.0 * nozzle)})) {
        Ok(v) => {
            let findings = flatten_findings(&v);
            rows.push([
                format!("Thin walls / sharp corners (< {:.1} mm)", 2.0 * nozzle),
                if findings.is_empty() { "none found".into() } else { findings.join("; ") },
                if findings.is_empty() { "OK".into() } else { "check".into() },
            ]);
        }
        Err(e) => rows.push(["Wall check".into(), e, "skipped".into()]),
    }
    let state = st(app);
    state.checks = rows;
    state.make_status = (format!("{body} checked for the {pname} in {mname}. Show overhangs colours faces past 45° in the view."), false);
}

fn flatten_findings(v: &Value) -> Vec<String> {
    let mut out = Vec::new();
    if let Some(map) = v.as_object() {
        for (k, x) in map {
            if let Some(list) = x.as_array()
                && !list.is_empty()
                && !matches!(k.as_str(), "param_warnings" | "setups" | "bodies_checked")
            {
                let sample =
                    list.iter().take(3).filter_map(|i| i.get("message").or_else(|| i.get("kind")).and_then(Value::as_str)).collect::<Vec<_>>();
                out.push(if sample.is_empty() {
                    format!("{} {}", list.len(), k.replace('_', " "))
                } else {
                    format!("{} {}: {}", list.len(), k.replace('_', " "), sample.join(", "))
                });
            }
        }
    }
    out
}

fn cnc_check(app: &mut SolveApp) {
    refresh_bodies(app);
    let Some(body) = st(app).picked_body.clone() else { return };
    let rows = match run(app, "inspect.machinability", json!({"bodies": [body], "machine": "3axis", "tool_diameters_mm": [2, 3, 4, 6, 8, 10, 12]})) {
        Ok(v) => {
            let f = flatten_findings(&v);
            if f.is_empty() {
                vec![["3-axis milling".into(), "every face reachable, no corner tighter than the tools".into(), "OK".into()]]
            } else {
                f.into_iter().map(|x| ["3-axis milling".into(), x, "check".into()]).collect()
            }
        }
        Err(e) => vec![["3-axis milling".into(), e, "failed".into()]],
    };
    let state = st(app);
    state.checks = rows;
    state.make_status = (format!("{body}: machining check with 2–12 mm cutters, one setup from the top."), false);
}

pub fn export_body(app: &mut SolveApp, format: &str) {
    refresh_bodies(app);
    let Some(body) = st(app).picked_body.clone() else {
        st(app).make_status = ("No body to export.".into(), true);
        return;
    };
    let dir = exports_dir(app).join(if format == "step" { "step" } else { "print" });
    let file: String = body.chars().map(|c| if c.is_alphanumeric() || c == '-' { c } else { '_' }).collect();
    let path = dir.join(format!("{file}.{format}"));
    let r = std::fs::create_dir_all(&dir).map_err(|e| e.to_string()).and_then(|_| {
        let mut p = json!({"path": path.to_string_lossy(), "format": format, "bodies": [body]});
        if format != "step" {
            p["lay_on_print_faces"] = json!(true);
            p["quality"] = json!("fine");
        }
        run(app, "file.export", p)
    });
    st(app).make_status = match r {
        Ok(_) => (format!("Written {}", path.display()), false),
        Err(e) => (format!("Export failed: {e}"), true),
    };
}

pub fn make(app: &mut SolveApp, ui: &mut egui::Ui) {
    if st(app).bodies.is_empty() {
        refresh_bodies(app);
    }
    let mut action = None;
    ui.horizontal_wrapped(|ui| {
        for (label, id, style) in [
            ("Check print", "check", ui_kit::Button::Primary),
            ("Overhangs", "overhang", ui_kit::Button::Normal),
            ("Thin walls", "thin", ui_kit::Button::Normal),
            ("CNC check", "cnc", ui_kit::Button::Normal),
            ("STL", "stl", ui_kit::Button::Normal),
            ("3MF", "3mf", ui_kit::Button::Normal),
            ("STEP", "step", ui_kit::Button::Normal),
        ] {
            if ui_kit::button(ui, label, style).clicked() {
                action = Some(id);
            }
        }
    });
    let nozzle = num(&st(app).nozzle, 0.4);
    match action {
        Some("check") => print_check(app),
        Some("cnc") => cnc_check(app),
        Some("overhang") => {
            let on = !st(app).overhang_on;
            let r = if on { run(app, "inspect.overhang", json!({"angle": 45})) } else { run(app, "inspect.overhang", json!({"clear": true})) };
            st(app).overhang_on = on && r.is_ok();
            st(app).make_status = match r {
                Ok(_) if on => ("Faces steeper than 45° from vertical are coloured: they need support, or turn the part.".into(), false),
                Ok(_) => ("Overhang colours off.".into(), false),
                Err(e) => (e, true),
            };
        }
        Some("thin") => {
            let on = !st(app).thin_on;
            let r =
                if on { run(app, "inspect.thickness", json!({"min": 2.0 * nozzle})) } else { run(app, "inspect.thickness", json!({"clear": true})) };
            st(app).thin_on = on && r.is_ok();
            st(app).make_status = match r {
                Ok(_) if on => (format!("Walls under {:.1} mm (two lines of a {nozzle} mm nozzle) are coloured.", 2.0 * nozzle), false),
                Ok(_) => ("Wall thickness colours off.".into(), false),
                Err(e) => (e, true),
            };
        }
        Some(f) => export_body(app, f),
        None => {}
    }
    let (msg, bad) = st(app).make_status.clone();
    if !msg.is_empty() {
        ui_kit::text(ui, &msg, ui_kit::Text::Report("mech-make-status", bad));
    }
    let mut tab = st(app).tab_make;
    ui.push_id("mech-make-tabs", |ui| ui_kit::segmented(ui, &mut tab, &["Part", "Results", "Fits"], Default::default()));
    st(app).tab_make = tab;
    match tab {
        0 => {
            let bodies = st(app).bodies.clone();
            let mut b = st(app).picked_body.as_ref().and_then(|p| bodies.iter().position(|x| x == p)).unwrap_or(0);
            let names: Vec<&str> = bodies.iter().map(String::as_str).collect();
            row(ui, "Body", |ui| {
                ui_kit::dropdown(ui, "mech-make-body", &mut b, if names.is_empty() { &["(no bodies)"] } else { &names });
            });
            if let Some(x) = bodies.get(b) {
                st(app).picked_body = Some(x.clone());
            }
            let printers: Vec<&str> = PRINTERS.iter().map(|p| p.0).collect();
            let mut pi = st(app).printer;
            row(ui, "Printer", |ui| {
                ui_kit::dropdown(ui, "mech-make-printer", &mut pi, &printers);
            });
            st(app).printer = pi;
            let mats: Vec<&str> = MATERIALS.iter().map(|m| m.0).collect();
            let mut mi = st(app).material;
            row(ui, "Material", |ui| {
                ui_kit::dropdown(ui, "mech-make-material", &mut mi, &mats);
            });
            st(app).material = mi;
            kv(app, ui, "Infill (%)", |s| &mut s.infill, "15");
            kv(app, ui, "Walls", |s| &mut s.walls, "2");
            kv(app, ui, "Nozzle (mm)", |s| &mut s.nozzle, "0.4");
            let dir = exports_dir(app).display().to_string();
            kv(app, ui, "Export folder", |s| &mut s.export_dir, &dir);
        }
        1 => {
            let rows = st(app).checks.clone();
            let cols = [ui_kit::Column::new("Check", 0.0), ui_kit::Column::new("Result", 1.0).flex(), ui_kit::Column::new("Verdict", 0.0)];
            ui_kit::table_custom(ui, "mech-make-results", &cols, "Press Check print or CNC check.", |ui, t| {
                t.headers(ui, |_, _| false);
                for (i, r) in rows.iter().enumerate() {
                    t.row(ui, &i.to_string(), false, |cells| {
                        for c in r {
                            cells.cell(|ui| ui_kit::text(ui, c, ui_kit::Text::Cell));
                        }
                    });
                }
            });
        }
        _ => {
            kv(app, ui, "Nominal size (mm)", |s| &mut s.nominal, "8");
            let d = num(&st(app).nominal, 8.0);
            let rows = [
                ("Press fit (pin into printed hole)", -0.05, 0.10),
                ("Snug / location", 0.10, 0.20),
                ("Sliding fit", 0.25, 0.35),
                ("Free running (shaft turns)", 0.40, 0.50),
                ("Bolt clearance (ISO 273 medium)", 0.40, 1.00),
            ];
            let cols =
                [ui_kit::Column::new("Fit", 1.0).flex(), ui_kit::Column::new("Print the hole", 0.0), ui_kit::Column::new("Print a shaft", 0.0)];
            ui_kit::table_custom(ui, "mech-make-fits", &cols, "", |ui, t| {
                t.headers(ui, |_, _| false);
                for (name, lo, hi) in rows {
                    t.row(ui, name, false, |cells| {
                        cells.cell(|ui| ui_kit::text(ui, name, ui_kit::Text::Cell));
                        cells.cell(|ui| ui_kit::text(ui, &format!("Ø{:.2}–{:.2}", d + lo, d + hi), ui_kit::Text::Cell));
                        cells.cell(|ui| ui_kit::text(ui, &format!("Ø{:.2}–{:.2}", d - hi, d - lo), ui_kit::Text::Cell));
                    });
                }
            });
            ui_kit::text(
                ui,
                "Clearances for a tuned FDM printer with a 0.4 mm nozzle. Print a test coupon once and shift the table by what you measure. For machined parts use Calculate › iso_fit.",
                ui_kit::Text::Note("mech-fit-note"),
            );
        }
    }
}

fn row(ui: &mut egui::Ui, label: &str, add: impl FnOnce(&mut egui::Ui)) {
    ui.horizontal(|ui| {
        ui.add_sized([130.0, 20.0], egui::Label::new(label).truncate());
        add(ui);
    });
}
