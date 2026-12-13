//! The Sim prep panel: pre-processing for simulation, the work an ANSA user does before a solver
//! runs. Mesh a part (solid tets, hex-dominant, shell quads), check the mesh against quality
//! limits and repair it, add connections (bolts, spot welds, contacts), constraints and load cases,
//! write CalculiX/Abaqus, Nastran or LS-DYNA decks, solve with CalculiX, and morph the mesh.
//!
//! The engine does the work (`workbench/preproc.py`, Gmsh as its own process); this draws the
//! controls with the shared panel helpers.
use crate::SolveApp;
use crate::mech_panels::{Panel, buttons, choice, data, field, heading, press, status, table, tabs};
use crate::ui_kit;

const P: Panel = Panel::Prep;
const KINDS: &[&str] = &["solid_tet10", "solid_tet4", "solid_hex", "shell_quad", "shell_tri"];
const MATERIALS: &[&str] = &[
    "steel",
    "stainless_304",
    "al6061_t6",
    "al7075_t6",
    "titanium_6al4v",
    "pla",
    "petg",
    "abs",
    "nylon_pa12",
    "pc",
    "cfrp_quasi_iso",
    "fr4",
];
const FIX: &[&str] = &["all", "xyz", "x", "y", "z", "xy", "xz", "yz"];
const LOADS: &[&str] = &["force", "pressure", "gravity"];
const CONNECTIONS: &[&str] = &["bolt", "spot", "contact"];
const YES_NO: &[&str] = &["yes", "no"];

fn note(ui: &mut egui::Ui, text: &str) {
    ui_kit::text(ui, text, ui_kit::Text::Note("mech-prep-note"));
}

