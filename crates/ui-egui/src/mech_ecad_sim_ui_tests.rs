use super::*;
use crate::mech_ecad_model::{Part, Wire, lib_part};

/// V1 (a 5 V square wave), R1 and an LED in a loop to ground, drawn with wires.
fn blinker() -> Design {
    let mut d = Design { name: "blinker".into(), ..Default::default() };
    let mut add = |lib: &str, refdes: &str, value: &str, at: P| {
        let mut p = Part::from_lib(lib_part(lib).unwrap(), 0, refdes.into(), at, 0);
        if !value.is_empty() {
            p.value = value.into();
        }
        d.parts.push(p);
    };
    add("Voltage source", "V1", "5V 200Hz 50%", [0.0, 20.32]);
    add("Resistor", "R1", "330", [20.32, 0.0]);
    add("LED, red", "D1", "", [45.72, 0.0]);
    let pin = |k: usize, name: &str, pad: &str| {
        let num = d.parts[k].slot(name, pad);
        d.parts[k].place(d.parts[k].sch_pins().into_iter().find(|p| p.0 == num).unwrap().1)
    };
    let (plus, minus) = (pin(0, "+", "1"), pin(0, "-", "2"));
    let (a, b) = (pin(1, "1", "1"), pin(1, "2", "2"));
    let (anode, cathode) = (pin(2, "A", "2"), pin(2, "K", "1"));
    let corner = [plus[0], a[1]];
    d.wires.extend([Wire { a: plus, b: corner }, Wire { a: corner, b: a }]);
    let (near, far) = if anode[0] < cathode[0] { (anode, cathode) } else { (cathode, anode) };
    if near == anode {
        d.wires.push(Wire { a: b, b: near });
    } else {
        // the anode is on the far side: around the LED
        d.wires.extend([Wire { a: b, b: [b[0], -12.7] }, Wire { a: [b[0], -12.7], b: [far[0], -12.7] }, Wire { a: [far[0], -12.7], b: far }]);
    }
    for at in [minus, cathode] {
        d.parts.push(Part::from_lib(lib_part("GND").unwrap(), 0, "#PWR".into(), at, 0));
    }
    d
}

#[test]
fn numbers_read_like_a_meters() {
    let all =
        [(0.0094, "A", "9.4 mA"), (5.0, "V", "5 V"), (-12.0, "V", "-12 V"), (1234.0, "V", "1.23 kV"), (100e-6, "s", "100 µs"), (0.0, "A", "0 A")];
    for (v, unit, want) in all {
        assert_eq!(eng(v, unit), want);
    }
    assert_eq!((volt(3e-7), amp(2e-12)), ("0 V".into(), "0 A".into()));
    assert_eq!((step(0.01, 10.0), step(5.3, 4.0), step(0.0, 3.0)), (0.001, 2.0, 1.0));
}

#[test]
fn every_problem_and_warning_has_words() {
    let _catalogs = crate::scenario::Harness::new();
    let d = blinker();
    let s = || "X".to_string();
    let all = [
        Problem::Nothing,
        Problem::NoGround,
        Problem::NoSource,
        Problem::Rail(s()),
        Problem::Joined(s(), s()),
        Problem::Value(s(), s()),
        Problem::Short(s()),
        Problem::NoPath(s()),
        Problem::NotSettled(s(), None),
        Problem::NotSettled(s(), Some(0.002)),
        Problem::TooBig,
        Problem::TooLong,
        Problem::Stopped,
    ];
    for p in &all {
        let text = problem(p);
        assert!(!text.starts_with("sim.") && !text.contains('{'), "{text}");
    }
    assert!(problem(&all[9]).contains("2 ms"));
    for quantity in [Quantity::Volts, Quantity::Amps, Quantity::MeanAmps, Quantity::MeanWatts, Quantity::Backwards] {
        let text = warning(&d, &Warning { part: 1, quantity, value: 0.2, limit: 0.1 });
        assert!(text.contains("R1") && text.contains("200 m") && !text.contains('{'), "{text}");
    }
}

#[test]
fn a_run_from_the_editor_draws_its_plot_and_readings() {
    let mut h = crate::scenario::Harness::new();
    let ctx = h.ctx.clone();
    let s = &mut h.app.mechatronics.ui.ecad;
    s.d = blinker();
    s.loaded = true;
    s.sim.open = true;
    s.sim.time = "20ms".into();
    s.d.sim.seconds = 0.02;
    let d = s.d.clone();
    s.sim.start(&d, true, &ctx);
    settle(&mut h);
    let s = &h.app.mechatronics.ui.ecad;
    let (run, done) = s.sim.fresh(&s.d).expect("a result of this schematic");
    assert!(run.over_time && run.warnings.is_empty(), "{:?}", run.warnings);
    // a voltage on each of the two nets but ground, on the drawing; the source's wave is plotted
    assert_eq!(done.places.len(), 2);
    assert!(s.sim.traces.iter().any(|t| matches!(t, Trace::Net(_))) && s.sim.traces.len() == 2, "{:?}", s.sim.traces);
    // drawn, with a current too, in the editor's own layout
    h.app.mechatronics.ui.ecad.sim.traces.push(Trace::Part("D1".into()));
    h.app.mechatronics.ui.ecad.sel = Some(2);
    let mut words = Vec::new();
    fn read(shape: &Shape, clip: Rect, words: &mut Vec<String>) {
        match shape {
            Shape::Text(t) if clip.intersects(t.visual_bounding_rect()) => words.push(t.galley.text().to_owned()),
            Shape::Vec(v) => v.iter().for_each(|s| read(s, clip, words)),
            _ => {}
        }
    }
    for _ in 0..2 {
        words.clear();
        let input = egui::RawInput { screen_rect: Some(Rect::from_min_size(Pos2::ZERO, vec2(1400.0, 900.0))), ..Default::default() };
        let mut out = ctx.run_ui(input, |ui| super::super::schematic(&mut h.app.mechatronics.ui.ecad, ui));
        out.textures_delta.clear();
        out.shapes.iter().for_each(|s| read(&s.shape, s.clip_rect, &mut words));
    }
    for want in ["Voltages and currents", "D1 current", "20 ms"] {
        assert!(words.iter().any(|w| w == want), "{want} in {words:?}");
    }
    assert!(words.iter().any(|w| w.ends_with(" mA") || w.ends_with(" A")), "{words:?}");
    // another value: the result is old, and is no longer shown
    let s = &mut h.app.mechatronics.ui.ecad;
    s.d.parts[1].value = "10k".into();
    assert!(s.sim.fresh(&s.d).is_none());
}

fn settle(h: &mut crate::scenario::Harness) {
    for _ in 0..2000 {
        h.app.mechatronics.ui.ecad.sim.poll();
        if h.app.mechatronics.ui.ecad.sim.job.is_none() {
            return;
        }
        std::thread::sleep(std::time::Duration::from_millis(5));
    }
    panic!("the run did not end");
}
