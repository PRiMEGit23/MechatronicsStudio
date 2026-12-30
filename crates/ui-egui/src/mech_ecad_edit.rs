//! Editing in the PCB editor: undo and redo, whose keys are whose, and what a click does on the board
//! (routes, vias, deleting, whole connections, another package). No drawing: that is in `mech_ecad.rs`.
use super::{PTool, State, psnap, say};
use crate::mech_ecad_model::{self as m, BoardPad, Design, P, Track, Via};

const STEPS: usize = 100;

/// The design at one moment, with the route that was being drawn.
#[derive(Clone)]
struct Step {
    d: Design,
    route: Vec<P>,
    route_net: String,
    layer: u8,
}

impl Step {
    fn of(s: &State) -> Step {
        Step { d: s.d.clone(), route: s.route.clone(), route_net: s.route_net.clone(), layer: s.layer }
    }
}

#[derive(Default)]
pub struct History {
    /// The design after the last change that was taken in.
    base: Option<Step>,
    undo: Vec<Step>,
    redo: Vec<Step>,
    /// Copper that leads nowhere, as of `base`.
    pub loose: Vec<(String, P)>,
}

impl History {
    pub fn can_undo(&self) -> bool {
        !self.undo.is_empty()
    }
    pub fn can_redo(&self) -> bool {
        !self.redo.is_empty()
    }
}

/// Another board: nothing of the last one can be undone, and all of the new one is shown.
pub fn restart(s: &mut State) {
    s.history = History::default();
    s.route.clear();
    s.wire_from = None;
    (s.sel, s.tsel, s.drag, s.pdrag) = (None, None, None, None);
    (s.sch_fit, s.pcb_fit) = (true, true);
    settle(s);
}

/// Take in what changed since the last time as one step that can be undone. Routed copper follows nets
/// that got another name.
pub fn settle(s: &mut State) {
    take_in(s, true);
}

fn take_in(s: &mut State, carry: bool) {
    match &mut s.history.base {
        Some(b) if b.d == s.d => {
            // Where the route stands belongs to the step, so that undo goes back to it.
            if b.route != s.route || b.layer != s.layer {
                (b.route, b.route_net, b.layer) = (s.route.clone(), s.route_net.clone(), s.layer);
            }
            return;
        }
        Some(b) => {
            if carry {
                s.d.carry_nets(&b.d);
            }
            s.drc_old = !s.drc.is_empty();
            let last = s.history.base.replace(Step::of(s));
            s.history.undo.extend(last);
            if s.history.undo.len() > STEPS {
                s.history.undo.remove(0);
            }
            s.history.redo.clear();
        }
        None => s.history.base = Some(Step::of(s)),
    }
    find_loose(s);
}

fn find_loose(s: &mut State) {
    let nl = s.d.netlist();
    s.history.loose = s.d.loose_ends(&nl, &s.d.pads(&nl));
}

/// Go one step back, or forward again.
pub fn step(s: &mut State, back: bool) {
    settle(s);
    let to = if back { s.history.undo.pop() } else { s.history.redo.pop() };
    let Some(to) = to else { return };
    (s.d, s.route, s.route_net, s.layer) = (to.d.clone(), to.route.clone(), to.route_net.clone(), to.layer);
    if let Some(now) = s.history.base.replace(to) {
        if back { s.history.redo.push(now) } else { s.history.undo.push(now) }
    }
    if s.ptool != PTool::Route {
        s.route.clear();
    }
    s.wire_from = None;
    (s.drag, s.pdrag, s.tsel) = (None, None, None);
    s.sel = s.sel.filter(|i| *i < s.d.parts.len());
    super::forget_findings(s);
    find_loose(s);
    s.dirty = true;
    say(s, if back { tr!("pcb.undone") } else { tr!("pcb.redone") }, false);
}

// ------------------------------------------------------------------------------------------ keys

