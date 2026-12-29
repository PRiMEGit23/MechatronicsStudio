use super::super::{LIBRARY, Label, TYPICAL, Wire, lib_part};
use super::*;

fn packed(lib: &str, footprint: &str, refdes: &str, at: P) -> Part {
    let l = lib_part(lib).unwrap();
    Part::from_lib(l, l.options.iter().position(|o| o.footprint == footprint).unwrap(), refdes.into(), at, 0)
}
fn placed(lib: &str, footprint: &str, refdes: &str, sch: P, at: P) -> Part {
    let mut p = packed(lib, footprint, refdes, sch);
    p.pcb = Some((at, 0.0, true));
    p
}
fn track(a: P, b: P, layer: u8, net: &str) -> Track {
    Track { a, b, width: 0.25, layer, net: net.into() }
}
/// Two resistors in series: R1 pin 2 to R2 pin 1 is net MID, routed with a via; the ends are A and B.
fn board() -> Design {
    let mut d = Design { name: "t".into(), ..Default::default() };
    d.parts.push(placed("Resistor", "0603", "R1", [0.0, 0.0], [10.0, 10.0]));
    d.parts.push(placed("Resistor", "0603", "R2", [20.32, 0.0], [30.0, 20.0]));
    d.wires.push(Wire { a: [5.08, 0.0], b: [15.24, 0.0] });
    for (name, x) in [("A", -5.08), ("B", 25.4)] {
        d.labels.push(Label { name: name.into(), at: [x, 0.0] });
    }
    let net = "Net-(R1-Pad2)";
    d.tracks.push(track([10.8, 10.0], [20.0, 10.0], 0, net));
    d.vias.push(Via { at: [20.0, 10.0], size: 0.6, drill: 0.3, net: net.into() });
    d.tracks.push(track([20.0, 10.0], [25.0, 15.0], 1, net));
    d.vias.push(Via { at: [25.0, 15.0], size: 0.6, drill: 0.3, net: net.into() });
    d.tracks.push(track([25.0, 15.0], [25.0, 20.0], 0, net));
    d.tracks.push(track([25.0, 20.0], [29.2, 20.0], 0, net));
    d
}
fn found(d: &Design, text: &str) -> usize {
    d.drc().iter().filter(|(m, _)| m.contains(text)).count()
}

#[test]
fn a_routed_board_with_vias_is_clean() {
    assert_eq!(board().drc(), Vec::new());
    // without a via the two layers do not meet
    let mut d = board();
    d.vias.remove(0);
    assert_eq!(found(&d, "disconnected: this end"), 2);
    assert_eq!(found(&d, "not fully routed"), 1);
}

#[test]
fn a_short_and_a_clearance_error_are_found() {
    let mut d = board();
    // from the pad of A straight onto the track of MID
    d.tracks.push(track([9.2, 10.0], [12.0, 10.0], 0, "A"));
    assert!(found(&d, "short: ") >= 1, "{:?}", d.drc());
    // 0.1 mm beside the track: too near, and no short
    let mut d = board();
    d.tracks.push(track([13.0, 10.35], [18.0, 10.35], 0, "A"));
    assert_eq!((found(&d, "short"), found(&d, "0.10 mm apart (rule 0.20)")), (0, 1), "{:?}", d.drc());
    // on the other layer it is far enough
    d.tracks.last_mut().unwrap().layer = 1;
    assert_eq!(found(&d, "apart"), 0);
}

#[test]
fn a_square_pads_corner_counts() {
    // The corner of R1 pad 1 (0.8 x 0.95 at 9.2, 10): a track past it at 45°, 0.1 mm from the corner. As a round
    // shape the pad would end 0.2 mm earlier there.
    let mut d = board();
    let pads = d.pads(&d.netlist());
    let p = &pads[0];
    let corner = [p.at[0] - p.size[0] / 2.0, p.at[1] - p.size[1] / 2.0];
    let k = (0.1 + 0.125) / 2f64.sqrt();
    let c = [corner[0] - k, corner[1] - k];
    d.tracks.push(track([c[0] - 2.0, c[1] + 2.0], [c[0] + 2.0, c[1] - 2.0], 0, "B"));
    assert_eq!(found(&d, "R1 pad 1 and track B are 0.10 mm apart"), 1, "{:?}", d.drc());
}

