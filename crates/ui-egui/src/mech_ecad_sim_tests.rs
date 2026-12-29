use super::*;
use crate::mech_ecad_model::{LIBRARY, Label, lib_part};

/// A schematic by nets: each part with the nets of its pins, joined by labels. Power symbols are parts too.
fn schematic(parts: &[(&str, &str, &str, &[(&str, &str)])]) -> Design {
    let mut d = Design::default();
    for (k, (lib, refdes, value, nets)) in parts.iter().enumerate() {
        let l = lib_part(lib).unwrap_or_else(|| panic!("{lib}"));
        let mut p = Part::from_lib(l, 0, refdes.to_string(), [100.0 * k as f64, 0.0], 0);
        if !value.is_empty() {
            p.value = value.to_string();
        }
        for (name, net) in *nets {
            let num =
                p.pin_table().into_iter().find(|(_, n)| n == name).map_or_else(|| p.slot(name, if *name == "-" { "2" } else { "1" }), |(n, _)| n);
            let (_, off, _) = p.sch_pins().into_iter().find(|(n, _, _)| *n == num).unwrap_or_else(|| panic!("{refdes} {name}"));
            if *net == "GND" || net.starts_with(['+', '-']) || *net == "VCC" {
                let symbol = lib_part(net).unwrap_or_else(|| panic!("{net}"));
                d.parts.push(Part::from_lib(symbol, 0, "#PWR".into(), p.place(off), 0));
            } else {
                d.labels.push(Label { name: net.to_string(), at: p.place(off) });
            }
        }
        d.parts.push(p);
    }
    d
}
fn now(d: &Design) -> Run {
    simulate(d, false, &Progress::default()).unwrap_or_else(|e| panic!("{e:?}"))
}
fn over(d: &mut Design, seconds: f64) -> Run {
    d.sim.seconds = seconds;
    simulate(d, true, &Progress::default()).unwrap_or_else(|e| panic!("{e:?}"))
}
fn why(d: &Design) -> Problem {
    simulate(d, false, &Progress::default()).unwrap_err()
}
fn volts(r: &Run, net: &str, t: f64) -> f64 {
    let n = r.nets.iter().position(|n| n == net).unwrap_or_else(|| panic!("{net} in {:?}", r.nets));
    f64::from(r.at(t).unwrap().volts[n])
}
fn amps(d: &Design, r: &Run, refdes: &str, t: f64) -> f64 {
    let k = r.shown.iter().position(|s| d.parts[s.part].refdes == refdes).unwrap_or_else(|| panic!("{refdes}"));
    f64::from(r.at(t).unwrap().amps[k])
}
fn warned(d: &Design, r: &Run) -> Vec<(String, Quantity)> {
    r.warnings.iter().map(|w| (d.parts[w.part].refdes.clone(), w.quantity)).collect()
}
fn near(got: f64, want: f64, off: f64) {
    assert!((got - want).abs() <= off, "{got}, not {want} ± {off}");
}

#[test]
fn a_divider_and_its_ratings() {
    // 12 V over 100 Ω and 200 Ω: 8 V, 40 mA; 0.16 W and 0.32 W in 0603 resistors good for 0.1 W
    let d = schematic(&[("Resistor", "R1", "100", &[("1", "+12V"), ("2", "OUT")]), ("Resistor", "R2", "200", &[("1", "OUT"), ("2", "GND")])]);
    let r = now(&d);
    near(volts(&r, "OUT", 0.0), 8.0, 1e-4);
    near(amps(&d, &r, "R1", 0.0), 0.04, 1e-6);
    assert_eq!(warned(&d, &r), [("R1".into(), Quantity::MeanWatts), ("R2".into(), Quantity::MeanWatts)]);
    near(r.warnings[0].value, 0.16, 1e-4);
    assert_eq!(r.warnings[0].limit, 0.1);
    let mut d = d;
    for p in &mut d.parts {
        p.value = p.value.replace("00", "0k");
    }
    assert!(now(&d).warnings.is_empty());
}

