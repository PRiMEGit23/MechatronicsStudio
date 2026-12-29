//! Mechatronics Studio's department rail: a strip down the window's left edge, below the app bar,
//! with one button per department of the work (Design, Parts, Wiring, Circuits, Firmware,
//! Simulate, Motion, Make, Calculate, Project) and, at its foot, the AI team and Settings.
//!
//! A department brings its tools forward: Design shows the Model ribbon tab and puts the
//! engineering panels away; the others show the ENGINEERING tab and open their panel (one at a
//! time, so the view keeps its room). The icons are drawn here as line art in the workshop
//! palette, not taken from the shared icon set.
use egui::{Pos2, Rect, Stroke, pos2, vec2};

use crate::SolveApp;
use crate::mech_panels::Panel;

/// The rail's width.
pub const WIDTH: f32 = 64.0;

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Department {
    Design,
    Studio,
    Parts,
    Fasteners,
    Wiring,
    Electronics,
    Pcb,
    Firmware,
    Simulate,
    Live,
    Prep,
    Systems,
    Motion,
    Make,
    Calculate,
    Project,
}

impl Department {
    pub const ALL: &'static [Department] = &[
        Department::Design,
        Department::Studio,
        Department::Parts,
        Department::Fasteners,
        Department::Wiring,
        Department::Electronics,
        Department::Pcb,
        Department::Firmware,
        Department::Simulate,
        Department::Live,
        Department::Prep,
        Department::Systems,
        Department::Motion,
        Department::Make,
        Department::Calculate,
        Department::Project,
    ];
    fn label(self) -> &'static str {
        match self {
            Department::Design => "Design",
            Department::Studio => "Studio",
            Department::Parts => "Parts",
            Department::Fasteners => "Fasteners",
            Department::Wiring => "Wiring",
            Department::Electronics => "Circuits",
            Department::Pcb => "PCB",
            Department::Firmware => "Firmware",
            Department::Simulate => "Simulate",
            Department::Live => "Live",
            Department::Prep => "Sim prep",
            Department::Systems => "Systems",
            Department::Motion => "Motion",
            Department::Make => "Make",
            Department::Calculate => "Calculate",
            Department::Project => "Project",
        }
    }
    fn tip(self) -> &'static str {
        match self {
            Department::Design => "Design: model parts and assemblies",
            Department::Studio => "Studio: class-A curves and surfaces, surface checks, concept sketching, design reviews",
            Department::Parts => "Parts library: boards, sensors, motors, bearings, gears, rails, joints, clamps, seals, stock …",
            Department::Fasteners => "Fasteners: screws, bolts, nuts and lock nuts, washers, brass inserts, standoffs, pins, clips, rivets",
            Department::Wiring => "Wiring: wires, connectors and routed harnesses",
            Department::Electronics => "Circuits: PCBs, rules checks, Gerbers, circuit simulation",
            Department::Pcb => "PCB design: schematic, board layout, 3D co-design, parts and BOM",
            Department::Firmware => "Firmware: build, upload and monitor boards",
            Department::Simulate => "Simulate: stress, deflection and safety factor",
            Department::Live => "Live: power the boards, run their firmware, see their LEDs work",
            Department::Systems => "Systems: rules and templates, tubing and piping, composites, big assemblies and DMU",
            Department::Prep => "Sim prep: meshing, mesh quality, connections, load cases, solver decks and morphing",
            Department::Motion => "Motion: joints, robot arms, kinematics and URDF export",
            Department::Make => "Make: 3D-print and machining checks, fits, STL/3MF/STEP export",
            Department::Calculate => "Calculate: engineering calculations and mechanism generators",
            Department::Project => "Project: requirements, reviews, risks and the design package",
        }
    }
    pub fn panel(self) -> Option<Panel> {
        match self {
            Department::Wiring => Some(Panel::Wiring),
            Department::Electronics => Some(Panel::Electronics),
            Department::Firmware => Some(Panel::Firmware),
            Department::Pcb => Some(Panel::Ecad),
            Department::Fasteners => Some(Panel::Fasteners),
            Department::Simulate => Some(Panel::Simulate),
            Department::Live => Some(Panel::Live),
            Department::Prep => Some(Panel::Prep),
            Department::Systems => Some(Panel::Systems),
            Department::Motion => Some(Panel::Motion),
            Department::Studio => Some(Panel::Studio),
            Department::Make => Some(Panel::Make),
            Department::Calculate => Some(Panel::Calculate),
            Department::Project => Some(Panel::Project),
            Department::Design | Department::Parts => None,
        }
    }
}