/// Whether a key press belongs to the editor window: it was clicked last and is on screen.
pub fn owns_keys(s: &State, ctx: &egui::Context) -> bool {
    let shown = s.open && ctx.cumulative_frame_nr().saturating_sub(s.drawn) <= 2;
    let typing = ctx.text_edit_focused();
    let theirs = |k: egui::Key, m: egui::Modifiers| match (m.command, k) {
        // Save means the board here, also while a value is being typed.
        (true, egui::Key::S) => !m.shift && !m.alt,
        (true, egui::Key::Z | egui::Key::Y) => !typing,
        (true, _) => false,
        (false, _) => !m.alt && !typing,
    };
    shown
        && s.focused
        && ctx.input(|i| i.events.iter().any(|e| matches!(e, egui::Event::Key { key, modifiers, pressed: true, .. } if theirs(*key, *modifiers))))
}

/// The keys go to the window that was clicked last. A menu the editor opened changes nothing.
pub fn follow_focus(s: &mut State, ctx: &egui::Context, window: egui::LayerId) {
    s.drawn = ctx.cumulative_frame_nr();
    let pressed = ctx.input(|i| if i.pointer.any_pressed() { i.pointer.interact_pos() } else { None });
    let Some(at) = pressed else { return };
    match ctx.layer_id_at(at) {
        Some(l) if l == window => s.focused = true,
        Some(l) if matches!(l.order, egui::Order::Foreground | egui::Order::Tooltip) => {}
        _ => s.focused = false,
    }
}

/// Ctrl+S, Ctrl+Z, Ctrl+Y and Ctrl+Shift+Z.
pub fn command_keys(s: &mut State, ctx: &egui::Context) {
    use egui::{Key, Modifiers};
    if s.focused && ctx.input_mut(|i| i.consume_key(Modifiers::COMMAND, Key::S)) {
        super::save(s);
    }
    if !s.focused || ctx.text_edit_focused() {
        return;
    }
    let pressed = |m: Modifiers, k: Key| ctx.input_mut(|i| i.consume_key(m, k));
    // The longer chord first: Ctrl+Z also matches it.
    let redo = pressed(Modifiers::COMMAND | Modifiers::SHIFT, Key::Z) || pressed(Modifiers::COMMAND, Key::Y);
    if redo {
        step(s, false);
    } else if pressed(Modifiers::COMMAND, Key::Z) {
        step(s, true);
    }
}

// ------------------------------------------------------------------------------------------ the board

/// What a click takes hold of.
#[derive(Clone, Debug, PartialEq)]
pub struct Hold {
    pub at: P,
    pub net: String,
    /// The one layer it is on; None for both.
    pub layer: Option<u8>,
    pad: Option<String>,
}

/// The pad, via or track within `tol` of a point on a layer. Copper of the route itself does not count.
fn hold(s: &State, pads: &[BoardPad], q: P, layer: u8, tol: f64) -> Option<Hold> {
    let last = s.route.last().copied();
    let standing = |at: P| last.is_some_and(|l| m::dist(l, at) < 1e-6);
    let near = |v: f64| (v <= tol).then_some(v);
    let pad = pads
        .iter()
        .filter(|p| m::on_layer(p, layer) && !standing(p.at))
        .filter_map(|p| near(m::pad_gap(p, q)).map(|g| (g, p)))
        .min_by(|a, b| a.0.total_cmp(&b.0));
    if let Some((_, p)) = pad {
        let part = s.d.parts.get(p.part).map_or("", |x| x.refdes.as_str());
        return Some(Hold { at: p.at, net: p.net.clone(), layer: (p.drill <= 0.0).then_some(layer), pad: Some(format!("{part} {}", p.num)) });
    }
    let via = s.d.vias.iter().filter(|v| !standing(v.at)).find(|v| m::dist(v.at, q) <= v.size / 2.0 + tol);
    if let Some(v) = via {
        return Some(Hold { at: v.at, net: v.net.clone(), layer: None, pad: None });
    }
    let own = |t: &Track| s.route.contains(&t.a) && s.route.contains(&t.b);
    let track =
        s.d.tracks
            .iter()
            .filter(|t| t.layer == layer && !own(t))
            .filter_map(|t| near(super::seg_dist(q, t.a, t.b) - t.width / 2.0).map(|g| (g, t)))
            .min_by(|a, b| a.0.total_cmp(&b.0));
    track.map(|(_, t)| Hold { at: m::on_track(t, q), net: t.net.clone(), layer: Some(layer), pad: None })
}

