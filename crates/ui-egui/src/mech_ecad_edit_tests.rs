use super::super::{Tool, other_packages, same_in_3d, write_whole};
use super::*;
use crate::mech_ecad_model::{Label, Part, Wire, lib_part};
use crate::scenario::Harness;

/// R1 and R2 on a 60 × 40 board: R1 pin 2 to R2 pin 1 is net MID, the outer ends are A and B.
fn state() -> State {
    let mut d = Design { name: "t".into(), ..Default::default() };
    for (refdes, x, at) in [("R1", 0.0, [10.0, 10.0]), ("R2", 20.32, [30.0, 20.0])] {
        let mut p = Part::from_lib(lib_part("Resistor").unwrap(), 0, refdes.into(), [x, 0.0], 0);
        p.set_footprint("0603");
        p.pcb = Some((at, 0.0, true));
        d.parts.push(p);
    }
    d.wires.push(Wire { a: [5.08, 0.0], b: [15.24, 0.0] });
    for (name, x) in [("A", -5.08), ("MID", 10.16), ("B", 25.4)] {
        d.labels.push(Label { name: name.into(), at: [x, 0.0] });
    }
    let mut s = State { d, ptool: PTool::Route, loaded: true, ..Default::default() };
    restart(&mut s);
    s
}
fn click(s: &mut State, at: P) {
    let pads = s.d.pads(&s.d.netlist());
    route_click(s, &pads, at, 0.25, 0.3);
    settle(s);
}
fn swap_layer(s: &mut State) {
    let pads = s.d.pads(&s.d.netlist());
    other_layer(s, &pads);
    settle(s);
}
/// MID over both layers and two vias.
fn routed() -> State {
    let mut s = state();
    click(&mut s, [10.9, 10.1]); // R1 pad 2, not quite in its middle
    click(&mut s, [16.0, 10.0]);
    swap_layer(&mut s);
    click(&mut s, [22.0, 16.0]);
    swap_layer(&mut s);
    click(&mut s, [29.0, 20.2]); // R2 pad 1
    s
}

#[test]
fn a_route_with_vias_joins_two_pads() {
    let _catalogs = Harness::new();
    let s = routed();
    assert!(s.route.is_empty(), "ended on the pad");
    assert_eq!((s.d.vias.len(), s.d.drc()), (2, Vec::new()));
    let ends = (s.d.tracks.first().unwrap().a, s.d.tracks.last().unwrap().b);
    let pads = s.d.pads(&s.d.netlist());
    assert_eq!(ends, (pads[1].at, pads[2].at), "from the middle of a pad to the middle of a pad");
    for t in &s.d.tracks {
        let (dx, dy) = ((t.b[0] - t.a[0]).abs(), (t.b[1] - t.a[1]).abs());
        assert!(dx < 1e-9 || dy < 1e-9 || (dx - dy).abs() < 1e-9, "{t:?} is not at 45°");
    }
}

#[test]
fn each_step_can_be_undone_and_redone() {
    let _catalogs = Harness::new();
    let mut s = routed();
    let done = s.d.clone();
    let mut n = 0;
    while s.history.can_undo() {
        step(&mut s, true);
        n += 1;
    }
    assert_eq!(n, 5, "a corner, a via, a corner, a via, the pad");
    assert!(s.d.tracks.is_empty() && s.d.vias.is_empty() && s.layer == 0);
    // the route is where it was: it goes on from the pad
    assert_eq!(s.route.len(), 1);
    while s.history.can_redo() {
        step(&mut s, false);
    }
    assert_eq!(s.d, done);
    assert!(s.route.is_empty());
    // a new change after an undo ends what could be redone
    step(&mut s, true);
    s.d.board.width = 70.0;
    settle(&mut s);
    assert!(!s.history.can_redo());
    step(&mut s, true);
    assert_eq!(s.d.board.width, 60.0);
}

#[test]
fn nothing_changed_is_no_step() {
    let mut s = state();
    settle(&mut s);
    settle(&mut s);
    assert!(!s.history.can_undo());
}

#[test]
fn a_route_onto_another_net_warns_and_the_check_finds_the_short() {
    let _catalogs = Harness::new();
    let mut s = state();
    click(&mut s, [10.8, 10.0]);
    click(&mut s, [30.8, 20.0]); // R2 pad 2 is B
    assert!(s.status.1 && s.status.0.contains("R2 2"), "{}", s.status.0);
    assert!(s.d.drc().iter().any(|(m, _)| m.starts_with("short: ")), "{:?}", s.d.drc());
}