/// The department shown: the one whose panel is open, else Parts while the library is open, else
/// Design.
pub fn current(app: &SolveApp) -> Department {
    if let Some(d) = app.mechatronics.ui.department
        && d.panel().is_none_or(|p| crate::mech_panels::open(app, p))
    {
        return d;
    }
    for &d in Department::ALL {
        if d.panel().is_some_and(|p| crate::mech_panels::open(app, p)) {
            return d;
        }
    }
    if app.preferences.library_open { Department::Parts } else { Department::Design }
}

pub fn select(app: &mut SolveApp, d: Department) {
    for &p in Panel::ALL {
        if Some(p) != d.panel() && crate::mech_panels::open(app, p) && !p.left() {
            crate::mech_panels::set_open(app, p, false);
        }
    }
    match d {
        Department::Design => {
            app.ui.tab = "MODEL".into();
            app.preferences.library_open = false;
        }
        Department::Parts => {
            app.ui.tab = "INSERT".into();
            crate::mechatronics::open_parts_library(app);
        }
        _ => {
            app.ui.tab = "ENGINEERING".into();
            if let Some(p) = d.panel()
                && !crate::mech_panels::open(app, p)
            {
                crate::mech_panels::command(app, p.command());
            }
        }
    }
    app.mechatronics.ui.department = Some(d);
}

/// Draw the rail in `rect` (the window's left strip below the app bar).
pub fn show(app: &mut SolveApp, ui: &mut egui::Ui, rect: Rect) {
    crate::mech_icons::install();
    if let Some(d) = app.mechatronics.ui.pending_department.take() {
        select(app, d);
        if d == Department::Project && !crate::agent_chat::shown(app) {
            app.start("ui.assistant");
        }
    }
    let t = mstudio_theme::Tokens::get();
    let painter = ui.painter_at(rect);
    painter.rect_filled(rect, 0.0, t.app_bar);
    // The rail is part of the app bar: its colours and inks, which read on the bar in both themes.
    painter.line_segment([rect.right_top(), rect.right_bottom()], Stroke::new(1.0, t.app_bar_separator));
    let active = current(app);
    let cell = ((rect.height() - 40.0) / (Department::ALL.len() as f32 + 2.6)).clamp(40.0, 56.0);
    let mut y = rect.top() + 8.0;
    let mut picked = None;
    for &d in Department::ALL {
        let r = Rect::from_min_size(pos2(rect.left(), y), vec2(rect.width() - 1.0, cell));
        if button(ui, &painter, r, d.label(), d.tip(), active == d, |p, c, s| icon(p, d, c, s)) {
            picked = Some(d);
        }
        y += cell;
        if d == Department::Parts || d == Department::Firmware || d == Department::Make {
            painter.line_segment([pos2(r.left() + 16.0, y + 3.0), pos2(r.right() - 16.0, y + 3.0)], Stroke::new(1.0, t.app_bar_separator));
            y += 7.0;
        }
    }
    // The foot: the AI team and Settings.
    let team_open = crate::agent_chat::shown(app);
    let foot = rect.bottom() - 2.0 * cell - 8.0;
    if foot > y {
        let r = Rect::from_min_size(pos2(rect.left(), foot), vec2(rect.width() - 1.0, cell));
        if button(ui, &painter, r, "AI team", "The engineering team: ask the Chief Engineer", team_open, team_icon) {
            app.start("ui.assistant");
        }
        let r = Rect::from_min_size(pos2(rect.left(), foot + cell), vec2(rect.width() - 1.0, cell));
        if button(ui, &painter, r, "Settings", "Settings", false, gear_icon) {
            app.start("ui.prefs");
        }
    }
    if let Some(d) = picked {
        select(app, d);
        ui.ctx().request_repaint();
    }
}