/// Where a route goes when the pointer is at `raw`: its corners, and what it ends on. It ends on
/// copper of its own net, and on any pad (one of another net is a short, and is said to be).
pub fn route_to(s: &State, pads: &[BoardPad], raw: P, tol: f64) -> (Vec<P>, Option<Hold>) {
    let Some(&last) = s.route.last() else { return (Vec::new(), None) };
    let end = hold(s, pads, raw, s.layer, tol).filter(|h| h.net == s.route_net || h.pad.is_some());
    let points = match &end {
        Some(h) => m::corner(last, h.at).into_iter().chain([h.at]).collect(),
        None => vec![super::diag(last, psnap(raw))],
    };
    (points.into_iter().filter(|p| m::dist(*p, last) > 1e-6).collect(), end)
}

/// A click with the Route tool: start on copper, add a corner, or end on copper.
pub fn route_click(s: &mut State, pads: &[BoardPad], raw: P, width: f64, tol: f64) {
    if s.route.is_empty() {
        // The active layer first, then the other: the route goes on where the copper is.
        let Some(h) = hold(s, pads, raw, s.layer, tol).or_else(|| hold(s, pads, raw, 1 - s.layer.min(1), tol)) else {
            return say(s, tr!("pcb.route.start"), true);
        };
        s.layer = h.layer.unwrap_or(s.layer);
        s.route = vec![h.at];
        s.route_net = h.net;
        s.tsel = None;
        return;
    }
    let (points, end) = route_to(s, pads, raw, tol);
    if points.is_empty() {
        // Where the route stands already, such as its first pad after an undo: it goes on from here.
        return;
    }
    for p in points {
        if let Some(&a) = s.route.last() {
            s.d.tracks.push(Track { a, b: p, width, layer: s.layer, net: s.route_net.clone() });
            s.route.push(p);
            s.dirty = true;
        }
    }
    if let Some(h) = end {
        s.route.clear();
        if h.net == s.route_net && !h.net.is_empty() {
            say(s, tr!("pcb.route.done", net = &h.net), false);
        } else if let Some(pad) = h.pad {
            let net = s.route_net.clone();
            say(s, tr!("pcb.route.short", pad = &pad, other = &h.net, net = &net), true);
        }
    }
}

/// Go to the other layer. A route goes through a via there, unless a hole takes it through already.
pub fn other_layer(s: &mut State, pads: &[BoardPad]) {
    if let Some(&at) = s.route.last()
        && !m::via_at(&s.d.vias, at)
        && !pads.iter().any(|p| p.drill > 0.0 && m::inside_pad(p, at))
    {
        let (size, drill) = (s.d.rules.via, s.d.rules.via_drill);
        s.d.vias.push(Via { at, size, drill, net: s.route_net.clone() });
        s.dirty = true;
    }
    s.layer = 1 - s.layer.min(1);
}

/// A click with the Via tool: a via joins the copper it is put on.
pub fn via_click(s: &mut State, pads: &[BoardPad], raw: P, tol: f64) {
    let on = hold(s, pads, raw, s.layer, tol).or_else(|| hold(s, pads, raw, 1 - s.layer.min(1), tol));
    let inside = (0.0..=s.d.board.width).contains(&raw[0]) && (0.0..=s.d.board.height).contains(&raw[1]);
    let pour = |l: u8| s.d.board.pours.iter().find(|(_, k)| *k == l && inside).map(|(n, _)| (psnap(raw), n.clone()));
    let Some((at, net)) = on.map(|h| (h.at, h.net)).or_else(|| pour(s.layer)).or_else(|| pour(1 - s.layer.min(1))) else {
        return say(s, tr!("pcb.via.nowhere"), true);
    };
    if m::via_at(&s.d.vias, at) || pads.iter().any(|p| p.drill > 0.0 && m::inside_pad(p, at)) {
        return say(s, tr!("pcb.via.there"), true);
    }
    let (size, drill) = (s.d.rules.via, s.d.rules.via_drill);
    s.d.vias.push(Via { at, size, drill, net });
    s.dirty = true;
}