#[test]
fn an_rc_charges() {
    // 10k and 1 µF on 5 V: 5·(1 − e^(−t/10 ms))
    let mut d =
        schematic(&[("Resistor", "R1", "10k", &[("1", "+5V"), ("2", "OUT")]), ("Capacitor, ceramic", "C1", "1u 16V", &[("1", "OUT"), ("2", "GND")])]);
    let r = over(&mut d, 0.05);
    for t in [0.0, 0.005, 0.01, 0.02, 0.05] {
        near(volts(&r, "OUT", t), 5.0 * (1.0 - (-t / 0.01_f64).exp()), 0.03);
    }
    near(amps(&d, &r, "R1", 0.0), 0.5e-3, 1e-7);
    assert!(r.warnings.is_empty() && r.unchecked.is_empty());
    // already on: full from the start
    d.sim.from_nothing = false;
    near(volts(&over(&mut d, 0.05), "OUT", 0.0), 5.0, 1e-3);
    // and on 5 V a 4 V capacitor is past its rating
    d.parts.iter_mut().find(|p| p.refdes == "C1").unwrap().value = "1u 4V".into();
    assert_eq!(warned(&d, &now(&d)), [("C1".into(), Quantity::Volts)]);
}

#[test]
fn an_led_needs_its_resistor() {
    // a red LED has 1.9 V at 10 mA: (5 − 1.9)/330 = 9.4 mA
    let parts = |ohms| schematic(&[("Resistor", "R1", ohms, &[("1", "+5V"), ("2", "X")]), ("LED, red", "D1", "", &[("A", "X"), ("K", "GND")])]);
    let d = parts("330");
    let r = now(&d);
    near(amps(&d, &r, "D1", 0.0), 9.4e-3, 0.1e-3);
    near(volts(&r, "X", 0.0), 1.9, 0.02);
    assert!(r.warnings.is_empty());
    let d = parts("47");
    assert!(warned(&d, &now(&d)).contains(&("D1".into(), Quantity::MeanAmps)));
}

#[test]
fn a_transistor_switches_a_load() {
    // 5 V through 1k: 4.2 mA into the base; 12 V through 120 Ω: just under 100 mA, saturated
    let d = |on| {
        schematic(&[
            ("Resistor", "R1", "1k", &[("1", if on { "+5V" } else { "GND" }), ("2", "B")]),
            ("Resistor", "R2", "120", &[("1", "+12V"), ("2", "C")]),
            ("2N2222A", "Q1", "", &[("B", "B"), ("C", "C"), ("E", "GND")]),
        ])
    };
    let (on, off) = (d(true), d(false));
    let r = now(&on);
    assert!(volts(&r, "C", 0.0) < 0.3);
    near(amps(&on, &r, "Q1", 0.0), 12.0 / 120.0, 2e-3);
    assert_eq!(warned(&on, &r), [("R2".into(), Quantity::MeanWatts)]);
    near(volts(&now(&off), "C", 0.0), 12.0, 1e-3);
}

#[test]
fn rectifiers_smooth_the_mains() {
    // 12 V peak, one diode, 470 µF and 1k: about 11.2 V, falling 0.45 V between peaks (I·T/C)
    let mut d = schematic(&[
        ("Voltage source", "V1", "12V 50Hz", &[("+", "AC"), ("-", "GND")]),
        ("1N4007", "D1", "", &[("A", "AC"), ("K", "OUT")]),
        ("Capacitor, electrolytic", "C1", "470u 16V", &[("1", "OUT"), ("2", "GND")]),
        ("Resistor", "R1", "1k", &[("1", "OUT"), ("2", "GND")]),
    ]);
    let r = over(&mut d, 0.1);
    let late: Vec<f64> = (600..1000).map(|k| volts(&r, "OUT", f64::from(k) * 1e-4)).collect();
    let (low, high) = late.iter().fold((f64::MAX, f64::MIN), |(a, b), v| (a.min(*v), b.max(*v)));
    near(high, 11.3, 0.1);
    near(high - low, 11.2e-3 * 0.0185 / 470e-6, 0.05);
    // the bridge in one package, both halves of the wave
    let mut d = schematic(&[
        ("Voltage source", "V1", "12V 50Hz", &[("+", "A"), ("-", "B")]),
        ("Bridge rectifier MB6S", "D1", "", &[("AC1", "A"), ("AC2", "B"), ("+", "OUT"), ("-", "GND")]),
        ("Resistor", "R1", "1k", &[("1", "OUT"), ("2", "GND")]),
    ]);
    let r = over(&mut d, 0.02);
    near(volts(&r, "OUT", 0.005), 10.7, 0.2);
    near(volts(&r, "OUT", 0.015), 10.7, 0.2);
}