fn button(
    ui: &mut egui::Ui,
    painter: &egui::Painter,
    r: Rect,
    label: &str,
    tip: &str,
    on: bool,
    draw: impl Fn(&egui::Painter, Pos2, Stroke),
) -> bool {
    let t = mstudio_theme::Tokens::get();
    let response = ui.interact(r, ui.scope_id().with(("mech_rail", label)), egui::Sense::click()).on_hover_text(tip);
    let hovered = response.hovered();
    let inner = r.shrink2(vec2(6.0, 3.0));
    if on {
        painter.rect_filled(inner, 6.0, t.accent.gamma_multiply(0.13));
        painter.rect_filled(Rect::from_min_size(pos2(r.left(), inner.top() + 8.0), vec2(3.0, inner.height() - 16.0)), 1.5, t.accent);
    } else if hovered {
        painter.rect_filled(inner, 6.0, t.app_bar_hover);
    }
    let text = t.app_bar_text.to_opaque();
    let dim = text.gamma_multiply(0.78);
    let ink = if on {
        t.accent
    } else if hovered {
        text
    } else {
        dim
    };
    draw(painter, pos2(r.center().x, r.top() + r.height() * 0.4), Stroke::new(1.6, ink));
    painter.text(
        pos2(r.center().x, r.bottom() - r.height() * 0.2),
        egui::Align2::CENTER_CENTER,
        label,
        if on { mstudio_ui_kit::type_face::semibold(t.font_small) } else { egui::FontId::proportional(t.font_small) },
        if on || hovered { text } else { dim },
    );
    response.clicked()
}

fn poly(p: &egui::Painter, c: Pos2, pts: &[(f32, f32)], closed: bool, s: Stroke) {
    let v: Vec<Pos2> = pts.iter().map(|(x, y)| c + vec2(*x, *y)).collect();
    if closed {
        p.add(egui::Shape::closed_line(v, s));
    } else {
        p.add(egui::Shape::line(v, s));
    }
}