/// The track at a point, on the active layer before the other one.
pub fn track_at(s: &State, q: P, tol: f64) -> Option<usize> {
    let gap = |t: &Track| super::seg_dist(q, t.a, t.b) - t.width / 2.0;
    let on = |l: u8| {
        let mine = s.d.tracks.iter().enumerate().filter(|(_, t)| t.layer == l && gap(t) <= tol);
        mine.min_by(|a, b| gap(a.1).total_cmp(&gap(b.1))).map(|(k, _)| k)
    };
    on(s.layer).or_else(|| on(1 - s.layer.min(1)))
}

/// A click with the Delete tool: a via or one piece of track.
pub fn delete_click(s: &mut State, raw: P, tol: f64) {
    s.tsel = None;
    if let Some(i) = s.d.vias.iter().position(|v| m::dist(v.at, raw) <= v.size / 2.0 + tol) {
        s.d.vias.remove(i);
    } else if let Some(i) = track_at(s, raw, tol) {
        s.d.tracks.remove(i);
    } else {
        return;
    }
    s.dirty = true;
}

/// Delete the picked piece of track.
pub fn delete_picked(s: &mut State) {
    if let Some(k) = s.tsel.take().filter(|k| *k < s.d.tracks.len()) {
        s.d.tracks.remove(k);
        s.dirty = true;
    }
}

/// Give the picked track, or the whole connection it is part of, another width.
pub fn set_width(s: &mut State, pads: &[BoardPad], whole: bool, width: f64) {
    let Some(k) = s.tsel else { return };
    let all = if whole { s.d.connection(pads, k).0 } else { vec![k] };
    for k in all {
        if let Some(t) = s.d.tracks.get_mut(k)
            && t.width != width
        {
            t.width = width;
            s.dirty = true;
        }
    }
}

/// Take the picked track's whole connection off the board; `again` starts a new route at its end.
pub fn delete_connection(s: &mut State, pads: &[BoardPad], again: bool) {
    let Some(k) = s.tsel.take() else { return };
    let Some(t) = s.d.tracks.get(k).cloned() else { return };
    let (tracks, vias, ends) = s.d.connection(pads, k);
    s.d.remove_copper(&tracks, &vias);
    s.dirty = true;
    if again {
        let [(at, layer), _] = ends;
        s.ptool = PTool::Route;
        (s.route, s.route_net, s.layer) = (vec![at], t.net.clone(), layer);
        s.width = format!("{}", t.width);
        say(s, tr!("pcb.route.again", net = &t.net), false);
    }
}

// ------------------------------------------------------------------------------------------ packages

/// Give a part another package: one step to undo, and what no longer fits is shown at once.
pub fn change_package(s: &mut State, i: usize, name: &str, extra: &[String]) {
    settle(s);
    let Some(p) = s.d.parts.get(i) else { return };
    let (refdes, typed) = (p.refdes.clone(), !p.mpn.is_empty() && p.option().is_none_or(|o| o.mpn != p.mpn));
    let mut lost = s.d.change_package(i, name, extra);
    take_in(s, false);
    s.dirty = true;
    s.bom_sel = None;
    if typed && let Some(p) = s.d.parts.get(i) {
        lost.push(tr!("pcb.package.number", part = &refdes, number = &p.mpn));
    }
    s.drc = if s.d.parts.iter().any(|p| p.pcb.is_some()) { s.d.drc() } else { Vec::new() };
    s.drc_old = false;
    let open = s.history.loose.len();
    let findings = lost.len() + s.drc.len();
    s.erc = lost;
    let text = if findings == 0 {
        tr!("pcb.package.clean", part = &refdes, name = name)
    } else {
        tr!("pcb.package.findings", part = &refdes, name = name, count = &findings.to_string(), loose = &open.to_string())
    };
    say(s, text, findings > 0);
}

#[cfg(test)]
#[path = "mech_ecad_edit_tests.rs"]
mod tests;