#[test]
fn a_long_round_pad_is_narrow_across() {
    let pad = BoardPad { part: 0, num: "1".into(), at: [0.0, 0.0], size: [1.0, 2.0], round: true, drill: 0.6, slot: 0.0, top: true, net: "A".into() };
    assert!(super::super::inside_pad(&pad, [0.0, 0.9]));
    assert!(!super::super::inside_pad(&pad, [0.9, 0.0]), "0.4 mm beside the copper");
}

#[test]
fn a_track_through_a_pad_or_a_via_joins_it() {
    let mut d = board();
    // one straight track over R1 pad 2 and beyond, instead of one that ends in it
    d.tracks[0].a = [10.5, 10.0];
    d.tracks[0].b = [22.0, 10.0];
    assert_eq!(found(&d, "not fully routed"), 0, "the via stands in the middle of the track");
    assert_eq!(found(&d, "disconnected"), 1, "its far end is loose: {:?}", d.drc());
}

#[test]
fn copper_near_a_rounded_corner() {
    let mut d = board();
    d.board.corner = 5.0;
    // inside the square corner, outside the round one
    d.tracks.push(track([1.0, 1.0], [1.0, 1.2], 0, "A"));
    assert_eq!(found(&d, "track A hangs over the board edge"), 1, "{:?}", d.drc());
}

#[test]
fn a_pour_stays_inside_and_is_checked_for_cuts() {
    let mut d = board();
    d.board.width = 120.0;
    d.board.height = 40.0;
    for p in d.board.inset(d.pour_inset()) {
        let s = Shape::disc(p, 0.0).inside_board(&d.board.outline());
        assert!(s > 0.45, "{p:?} is {s} from the edge");
    }
    // A as a bottom pour joins two through-hole pads, until a track of another net cuts the board in two
    d.parts.push(placed("Pin header, 1 row", "Header 1x2 2.54", "J1", [101.6, 0.0], [5.0, 30.0]));
    d.parts.push(placed("Pin header, 1 row", "Header 1x2 2.54", "J2", [101.6, 25.4], [110.0, 30.0]));
    for k in [2, 3] {
        let p = &d.parts[k];
        let at = p.place(p.sch_pins()[0].1);
        d.labels.push(Label { name: "P".into(), at });
    }
    d.board.pours.push(("P".into(), 1));
    assert_eq!(found(&d, "P"), 0, "{:?}", d.drc());
    d.tracks.push(track([60.0, 0.45], [60.0, 39.55], 1, "Net-(R1-Pad2)"));
    assert_eq!(found(&d, "P: its pour is cut apart"), 1, "{:?}", d.drc());
}

#[test]
fn a_connection_is_picked_whole() {
    let d = board();
    let pads = d.pads(&d.netlist());
    for k in 0..4 {
        let (mut t, mut v, ends) = d.connection(&pads, k);
        t.sort();
        v.sort();
        assert_eq!((t, v), (vec![0, 1, 2, 3], vec![0, 1]), "from track {k}");
        let mut x = ends.map(|e| (e.0[0] * 10.0) as i64);
        x.sort();
        assert_eq!(x, [108, 292]);
    }
    // a branch ends it
    let mut d = board();
    d.tracks.push(track([15.0, 10.0], [15.0, 5.0], 0, "Net-(R1-Pad2)"));
    let (t, v, _) = d.connection(&pads, 4);
    assert_eq!((t, v.len()), (vec![4], 0));
    d.remove_copper(&[0, 1, 2, 3], &[0, 1]);
    assert_eq!((d.tracks.len(), d.vias.len()), (1, 0));
}

#[test]
fn copper_follows_a_renamed_net() {
    // Renumbering changes the name of a net without a label: the tracks have to change with it.
    let mut d = board();
    let before = d.clone();
    d.parts[0].refdes = "R7".into();
    d.carry_nets(&before);
    assert!(d.tracks.iter().all(|t| t.net == "Net-(R7-Pad2)") && d.vias.iter().all(|v| v.net == "Net-(R7-Pad2)"));
    assert_eq!(d.drc(), Vec::new());
    // a label on it
    let before = d.clone();
    d.labels.push(Label { name: "MID".into(), at: [10.16, 0.0] });
    d.carry_nets(&before);
    assert_eq!(d.drc(), Vec::new());
    assert_eq!(d.tracks[0].net, "MID");
    // a part before it taken out: the numbers of all parts after it shift
    let mut d = board();
    d.parts.insert(0, placed("Resistor", "0603", "R9", [0.0, 50.8], [50.0, 30.0]));
    let before = d.clone();
    d.parts.remove(0);
    d.labels.push(Label { name: "MID".into(), at: [10.16, 0.0] });
    d.carry_nets(&before);
    assert_eq!(d.drc(), Vec::new());
    // the wire deleted: the net is gone, and its tracks say so
    let before = d.clone();
    d.wires.clear();
    d.labels.pop();
    d.carry_nets(&before);
    assert_eq!(found(&d, "no longer has that net"), 6, "{:?}", d.drc());
}