fn icon(p: &egui::Painter, d: Department, c: Pos2, s: Stroke) {
    match d {
        Department::Design => {
            // An isometric block.
            poly(p, c, &[(0.0, -10.0), (9.0, -5.0), (9.0, 5.0), (0.0, 10.0), (-9.0, 5.0), (-9.0, -5.0)], true, s);
            poly(p, c, &[(-9.0, -5.0), (0.0, 0.0), (9.0, -5.0)], false, s);
            poly(p, c, &[(0.0, 0.0), (0.0, 10.0)], false, s);
        }
        Department::Studio => {
            // A swoosh of a class-A surface with its highlight line.
            let top: Vec<(f32, f32)> = (0..=16)
                .map(|i| {
                    let u = i as f32 / 16.0;
                    (-11.0 + 22.0 * u, 6.0 - 12.0 * u * u * (3.0 - 2.0 * u) + 2.0 * (u * std::f32::consts::PI).sin())
                })
                .collect();
            poly(p, c, &top, false, s);
            let low: Vec<(f32, f32)> = top.iter().map(|(x, y)| (*x, *y + 5.0)).collect();
            poly(p, c, &low, false, Stroke::new(s.width, s.color.gamma_multiply(0.55)));
            p.circle_filled(c + vec2(-11.0, 6.0), 1.8, s.color);
            p.circle_filled(c + vec2(11.0, -6.0), 1.8, s.color);
        }
        Department::Parts => {
            // A hex nut over a bolt shank.
            let hex: Vec<(f32, f32)> = (0..6)
                .map(|k| {
                    let a = std::f32::consts::PI / 3.0 * k as f32;
                    (9.0 * a.cos(), -3.0 + 9.0 * a.sin() * 0.62)
                })
                .collect();
            poly(p, c, &hex, true, s);
            p.circle_stroke(c + vec2(0.0, -3.0), 3.0, s);
            poly(p, c, &[(-3.0, 3.0), (-3.0, 11.0)], false, s);
            poly(p, c, &[(3.0, 3.0), (3.0, 11.0)], false, s);
        }
        Department::Wiring => {
            // A cable between two plugs.
            p.rect_stroke(Rect::from_center_size(c + vec2(-8.0, -6.0), vec2(6.0, 7.0)), 1.0, s, egui::StrokeKind::Middle);
            p.rect_stroke(Rect::from_center_size(c + vec2(8.0, 6.0), vec2(6.0, 7.0)), 1.0, s, egui::StrokeKind::Middle);
            let curve: Vec<(f32, f32)> = (0..=12)
                .map(|i| {
                    let u = i as f32 / 12.0;
                    (-8.0 + 16.0 * u, -2.5 + 5.0 * u + 5.0 * (u * std::f32::consts::TAU).sin())
                })
                .collect();
            poly(p, c, &curve, false, s);
        }
        Department::Electronics => {
            // A chip with pins.
            p.rect_stroke(Rect::from_center_size(c, vec2(13.0, 13.0)), 2.0, s, egui::StrokeKind::Middle);
            for k in [-3.5_f32, 0.0, 3.5] {
                poly(p, c, &[(k, -6.5), (k, -10.0)], false, s);
                poly(p, c, &[(k, 6.5), (k, 10.0)], false, s);
                poly(p, c, &[(-6.5, k), (-10.0, k)], false, s);
                poly(p, c, &[(6.5, k), (10.0, k)], false, s);
            }
            p.circle_filled(c + vec2(-2.5, -2.5), 1.3, s.color);
        }
        Department::Fasteners => {
            // A hex-head bolt seen from the side, its thread as slanted lines.
            poly(p, c, &[(-6.5, -10.0), (6.5, -10.0), (6.5, -5.5), (-6.5, -5.5)], true, s);
            poly(p, c, &[(-2.2, -10.0), (-2.2, -5.5)], false, s);
            poly(p, c, &[(2.2, -10.0), (2.2, -5.5)], false, s);
            poly(p, c, &[(-3.5, -5.5), (-3.5, 8.5), (0.0, 10.5), (3.5, 8.5), (3.5, -5.5)], false, s);
            for k in [-2.0_f32, 1.5, 5.0] {
                poly(p, c, &[(-3.5, k + 1.2), (3.5, k - 1.2)], false, s);
            }
        }
        Department::Pcb => {
            // A board edge with a routed track between two pads and a via.
            p.rect_stroke(Rect::from_center_size(c, vec2(22.0, 18.0)), 2.5, s, egui::StrokeKind::Middle);
            p.circle_stroke(c + vec2(-6.5, 4.5), 2.2, s);
            p.circle_stroke(c + vec2(6.5, -4.5), 2.2, s);
            poly(p, c, &[(-4.3, 4.5), (0.0, 4.5), (4.3, 0.2), (4.3, -2.3)], false, s);
            p.circle_filled(c + vec2(-5.0, -4.0), 1.3, s.color);
        }
        Department::Firmware => {
            poly(p, c, &[(-4.0, -7.0), (-10.0, 0.0), (-4.0, 7.0)], false, s);
            poly(p, c, &[(4.0, -7.0), (10.0, 0.0), (4.0, 7.0)], false, s);
            poly(p, c, &[(2.0, -9.0), (-2.0, 9.0)], false, s);
        }
        Department::Live => {
            // A lit LED: dome, legs and rays.
            p.circle_stroke(c + vec2(0.0, -2.0), 5.0, s);
            poly(p, c, &[(-5.0, -2.0), (-5.0, 4.0), (5.0, 4.0), (5.0, -2.0)], false, s);
            poly(p, c, &[(-2.5, 4.0), (-2.5, 10.0)], false, s);
            poly(p, c, &[(2.5, 4.0), (2.5, 8.0)], false, s);
            poly(p, c, &[(-9.5, -8.0), (-7.0, -6.0)], false, s);
            poly(p, c, &[(9.5, -8.0), (7.0, -6.0)], false, s);
            poly(p, c, &[(0.0, -11.5), (0.0, -9.0)], false, s);
        }
        Department::Simulate => {
            // A loaded cantilever and its stress curve.
            poly(p, c, &[(-10.0, -8.0), (-10.0, 8.0)], false, s);
            poly(p, c, &[(-10.0, -2.0), (10.0, -2.0), (10.0, 2.0), (-10.0, 2.0)], false, s);
            poly(p, c, &[(8.0, -10.0), (8.0, -4.5)], false, s);
            poly(p, c, &[(5.5, -7.0), (8.0, -4.5), (10.5, -7.0)], false, s);
            poly(p, c, &[(-10.0, 9.0), (-3.0, 7.5), (4.0, 6.0), (10.0, 5.5)], false, s);
        }
        Department::Prep => {
            // A meshed plate: a quad grid with one triangle split.
            p.rect_stroke(Rect::from_center_size(c, vec2(20.0, 16.0)), 1.0, s, egui::StrokeKind::Middle);
            for x in [-3.3_f32, 3.3] {
                poly(p, c, &[(x, -8.0), (x, 8.0)], false, s);
            }
            poly(p, c, &[(-10.0, 0.0), (10.0, 0.0)], false, s);
            poly(p, c, &[(3.3, 0.0), (10.0, 8.0)], false, s);
            for (x, y) in [(-10.0, -8.0), (10.0, 8.0), (-3.3, 0.0), (3.3, -8.0)] {
                p.circle_filled(c + vec2(x, y), 1.6, s.color);
            }
        }
        Department::Systems => {
            // A bent tube with a flange, over a ply stack.
            poly(p, c, &[(-11.0, -6.0), (2.0, -6.0)], false, s);
            let arc: Vec<(f32, f32)> = (0..=8)
                .map(|i| {
                    let a = -std::f32::consts::FRAC_PI_2 + std::f32::consts::FRAC_PI_2 * i as f32 / 8.0;
                    (2.0 + 6.0 * a.cos(), 0.0 + 6.0 * a.sin())
                })
                .collect();
            poly(p, c, &arc, false, s);
            poly(p, c, &[(8.0, 0.0), (8.0, 3.0)], false, s);
            poly(p, c, &[(-11.0, -9.0), (-11.0, -3.0)], false, s);
            for (k, dy) in [5.5_f32, 8.0, 10.5].iter().enumerate() {
                let w = 11.0 - k as f32 * 2.0;
                poly(p, c, &[(-w, *dy), (w, *dy)], false, s);
            }
        }
        Department::Motion => {
            // A two-link arm.
            p.circle_stroke(c + vec2(-8.0, 8.0), 2.5, s);
            p.circle_stroke(c + vec2(-2.0, -4.0), 2.5, s);
            poly(p, c, &[(-7.0, 5.8), (-3.0, -1.8)], false, s);
            poly(p, c, &[(0.4, -3.4), (9.0, 1.0)], false, s);
            poly(p, c, &[(9.0, 1.0), (11.0, -2.0)], false, s);
            poly(p, c, &[(9.0, 1.0), (11.0, 4.0)], false, s);
            poly(p, c, &[(-12.0, 11.0), (-4.0, 11.0)], false, s);
        }
        Department::Make => {
            // A printer nozzle over a part.
            p.rect_stroke(Rect::from_center_size(c + vec2(0.0, -8.0), vec2(16.0, 5.0)), 1.0, s, egui::StrokeKind::Middle);
            poly(p, c, &[(-4.0, -5.5), (4.0, -5.5), (1.5, 1.0), (-1.5, 1.0)], true, s);
            poly(p, c, &[(-11.0, 10.0), (11.0, 10.0)], false, s);
            poly(p, c, &[(-8.0, 6.0), (8.0, 6.0)], false, s);
        }
        Department::Calculate => {
            p.rect_stroke(Rect::from_center_size(c, vec2(16.0, 20.0)), 2.5, s, egui::StrokeKind::Middle);
            p.rect_stroke(Rect::from_center_size(c + vec2(0.0, -5.0), vec2(10.0, 5.0)), 1.0, s, egui::StrokeKind::Middle);
            for (x, y) in [(-3.5, 2.0), (0.0, 2.0), (3.5, 2.0), (-3.5, 6.0), (0.0, 6.0), (3.5, 6.0)] {
                p.circle_filled(c + vec2(x, y), 1.1, s.color);
            }
        }
        Department::Project => {
            // A clipboard with ticks.
            p.rect_stroke(Rect::from_center_size(c + vec2(0.0, 1.0), vec2(16.0, 19.0)), 2.0, s, egui::StrokeKind::Middle);
            p.rect_stroke(Rect::from_center_size(c + vec2(0.0, -8.5), vec2(7.0, 3.0)), 1.0, s, egui::StrokeKind::Middle);
            poly(p, c, &[(-5.0, -2.0), (-3.5, -0.5), (-1.0, -3.5)], false, s);
            poly(p, c, &[(1.5, -2.0), (5.0, -2.0)], false, s);
            poly(p, c, &[(-5.0, 4.5), (-3.5, 6.0), (-1.0, 3.0)], false, s);
            poly(p, c, &[(1.5, 4.5), (5.0, 4.5)], false, s);
        }
    }
}

fn team_icon(p: &egui::Painter, c: Pos2, s: Stroke) {
    // A speech bubble with three dots.
    p.rect_stroke(Rect::from_center_size(c + vec2(0.0, -2.0), vec2(20.0, 14.0)), 4.0, s, egui::StrokeKind::Middle);
    poly(p, c, &[(-4.0, 5.0), (-7.0, 10.0), (0.0, 5.0)], false, s);
    for x in [-5.0_f32, 0.0, 5.0] {
        p.circle_filled(c + vec2(x, -2.0), 1.4, s.color);
    }
}

fn gear_icon(p: &egui::Painter, c: Pos2, s: Stroke) {
    let teeth = 8;
    let mut pts = Vec::new();
    for k in 0..teeth * 4 {
        let a = std::f32::consts::TAU * k as f32 / (teeth * 4) as f32;
        let r = if (k / 2) % 2 == 0 { 9.5 } else { 7.0 };
        pts.push((r * a.cos(), r * a.sin()));
    }
    poly(p, c, &pts, true, s);
    p.circle_stroke(c, 3.0, s);
}