fn run(app: &mut SolveApp, list: &[(&str, &'static str)], primary: Option<&str>, ui: &mut egui::Ui) {
    if let Some(entry) = buttons(ui, list, primary) {
        press(app, P, entry);
    }
}

pub fn draw(app: &mut SolveApp, ui: &mut egui::Ui) {
    run(app, &[("Mesh", "prep-mesh"), ("Show in model", "prep-show"), ("Remove mesh", "prep-clear"), ("Refresh parts", "sync")], Some("prep-mesh"), ui);
    let d = data(app, P);
    status(ui, &d);
    let summary = d.get("/mesh/summary").to_owned();
    if !summary.is_empty() {
        note(ui, &summary);
    }
    match tabs(app, ui, P, &["Mesh", "Quality", "Connections", "Loads", "Solve", "Morph"]) {
        0 => mesh(app, ui),
        1 => quality(app, ui),
        2 => connections(app, ui),
        3 => loads(app, ui),
        4 => solve(app, ui),
        _ => morph(app, ui),
    }
}

fn mesh(app: &mut SolveApp, ui: &mut egui::Ui) {
    heading(ui, "Part to mesh");
    table(app, ui, P, "/bodies", &[("name", "Body")], "No bodies yet: press Refresh parts.", true);
    heading(ui, "Mesh");
    choice(app, ui, P, "Element type", "/prep/kind", KINDS);
    field(app, ui, P, "Element size (mm, 0 = auto)", "/prep/size", true);
    field(app, ui, P, "Smallest size (mm, 0 = auto)", "/prep/min_size", true);
    field(app, ui, P, "Elements per circle", "/prep/curvature", true);
    choice(app, ui, P, "Optimise", "/prep/optimise", YES_NO);
    table(app, ui, P, "/kinds", &[("label", "What each type is for")], "", true);
    note(ui, "Shell meshes need sheet or surface bodies (Surface › Midsurface turns a thin solid into one).");
}

fn quality(app: &mut SolveApp, ui: &mut egui::Ui) {
    run(app, &[("Check again", "prep-requality"), ("Repair (remesh, optimise, smooth)", "prep-repair")], None, ui);
    let d = data(app, P);
    let s = d.get("/quality/summary").to_owned();
    note(ui, if s.is_empty() { "Mesh a part to see its quality." } else { &s });
    heading(ui, "Limits");
    field(app, ui, P, "Aspect ratio, most", "/prep/aspect", true);
    field(app, ui, P, "Angle, least (°)", "/prep/min_angle", true);
    field(app, ui, P, "Angle, most (°)", "/prep/max_angle", true);
    field(app, ui, P, "Skew, most (°)", "/prep/skew", true);
    field(app, ui, P, "Warp, most (°)", "/prep/warp", true);
    field(app, ui, P, "Jacobian, least", "/prep/jacobian", true);
    field(app, ui, P, "Tet gamma, least", "/prep/gamma", true);
    heading(ui, "Metrics");
    table(
        app,
        ui,
        P,
        "/qsummary",
        &[("metric", "Metric"), ("min", "Least"), ("mean", "Mean"), ("max", "Most"), ("limit", "Limit")],
        "No mesh yet.",
        false,
    );
    heading(ui, "Failures");
    table(app, ui, P, "/qreasons", &[("reason", "Reason"), ("count", "Elements")], "None.", false);
    heading(ui, "Worst elements");
    table(app, ui, P, "/worst", &[("element", "Element"), ("type", "Type"), ("why", "Fails"), ("at", "At (mm)")], "None.", true);
}

fn connections(app: &mut SolveApp, ui: &mut egui::Ui) {
    run(app, &[("Add", "prep-conn-add"), ("Use selected point", "prep-conn-pick"), ("Delete", "prep-conn-del")], Some("prep-conn-add"), ui);
    choice(app, ui, P, "Type", "/prep/conn_type", CONNECTIONS);
    field(app, ui, P, "A", "/prep/conn_a", false);
    field(app, ui, P, "B", "/prep/conn_b", false);
    field(app, ui, P, "Diameter (mm)", "/prep/conn_size", true);
    field(app, ui, P, "Friction (contact)", "/prep/conn_friction", true);
    note(
        ui,
        "Bolt: head point in A, nut point in B; each end becomes a rigid spider joined by a beam. Spot weld: points in A \
         ('x y z; x y z'). Contact: two face selectors (x_min, box x0 y0 z0 x1 y1 z1, near x y z r).",
    );
    table(app, ui, P, "/connections", &[("type", "Type"), ("name", "Name"), ("detail", "Detail")], "No connections.", true);
}

fn loads(app: &mut SolveApp, ui: &mut egui::Ui) {
    heading(ui, "Constraints");
    run(app, &[("Add constraint", "prep-bc-add"), ("Use selected face", "prep-bc-face"), ("Delete", "prep-bc-del")], None, ui);
    field(app, ui, P, "On", "/prep/bc_on", false);
    choice(app, ui, P, "Fix", "/prep/bc_fix", FIX);
    table(app, ui, P, "/bcs", &[("on", "On"), ("fix", "Fixed"), ("nodes", "Nodes")], "No constraints.", true);
    heading(ui, "Loads");
    run(app, &[("Add load", "prep-load-add"), ("Use selected face", "prep-load-face"), ("Delete", "prep-load-del")], None, ui);
    field(app, ui, P, "Load case", "/prep/load_case", false);
    choice(app, ui, P, "Type", "/prep/load_type", LOADS);
    field(app, ui, P, "On", "/prep/load_on", false);
    field(app, ui, P, "Value", "/prep/load_value", false);
    note(ui, "Force: Fx Fy Fz in N over the face. Pressure: MPa. Gravity: gx gy gz in mm/s² (0 0 -9810).");
    table(app, ui, P, "/loads", &[("case", "Case"), ("type", "Type"), ("on", "On"), ("value", "Value")], "No loads.", true);
}

fn solve(app: &mut SolveApp, ui: &mut egui::Ui) {
    run(
        app,
        &[("Solve (CalculiX)", "prep-solve"), ("Write .inp", "prep-inp"), ("Write Nastran .bdf", "prep-bdf"), ("Write LS-DYNA .k", "prep-k")],
        Some("prep-solve"),
        ui,
    );
    choice(app, ui, P, "Material", "/prep/material", MATERIALS);
    field(app, ui, P, "Shell thickness (mm)", "/prep/thickness", true);
    heading(ui, "Results");
    table(
        app,
        ui,
        P,
        "/results",
        &[("case", "Case"), ("max_displacement_mm", "Deflection mm"), ("max_von_mises_mpa", "Peak MPa"), ("safety_factor", "Safety")],
        "Not solved yet.",
        false,
    );
    heading(ui, "Decks written");
    table(app, ui, P, "/decks", &[("format", "Format"), ("when", "When"), ("file", "File")], "None yet.", false);
}

fn morph(app: &mut SolveApp, ui: &mut egui::Ui) {
    run(app, &[("Morph", "prep-morph"), ("Use selected face", "prep-morph-face")], Some("prep-morph"), ui);
    field(app, ui, P, "Drag", "/prep/morph_on", false);
    field(app, ui, P, "By (dx dy dz mm)", "/prep/morph_move", false);
    field(app, ui, P, "Hold still", "/prep/morph_fixed", false);
    field(app, ui, P, "Reach (mm, 0 = auto)", "/prep/morph_radius", true);
    note(
        ui,
        "Moves the dragged nodes and blends the rest smoothly (radial basis functions), so a design change can be tried on \
         the mesh without remeshing. Quality is checked again after each morph.",
    );
}