#[test]
fn an_op_amp_a_switch_and_a_potentiometer() {
    // LM358 with gain 1 + 10k/10k on half of 5 V from a potentiometer turned to a quarter
    let mut d = schematic(&[
        ("Potentiometer", "RV1", "10k", &[("1", "GND"), ("W", "IN"), ("3", "+5V")]),
        ("LM358", "U1", "", &[("IN1+", "IN"), ("IN1-", "FB"), ("OUT1", "OUT"), ("V+", "+12V"), ("V-", "GND")]),
        ("Resistor", "R1", "10k", &[("1", "OUT"), ("2", "FB")]),
        ("Resistor", "R2", "10k", &[("1", "FB"), ("2", "GND")]),
        ("Push button", "SW1", "", &[("1", "OUT"), ("2", "LOAD")]),
        ("Resistor", "R3", "1k", &[("1", "LOAD"), ("2", "GND")]),
    ]);
    let set = |d: &mut Design, r: &str, v| d.parts.iter_mut().find(|p| p.refdes == r).unwrap().setting = Some(v);
    near(volts(&now(&d), "OUT", 0.0), 5.0, 1e-3);
    set(&mut d, "RV1", 0.25);
    let r = now(&d);
    near(volts(&r, "OUT", 0.0), 2.5, 1e-3);
    near(volts(&r, "LOAD", 0.0), 0.0, 1e-4);
    set(&mut d, "SW1", 1.0);
    near(volts(&now(&d), "LOAD", 0.0), 2.5, 1e-3);
}

#[test]
fn parts_without_a_model_are_named() {
    let d = schematic(&[
        ("Resistor", "R1", "1k", &[("1", "+5V"), ("2", "OUT")]),
        ("NE555", "U1", "", &[("OUT", "OUT")]),
        ("JST XH", "J1", "", &[]),
        ("Inductor", "L1", "10u", &[("1", "OUT"), ("2", "GND")]),
    ]);
    let r = now(&d);
    assert_eq!(names(&d, &r.left_out), "U1 (NE555)");
    assert!(names(&d, &r.unchecked).starts_with("L1"));
    // every library part is simulated, named as left out, a connector, or a bare pad: nothing slips through
    for l in LIBRARY.iter().filter(|l| !matches!(l.kind, Kind::Power | Kind::Ground | Kind::TestPoint)) {
        let mut d = schematic(&[("Voltage source", "V9", "5V", &[("+", "X"), ("-", "GND")]), ("Resistor", "R9", "1k", &[("1", "X"), ("2", "GND")])]);
        d.parts.push(Part::from_lib(l, 0, "Z1".into(), [900.0, 900.0], 0));
        let z = d.parts.len() - 1;
        let b = build(&d, &d.netlist()).unwrap_or_else(|e| panic!("{}: {e:?}", l.name));
        let op_amp = l.tags.contains("op-amp");
        let known = b.shown.iter().any(|s| s.part == z) || b.left_out.contains(&z) || b.open.contains(&z);
        assert!(known || l.name == "Mounting hole", "{}", l.name);
        assert!(l.spice.is_empty() || b.shown.iter().any(|s| s.part == z), "{} has a model", l.name);
        assert!(!op_amp || b.left_out.contains(&z), "{}: nothing is on its output", l.name);
    }
}