#[test]
fn a_via_takes_the_net_it_stands_on_or_is_refused() {
    let _catalogs = Harness::new();
    let mut s = routed();
    let pads = s.d.pads(&s.d.netlist());
    let n = s.d.vias.len();
    via_click(&mut s, &pads, [50.0, 30.0], 0.3);
    assert!(s.d.vias.len() == n && s.status.1, "on bare board");
    via_click(&mut s, &pads, [16.05, 10.0], 0.3);
    assert_eq!(s.d.vias.len(), n, "one is there");
    via_click(&mut s, &pads, [13.0, 10.1], 0.3);
    let v = s.d.vias.last().unwrap();
    assert_eq!((v.at, v.net.as_str()), ([13.0, 10.0], "MID"));
}

#[test]
fn a_picked_track_gets_a_width_goes_or_is_routed_again() {
    let _catalogs = Harness::new();
    let mut s = routed();
    let pads = s.d.pads(&s.d.netlist());
    s.tsel = track_at(&s, [13.0, 10.05], 0.1);
    set_width(&mut s, &pads, false, 0.5);
    assert_eq!(s.d.tracks.iter().filter(|t| t.width == 0.5).count(), 1);
    set_width(&mut s, &pads, true, 0.4);
    assert!(s.d.tracks.iter().all(|t| t.width == 0.4));
    settle(&mut s);
    let whole = s.d.clone();
    // one piece: its neighbours are loose now
    delete_picked(&mut s);
    settle(&mut s);
    assert!(!s.history.loose.is_empty());
    step(&mut s, true);
    assert!(s.history.loose.is_empty() && s.d == whole);
    // all of it, and again another way
    s.tsel = Some(1);
    delete_connection(&mut s, &pads, true);
    settle(&mut s);
    assert!(s.d.tracks.is_empty() && s.d.vias.is_empty() && s.route.len() == 1 && s.ptool == PTool::Route);
    let to = if s.route[0][0] < 20.0 { [29.2, 20.0] } else { [10.8, 10.0] };
    click(&mut s, to);
    assert_eq!(s.d.drc(), Vec::new());
}

#[test]
fn delete_takes_the_active_layer_first() {
    let _catalogs = Harness::new();
    let mut s = state();
    for layer in [0, 1] {
        s.d.tracks.push(Track { a: [5.0, 30.0], b: [15.0, 30.0], width: 0.25, layer, net: "A".into() });
    }
    s.layer = 1;
    delete_click(&mut s, [10.0, 30.0], 0.2);
    assert_eq!(s.d.tracks.iter().map(|t| t.layer).collect::<Vec<_>>(), [0]);
}

#[test]
fn another_package_is_one_step_and_shows_what_came_loose() {
    let _catalogs = Harness::new();
    let mut s = routed();
    s.bom_sel = Some(0);
    let before = s.d.clone();
    change_package(&mut s, 0, "Axial 1/4W P10.16", &[]);
    s.d.parts[0].pcb = Some(([10.0, 10.0], 90.0, true));
    settle(&mut s);
    assert!(s.bom_sel.is_none() && !s.history.loose.is_empty(), "the track's end is bare");
    step(&mut s, true);
    step(&mut s, true);
    assert_eq!(s.d, before, "one step back for the turn, one for the package");
    assert!(s.history.loose.is_empty());
    s.d.parts[0].mpn = "MY-PART".into();
    change_package(&mut s, 0, "2512", &[]);
    assert!(s.erc.iter().any(|e| e.contains("MY-PART")) && s.status.1);
}

#[test]
fn a_renamed_net_keeps_its_tracks_and_undoes_whole() {
    let _catalogs = Harness::new();
    let mut s = routed();
    let before = s.d.clone();
    s.d.labels[1].name = "SENSE".into();
    settle(&mut s);
    assert!(s.d.tracks.iter().all(|t| t.net == "SENSE") && s.d.drc().is_empty());
    step(&mut s, true);
    assert_eq!(s.d, before);
}

#[test]
fn the_3d_model_knows_when_it_is_behind() {
    let s = routed();
    let mut d = s.d.clone();
    d.tracks.clear();
    assert!(same_in_3d(&s.d, &d), "tracks are not in the 3D model");
    d.parts[0].pcb = Some(([12.0, 10.0], 0.0, true));
    assert!(!same_in_3d(&s.d, &d) && !other_packages(&s.d, &d));
    let _ = d.change_package(0, "1206", &[]);
    assert!(other_packages(&s.d, &d));
    let mut d = s.d.clone();
    d.board.width = 61.0;
    assert!(!same_in_3d(&s.d, &d));
}