#[test]
fn another_package_updates_pads_nets_and_bom_and_flags_the_tracks() {
    let mut d = board();
    d.parts[0].supplier_pn = "C1".into();
    d.parts[0].price = 0.01;
    let before = d.clone();
    assert_eq!(d.change_package(0, "0805", &[]), Vec::<String>::new());
    let pads = d.pads(&d.netlist());
    assert_eq!((pads[1].at[0], pads[1].net.as_str()), (10.95, "Net-(R1-Pad2)"));
    assert_eq!((d.parts[0].supplier_pn.as_str(), d.parts[0].price), ("", 0.0), "the code was for the 0603");
    assert!(d.bom().iter().any(|l| l.footprint == "0805" && l.refs == ["R1"]) && d.bom().len() == 2);
    // the track still ends in the wider pad's copper; on an axial part it does not
    assert_eq!(found(&d, "disconnected"), 0, "{:?}", d.drc());
    d.change_package(0, "Axial 1/4W P10.16", &[]);
    assert_eq!(found(&d, "track on Net-(R1-Pad2) is disconnected"), 1, "{:?}", d.drc());
    assert_eq!(found(&d, "not fully routed"), 0, "its longer reach still meets the track further on");
    d.parts[0].pcb = Some(([10.0, 10.0], 90.0, true));
    assert_eq!((found(&d, "disconnected: this end"), found(&d, "Net-(R1-Pad2) is not fully routed")), (1, 1));
    d.parts[0].pcb = before.parts[0].pcb;
    // and back again: as it was, but for the code that was taken off
    d.change_package(0, "0603", &[]);
    let mut same = before;
    same.parts[0].supplier_pn.clear();
    same.parts[0].price = 0.0;
    assert_eq!(d, same);
}

#[test]
fn a_transistors_tracks_keep_their_nets_when_its_pads_are_numbered_otherwise() {
    // BC547B: B C E are pads 1 3 2 in SOT-23 and 2 1 3 in TO-92, so its unlabelled nets get other names.
    let mut d = Design { name: "t".into(), ..Default::default() };
    d.parts.push(placed("BC547B", "SOT-23", "Q1", [0.0, 0.0], [15.0, 15.0]));
    d.parts.push(placed("Resistor", "0603", "R1", [-25.4, 0.0], [5.0, 15.0]));
    d.wires.push(Wire { a: [-20.32, 0.0], b: [-5.08, 0.0] });
    let nl = d.netlist();
    let base = nl.of_pin[&(0, "1".to_string())].clone();
    d.tracks.push(track([5.8, 15.0], [10.0, 15.0], 0, &base));
    assert_eq!(d.change_package(0, "TO-92", &[]), Vec::<String>::new());
    let net = d.netlist().of_pin[&(0, "2".to_string())].clone();
    assert_ne!(base, net);
    assert_eq!(d.tracks[0].net, net);
}

#[test]
fn every_package_of_every_part_keeps_its_connections() {
    // A stub and a label on every pin; then each package in turn. What cannot follow has to be named.
    let mut lines = 0;
    for l in LIBRARY.iter().filter(|l| l.options.len() > 1 && l.options.len() < 12) {
        for from in l.options {
            let mut d = Design { name: "t".into(), ..Default::default() };
            d.parts.push(placed(l.name, from.footprint, "X1", [0.0, 0.0], [50.0, 50.0]));
            let part = d.parts[0].clone();
            for (k, (_, off, out)) in part.sch_pins().into_iter().enumerate() {
                let (a, b) = (part.place(off), part.place([off[0] + out[0] * 5.08, off[1] + out[1] * 5.08]));
                d.wires.push(Wire { a, b });
                d.labels.push(Label { name: format!("N{k}"), at: b });
            }
            let names = |d: &Design| -> BTreeMap<String, BTreeSet<String>> {
                let mut m: BTreeMap<String, BTreeSet<String>> = BTreeMap::new();
                for ((_, num), net) in d.netlist().of_pin {
                    m.entry(net).or_default().insert(d.parts[0].name_of(&num));
                }
                m
            };
            let was = names(&d);
            for to in l.options.iter().filter(|t| t.footprint != from.footprint) {
                let mut e = d.clone();
                let said = e.change_package(0, to.footprint, &[]);
                let is = names(&e);
                // numbered pins (headers, generic ICs) may be fewer; a named pin may be missing: said, never silent
                if was != is {
                    assert!(!said.is_empty(), "{} {} to {}: {was:?} became {is:?}", l.name, from.footprint, to.footprint);
                }
                lines += 1;
            }
        }
    }
    assert!(lines > 100, "{lines}");
}