#[test]
fn problems_are_told_in_the_schematics_names() {
    let r = |refdes: &'static str,
             a: &'static str,
             b: &'static str|
     -> (&'static str, &'static str, &'static str, &'static [(&'static str, &'static str)]) {
        ("Resistor", refdes, "1k", Box::leak(Box::new([("1", a), ("2", b)])))
    };
    assert_eq!(why(&Design::default()), Problem::Nothing);
    assert_eq!(why(&schematic(&[r("R1", "A", "GND")])), Problem::NoSource);
    assert_eq!(why(&schematic(&[r("R1", "+5V", "B"), r("R2", "B", "C")])), Problem::NoGround);
    let mut d = schematic(&[r("R1", "VCC", "GND")]);
    assert_eq!(why(&d), Problem::Rail("VCC".into()));
    d.sim.rails.insert("VCC".into(), 3.3);
    near(volts(&now(&d), "VCC", 0.0), 3.3, 1e-6);
    let mut d = schematic(&[r("R1", "+5V", "GND")]);
    d.parts.iter_mut().find(|p| p.refdes == "R1").unwrap().value = "ten".into();
    assert_eq!(why(&d), Problem::Value("R1".into(), "ten".into()));
    // two sources on one net; a rail and a battery on one net are one supply
    let two = schematic(&[
        ("Voltage source", "V1", "5V", &[("+", "A"), ("-", "GND")]),
        ("Voltage source", "V2", "3V", &[("+", "A"), ("-", "GND")]),
        r("R1", "A", "GND"),
    ]);
    assert_eq!(why(&two), Problem::Short("V2".into()));
    let battery = schematic(&[("Voltage source", "V1", "9V", &[("+", "VCC"), ("-", "GND")]), r("R1", "VCC", "GND")]);
    near(volts(&now(&battery), "VCC", 0.0), 9.0, 1e-6);
    // +5V wired to ground
    let mut d = schematic(&[r("R1", "+5V", "GND")]);
    let at = |d: &Design, v: &str| d.parts.iter().find(|p| p.value == v).unwrap().at;
    let w = m::Wire { a: at(&d, "+5V"), b: at(&d, "GND") };
    d.wires.push(w);
    assert_eq!(why(&d), Problem::Joined("+5V".into(), "GND".into()));
    let open =
        schematic(&[("Current source", "I1", "10mA", &[("+", "A"), ("-", "GND")]), ("Capacitor, ceramic", "C1", "", &[("1", "A"), ("2", "GND")])]);
    assert_eq!(why(&open), Problem::NoPath("A".into()));
}

#[test]
fn a_schematic_that_does_not_settle_says_where() {
    // the op-amp's positive supply is its own output: no voltage there balances
    let d = schematic(&[
        ("Resistor", "R1", "1k", &[("1", "OUT"), ("2", "GND")]),
        ("MCP6001", "U1", "", &[("IN+", "+5V"), ("IN-", "GND"), ("OUT", "OUT"), ("VDD", "OUT"), ("VSS", "GND")]),
    ]);
    assert_eq!(why(&d), Problem::NotSettled("OUT".into(), None));
    let e = simulate(&d, true, &Progress::default());
    assert!(matches!(e, Err(Problem::NotSettled(..))), "{e:?}");
}

#[test]
fn a_long_run_keeps_its_ends_and_can_be_stopped() {
    let mut d = schematic(&[
        ("Voltage source", "V1", "5V 1kHz 50%", &[("+", "A"), ("-", "GND")]),
        ("Resistor", "R1", "1k", &[("1", "A"), ("2", "B")]),
        ("Capacitor, ceramic", "C1", "100n", &[("1", "B"), ("2", "GND")]),
    ]);
    let r = over(&mut d, 0.3);
    assert!(r.samples.len() <= KEPT + 1 && r.samples.len() > KEPT / 4, "{}", r.samples.len());
    assert_eq!((r.samples[0].time, r.samples.last().unwrap().time), (0.0, 0.3));
    let p = Progress::default();
    p.stop();
    assert_eq!(simulate(&d, true, &p), Err(Problem::Stopped));
    d.sim.seconds = 1e5;
    assert_eq!(simulate(&d, true, &Progress::default()), Err(Problem::TooLong));
}

#[test]
fn a_moved_part_makes_a_result_old_but_a_routed_board_does_not() {
    let a = schematic(&[("Resistor", "R1", "1k", &[("1", "+5V"), ("2", "GND")])]);
    let mut b = a.clone();
    b.update_board();
    assert!(same_schematic(&a, &b));
    b.parts[2].setting = Some(1.0);
    assert!(!same_schematic(&a, &b));
}

#[path = "mech_ecad_ngspice_tests.rs"]
mod ngspice;