#[test]
fn ctrl_s_saves_the_board() {
    let _catalogs = Harness::new();
    let dir = std::env::temp_dir().join(format!("mstudio-pcb-keys-{}", std::process::id()));
    let mut s = routed();
    (s.path, s.focused) = (Some(dir.join("t.ecad.json")), true);
    let key = egui::Event::Key { key: egui::Key::S, physical_key: None, pressed: true, repeat: false, modifiers: egui::Modifiers::COMMAND };
    let input = egui::RawInput { events: vec![key], ..Default::default() };
    egui::Context::default().run_ui(input, |ui| command_keys(&mut s, ui.ctx())).textures_delta.clear();
    assert!(!s.dirty && dir.join("t.ecad.json").is_file(), "{}", s.status.0);
    std::fs::remove_dir_all(&dir).unwrap();
}

#[test]
fn a_click_where_the_route_stands_does_not_end_it() {
    let _catalogs = Harness::new();
    let mut s = routed();
    let done = s.d.clone();
    // another route from the same pad, taken back to its start
    click(&mut s, [10.8, 10.0]);
    click(&mut s, [14.0, 14.0]);
    step(&mut s, true);
    assert_eq!((s.route.len(), &s.d), (1, &done));
    // the pad again, as one does to begin: the next corner is drawn
    click(&mut s, [10.8, 10.0]);
    assert_eq!(s.route.len(), 1, "the route goes on from its pad");
    click(&mut s, [14.0, 14.0]);
    assert_eq!(s.d.tracks.len(), done.tracks.len() + 1);
}

#[test]
fn a_board_opens_as_it_was_saved() {
    let _catalogs = Harness::new();
    let dir = std::env::temp_dir().join(format!("mstudio-pcb-{}", std::process::id()));
    let mut s = routed();
    s.path = Some(dir.join("t.ecad.json"));
    super::super::save(&mut s);
    assert!(!s.dirty, "{}", s.status.0);
    let mut o = State { loaded: true, ..Default::default() };
    super::super::load_from(&mut o, dir.join("t.ecad.json"));
    assert_eq!(o.d, s.d);
    assert!(o.d.drc().is_empty() && !o.history.can_undo());
    assert!(o.pcb_fit && o.sch_fit, "all of it is shown at first");
    // a file that cannot be written leaves the old one
    let old = std::fs::read_to_string(dir.join("t.ecad.json")).unwrap();
    std::fs::create_dir_all(dir.join("t.ecad.part")).unwrap();
    assert!(write_whole(&dir.join("t.ecad.json"), "x").is_err());
    assert_eq!(std::fs::read_to_string(dir.join("t.ecad.json")).unwrap(), old);
    std::fs::remove_dir_all(&dir).unwrap();
}

#[test]
fn keys_belong_to_the_editor_only_while_it_is_the_window_in_use() {
    let ctx = egui::Context::default();
    let press = |key, modifiers| egui::RawInput {
        events: vec![egui::Event::Key { key, physical_key: None, pressed: true, repeat: false, modifiers }],
        ..Default::default()
    };
    let mut s = State { open: true, focused: true, tool: Tool::Select, ..Default::default() };
    let asked = |s: &State, key, m| {
        let mut out = false;
        ctx.run_ui(press(key, m), |ui| out = owns_keys(s, ui.ctx())).textures_delta.clear();
        out
    };
    use egui::{Key, Modifiers};
    assert!(asked(&s, Key::Z, Modifiers::COMMAND) && asked(&s, Key::Delete, Modifiers::NONE));
    s.drawn = 2;
    assert!(asked(&s, Key::S, Modifiers::COMMAND), "Ctrl+S saves the board, not the model behind it");
    assert!(!asked(&s, Key::O, Modifiers::COMMAND), "opening a model still works");
    s.focused = false;
    assert!(!asked(&s, Key::Z, Modifiers::COMMAND));
    assert!(!asked(&s, Key::S, Modifiers::COMMAND), "the model was clicked last: it is saved");
    s.focused = true;
    s.drawn = 0;
    assert!(!asked(&s, Key::Z, Modifiers::COMMAND), "not drawn any more");
}