#[test]
fn wires_follow_pins_that_move() {
    // An Arduino's chip has its pins in another order in DIP: VCC is another place on the symbol.
    let l = lib_part("ATmega328P").or_else(|| LIBRARY.iter().find(|l| l.name.contains("ATmega328"))).unwrap();
    let mut d = Design { name: "t".into(), ..Default::default() };
    d.parts.push(placed(l.name, l.options[0].footprint, "U1", [0.0, 0.0], [30.0, 20.0]));
    let part = d.parts[0].clone();
    let at = |p: &Part, name: &str| p.sch_pins().iter().find(|(n, _, _)| p.name_of(n) == name).map(|(_, off, _)| p.place(*off)).unwrap();
    d.labels.push(Label { name: "RAIL".into(), at: at(&part, "AREF") });
    assert_eq!(d.change_package(0, l.options[1].footprint, &[]), Vec::<String>::new());
    assert_ne!(at(&part, "AREF"), at(&d.parts[0], "AREF"));
    let nl = d.netlist();
    let (_, num) = &nl.nets["RAIL"][0];
    assert_eq!(d.parts[0].name_of(num), "AREF");
}

#[test]
fn a_footprint_without_the_pins_is_an_error() {
    let mut d = board();
    d.parts[0].footprint = super::super::PACKAGES.iter().find(|p| p.pads.len() == 1).unwrap().name.into();
    assert_eq!(d.pins_without_pads().len(), 1);
    assert_eq!(found(&d, "R1 pin 2 (2) has no pad"), 1);
    assert!(d.erc().iter().any(|e| e.contains("has no pad")));
}

#[test]
fn every_rating_has_a_source() {
    for l in LIBRARY {
        for o in l.options {
            let p = packed(l.name, o.footprint, "X1", [0.0, 0.0]);
            for (text, source) in p.ratings() {
                assert!(!text.is_empty() && (source == TYPICAL || source.starts_with("https://")), "{}: {text} {source}", l.name);
            }
            assert!(p.rating_source().contains("typical: check datasheet") || p.rating_source().starts_with("datasheet: https://"), "{}", l.name);
        }
    }
    let mut d = board();
    d.parts.push(placed("SS14", "SMA", "D1", [50.8, 0.0], [40.0, 10.0]));
    let line = d.bom_csv(1).lines().find(|l| l.contains("SS14")).unwrap().to_string();
    assert!(line.ends_with("\"datasheet: https://www.vishay.com/docs/88746/ss12.pdf\""), "{line}");
    let typical = |t: &str| t.lines().skip(1).filter(|l| l.contains("typical: check datasheet")).count();
    assert_eq!((typical(&d.bom_csv(1)), typical(&d.jlc_bom())), (1, 1), "the resistors");
    // another part number typed in: that sheet says nothing about it
    d.parts[2].mpn = "SS14-XYZ".into();
    assert_eq!(d.parts[2].rating_source(), "typical: check datasheet");
}

#[test]
fn a_route_turns_once_at_45_degrees() {
    assert_eq!(corner([0.0, 0.0], [5.0, 2.0]), Some([2.0, 2.0]));
    assert_eq!(corner([0.0, 0.0], [-1.0, 4.0]), Some([-1.0, 1.0]));
    assert_eq!(corner([0.0, 0.0], [3.0, 3.0]), None);
    assert_eq!(corner([0.0, 0.0], [3.0, 0.0]), None);
    let t = track([0.0, 0.0], [10.0, 0.0], 0, "A");
    assert_eq!(on_track(&t, [4.0, 0.1]), [4.0, 0.0]);
    assert_eq!(on_track(&t, [9.8, 0.1]), [10.0, 0.0]);
}
