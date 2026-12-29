//! Circuits with answers worked out by hand.

use super::*;

const SILICON: Diode = Diode { is: 4.932e-9, n: 1.8, rs: 0.04, bv: 1000.0, ibv: 1e-5 };
const RED: Diode = Diode { is: 3.695e-15, n: 2.5, rs: 5.0, bv: f64::INFINITY, ibv: 1e-5 };
const NPN: Bjt = Bjt { pnp: false, is: 1e-14, bf: 200.0, br: 1.0, vaf: 100.0 };
const FET: Fet = Fet { p_channel: false, vt: 2.0, kp: 0.5, lambda: 0.0, body_diode: true };
const AMP: OpAmp = OpAmp { gain: 1e5, hertz: 1e6 };

fn r(a: Node, b: Node, ohms: f64) -> Element {
    Element::Resistor { a, b, ohms }
}
fn c(a: Node, b: Node, farads: f64) -> Element {
    Element::Capacitor { a, b, farads }
}
fn v(plus: Node, wave: Wave) -> Element {
    Element::Voltage { plus, minus: 0, wave }
}
fn dc(plus: Node, volts: f64) -> Element {
    v(plus, Wave::Dc(volts))
}
fn d(anode: Node, cathode: Node) -> Element {
    Element::Diode { anode, cathode, model: SILICON }
}
fn amp(plus: Node, minus: Node, out: Node, high: Node, low: Node) -> Element {
    Element::OpAmp { plus, minus, out, high, low, model: AMP }
}
fn circuit(elements: Vec<Element>) -> Circuit {
    let nodes = elements.iter().flat_map(|e| e.nodes().0).max().unwrap() + 1;
    Circuit { nodes, elements }
}
fn op(elements: Vec<Element>) -> Solution {
    let c = circuit(elements);
    let s = operating_point(&c).unwrap();
    kirchhoff(&c, &s);
    s
}
fn run(elements: Vec<Element>, stop: f64, from_nothing: bool) -> Vec<Solution> {
    let c = circuit(elements);
    let mut out = Vec::new();
    transient(&c, &Span { stop, from_nothing }, &mut |s| {
        kirchhoff(&c, s);
        out.push(s.clone());
        true
    })
    .unwrap();
    assert!((out.last().unwrap().time - stop).abs() < 1e-9 * stop);
    out
}
/// The currents at every node add up to nothing (in a run, but for what the stray capacitance takes).
fn kirchhoff(c: &Circuit, s: &Solution) {
    let (mut sum, mut size) = (vec![0.0; c.nodes], vec![0.0_f64; c.nodes]);
    for (e, i) in c.elements.iter().zip(&s.currents) {
        let (nodes, n) = e.nodes();
        for k in 0..n {
            sum[nodes[k]] += i[k];
            size[nodes[k]] = size[nodes[k]].max(i[k].abs());
        }
    }
    for n in 1..c.nodes {
        let (part, more) = if s.time > 0.0 { (1e-2, 1e-3) } else { (1e-4, 1e-6) };
        assert!(sum[n].abs() < more + part * size[n] + 2e-12 * s.volts[n].abs(), "node {n} at {} s: {} of {}\n{c:?}\n{s:?}", s.time, sum[n], size[n]);
    }
}
fn near(got: f64, want: f64, off: f64) {
    assert!((got - want).abs() <= off, "{got}, not {want} ± {off}");
}
/// The voltage of `node` at `t`, between the moments worked out.
fn value(run: &[Solution], node: Node, t: f64) -> f64 {
    let k = run.partition_point(|s| s.time < t).clamp(1, run.len() - 1);
    let (a, b) = (&run[k - 1], &run[k]);
    a.volts[node] + (b.volts[node] - a.volts[node]) * (t - a.time) / (b.time - a.time)
}

#[test]
fn divider() {
    // 5 V over 10k and 20k: 3.333 V in the middle, 166.7 µA, 0.833 mW from the source
    let s = op(vec![dc(1, 5.0), r(1, 2, 10e3), r(2, 0, 20e3)]);
    near(s.volts[2], 10.0 / 3.0, 1e-6);
    near(s.currents[1][0], 5.0 / 30e3, 1e-10);
    near(s.currents[0][0], -5.0 / 30e3, 1e-10);
    let c = circuit(vec![dc(1, 5.0), r(1, 2, 10e3), r(2, 0, 20e3)]);
    near(s.power(&c, 0), -25.0 / 30e3, 1e-9);
}

#[test]
fn current_source_switch_and_a_part_with_no_ground() {
    // 2 mA into 1k; the source's current comes out at its plus end
    let s = op(vec![Element::Current { plus: 1, minus: 0, wave: Wave::Dc(2e-3) }, r(1, 0, 1e3)]);
    near(s.volts[1], 2.0, 1e-6);
    let s = op(vec![
        dc(1, 5.0),
        Element::Switch { a: 1, b: 2, closed: true },
        r(2, 0, 100.0),
        Element::Switch { a: 1, b: 3, closed: false },
        r(3, 0, 100.0),
    ]);
    near(s.volts[2], 5.0, 1e-3);
    near(s.volts[3], 0.0, 1e-5);
    // a battery and two resistors joined to ground nowhere: the differences are right all the same
    let s = op(vec![dc(1, 5.0), r(1, 0, 1e3), Element::Voltage { plus: 2, minus: 3, wave: Wave::Dc(9.0) }, r(2, 4, 0.01), r(4, 3, 0.02)]);
    near(s.volts[2] - s.volts[3], 9.0, 1e-6);
    near(s.volts[4] - s.volts[3], 6.0, 1e-6);
}

#[test]
fn capacitor_charges() {
    // 1k and 1 µF on 5 V: 5·(1 − e^(−t/1 ms)); 3.161 V after one time constant
    let run = run(vec![dc(1, 5.0), r(1, 2, 1e3), c(2, 0, 1e-6)], 5e-3, true);
    for k in 0..=10 {
        let t = f64::from(k) * 0.5e-3;
        near(value(&run, 2, t), 5.0 * (1.0 - (-t / 1e-3).exp()), 5e-3);
    }
    near(run[0].currents[1][0], 5e-3, 1e-7);
    assert!(run.len() < 2000, "{}", run.len());
}

#[test]
fn inductor_current_rises() {
    // 10 Ω and 10 mH on 5 V: 0.5·(1 − e^(−t/1 ms)) A
    let run = run(vec![dc(1, 5.0), r(1, 2, 10.0), Element::Inductor { a: 2, b: 0, henries: 10e-3 }], 5e-3, true);
    for s in &run {
        near(s.currents[1][0], 0.5 * (1.0 - (-s.time / 1e-3).exp()), 1e-3);
    }
}

#[test]
fn lc_swings_at_its_own_frequency() {
    // 1 mH and 1 µF, started by a step through 1k: period 2π·√(LC) = 198.7 µs
    let run = run(vec![dc(1, 1.0), r(1, 2, 1e3), Element::Inductor { a: 2, b: 0, henries: 1e-3 }, c(2, 0, 1e-6)], 1e-3, true);
    let up: Vec<f64> = run
        .windows(2)
        .filter(|w| w[0].volts[2] < 0.0 && w[1].volts[2] >= 0.0)
        .map(|w| w[0].time - w[0].volts[2] * (w[1].time - w[0].time) / (w[1].volts[2] - w[0].volts[2]))
        .collect();
    assert!(up.len() >= 4);
    near((up[3] - up[0]) / 3.0, std::f64::consts::TAU * 1e-9_f64.sqrt(), 1e-6);
}

#[test]
fn led_with_a_resistor() {
    // 5 V, 330 Ω, red LED (1.9 V at 10 mA): 5 − 330·i = Vled(i), solved by hand to 9.41 mA
    let s = op(vec![dc(1, 5.0), r(1, 2, 330.0), Element::Diode { anode: 2, cathode: 0, model: RED }]);
    let i = s.currents[1][0];
    near(i, 9.4e-3, 0.1e-3);
    near(s.volts[2], 2.5 * 0.025865 * (i / 3.695e-15).ln() + 5.0 * i, 1e-3);
    // turned round it blocks
    let s = op(vec![dc(1, 5.0), r(1, 2, 330.0), Element::Diode { anode: 0, cathode: 2, model: RED }]);
    near(s.volts[2], 5.0, 1e-6);
}

#[test]
fn zener_holds_its_voltage() {
    let zener = Diode { is: 1e-12, n: 1.5, rs: 1.0, bv: 5.1, ibv: 5e-3 };
    let s = op(vec![dc(1, 12.0), r(1, 2, 1e3), Element::Diode { anode: 0, cathode: 2, model: zener }]);
    near(s.volts[2], 5.1, 0.05);
}

#[test]
fn transistor_switches() {
    // 5 V on the base through 4k7 (0.9 mA), 220 Ω in the collector: saturated, (5 − 0.05)/220 = 22 mA
    let q = |model| Element::Bjt { c: 3, b: 4, e: 0, model };
    let s = op(vec![dc(1, 5.0), r(1, 3, 220.0), r(1, 4, 4.7e3), q(NPN)]);
    assert!(s.volts[3] < 0.2, "{}", s.volts[3]);
    near(s.currents[3][0], 22.3e-3, 0.5e-3);
    near(s.volts[4], 0.74, 0.03);
    near(s.currents[3][1], (5.0 - 0.74) / 4.7e3, 0.02e-3);
    // base at ground: off
    let s = op(vec![dc(1, 5.0), r(1, 3, 220.0), r(4, 0, 4.7e3), q(NPN)]);
    near(s.volts[3], 5.0, 1e-3);
    // in its active range the collector current is 200 times the base's, and 4 % more for the Early effect at 4 V
    let s = op(vec![dc(1, 5.0), r(1, 3, 1e3), r(1, 4, 860e3), q(NPN)]);
    near(s.currents[3][0] / s.currents[3][1], 200.0 * (1.0 + (s.volts[3] - s.volts[4]) / 100.0), 0.1);
    // a PNP, all signs turned
    let s = op(vec![dc(1, -5.0), r(1, 3, 220.0), r(1, 4, 4.7e3), q(Bjt { pnp: true, ..NPN })]);
    near(s.currents[3][0], -22.3e-3, 0.5e-3);
}

#[test]
fn mosfet_by_the_square_law() {
    let q = |model| Element::Fet { d: 3, g: 2, s: 0, model };
    // Vgs 3 V: 0.5/2 · (3 − 2)² = 250 mA in saturation
    let s = op(vec![dc(1, 12.0), dc(2, 3.0), r(1, 3, 10.0), q(FET)]);
    near(s.currents[3][0], 0.25, 1e-3);
    // Vgs 10 V and 100 Ω: fully on, 1/(0.5 · 8) = 0.25 Ω
    let s = op(vec![dc(1, 12.0), dc(2, 10.0), r(1, 3, 100.0), q(FET)]);
    near(s.volts[3], 12.0 * 0.25 / 100.25, 1e-3);
    // the other way round it conducts through its diode even when off
    let s = op(vec![dc(1, -5.0), dc(2, -5.0), r(1, 3, 100.0), q(FET)]);
    near(s.volts[3], -0.75, 0.1);
    let s = op(vec![dc(1, -12.0), dc(2, -3.0), r(1, 3, 10.0), q(Fet { p_channel: true, ..FET })]);
    near(s.currents[3][0], -0.25, 1e-3);
}

#[test]
fn rectifiers() {
    let mains = |peak| Wave::Sine { offset: 0.0, peak, hertz: 50.0 };
    // half wave, 12 V peak, 1k and 100 µF: the peak less a diode; between peaks it falls by about
    // I·T/C = 11.3 mA · 20 ms/100 µF = 2.3 V less a bit for the shorter time and the falling current
    let half = run(vec![v(1, mains(12.0)), d(1, 2), r(2, 0, 1e3), c(2, 0, 100e-6)], 0.1, true);
    let late: Vec<f64> = half.iter().filter(|s| s.time > 0.06).map(|s| s.volts[2]).collect();
    let (low, high) = late.iter().fold((f64::MAX, f64::MIN), |(a, b), v| (a.min(*v), b.max(*v)));
    near(high, 11.3, 0.1);
    // by hand: high·e^(−t/RC) meets the next rise after about 17.6 ms
    near(high - low, high * (1.0 - (-17.6e-3_f64 / 0.1).exp()), 0.1);
    // a bridge without a capacitor: both halves, two diodes less
    let element = Element::Voltage { plus: 1, minus: 2, wave: mains(12.0) };
    let full = run(vec![element, d(1, 3), d(2, 3), d(0, 1), d(0, 2), r(3, 0, 1e3)], 0.04, false);
    for (t, want) in [(5e-3, 10.75), (15e-3, 10.75), (10e-3, 0.0), (25e-3, 10.75)] {
        near(value(&full, 3, t), want, 0.15);
    }
}

#[test]
fn a_coil_switched_off_flies_back() {
    // 100 mA in 10 mH; when the switch opens the diode takes the current at the supply and a diode's drop
    let wave = Wave::Pulse { low: 0.0, high: 5.0, hertz: 100.0, duty: 0.5 };
    let e = |diode: bool| {
        let mut e = vec![
            dc(1, 12.0),
            v(2, wave),
            r(1, 3, 120.0),
            Element::Inductor { a: 3, b: 4, henries: 10e-3 },
            Element::Fet { d: 4, g: 2, s: 0, model: FET },
        ];
        if diode {
            e.push(d(4, 1));
        }
        e
    };
    let with = run(e(true), 20e-3, true);
    near(with.iter().map(|s| s.volts[4]).fold(0.0, f64::max), 12.75, 0.2);
    // with no diode it rises until the stray capacitance has taken the coil's energy: far past any part's rating
    let mut top = 0.0_f64;
    transient(&circuit(e(false)), &Span { stop: 20e-3, from_nothing: true }, &mut |s| {
        top = top.max(s.volts[4]);
        true
    })
    .unwrap();
    assert!(top > 200.0, "{top}");
}

#[test]
fn op_amps() {
    // inverting, gain −10, on ±12 V
    let e = |volts| vec![dc(1, 12.0), dc(2, -12.0), dc(3, volts), r(3, 4, 1e3), r(4, 5, 10e3), amp(0, 4, 5, 1, 2), r(5, 0, 1e3)];
    let s = op(e(0.5));
    near(s.volts[5], -5.0, 1e-3);
    near(s.volts[4], 0.0, 1e-3);
    // its output current, 5 mA to the load and 0.5 mA to the feedback, goes to the lower supply
    near(s.currents[5][4], -5.5e-3, 1e-5);
    // and it stops at its supplies
    near(op(e(2.0)).volts[5], -12.0, 0.02);
    // a follower
    near(op(vec![dc(1, 5.0), dc(2, 2.5), amp(2, 3, 3, 1, 0), r(3, 0, 1e4)]).volts[3], 2.5, 1e-3);
}

#[test]
fn an_oscillator_keeps_its_period() {
    // op-amp with hysteresis (half the output) and 10k with 100 nF: T = 2·RC·ln 3 = 2.197 ms
    let e = vec![dc(1, 10.0), dc(2, -10.0), amp(3, 4, 5, 1, 2), r(5, 3, 10e3), r(3, 0, 10e3), r(5, 4, 10e3), c(4, 0, 100e-9)];
    let run = run(e, 15e-3, true);
    let up: Vec<f64> = run.windows(2).filter(|w| w[0].volts[5] < 0.0 && w[1].volts[5] >= 0.0).map(|w| w[1].time).collect();
    assert!(up.len() >= 5, "{up:?}");
    near((up[4] - up[1]) / 3.0, 2e-3 * 3f64.ln(), 0.04e-3);
}

#[test]
fn a_flip_flop_settles() {
    // two transistors holding each other: any answer that balances will do
    let q = |c, b| Element::Bjt { c, b, e: 0, model: NPN };
    op(vec![dc(1, 5.0), r(1, 2, 1e3), r(1, 3, 1e3), r(2, 4, 10e3), r(3, 5, 10e3), q(2, 5), q(3, 4)]);
}

#[test]
fn circuits_with_no_answer_say_why() {
    let why = |e: Vec<Element>| operating_point(&circuit(e)).unwrap_err();
    assert_eq!(why(vec![dc(1, 5.0), r(1, 0, 1.0), dc(1, 3.0)]), Error::SourceLoop { element: 2 });
    assert_eq!(why(vec![Element::Current { plus: 1, minus: 0, wave: Wave::Dc(1.0) }, c(1, 0, 1e-6)]), Error::NoPath { node: 1 });
    assert_eq!(operating_point(&Circuit::default()), Err(Error::Empty));
    assert_eq!(why(vec![r(1, 2, 1.0); 9000]), Error::TooBig);
    assert_eq!(why((0..500).map(|n| r(n, n + 1, 1.0)).collect()), Error::TooBig);
    let fast = circuit(vec![v(1, Wave::Sine { offset: 0.0, peak: 1.0, hertz: 1e6 }), r(1, 0, 1.0)]);
    assert_eq!(transient(&fast, &Span { stop: 10.0, from_nothing: true }, &mut |_| true), Err(Error::TooLong));
    let mut count = 0;
    let stop = transient(&fast, &Span { stop: 1e-3, from_nothing: true }, &mut |_| {
        count += 1;
        count < 5
    });
    assert_eq!((stop, count), (Err(Error::Stopped), 5));
}

#[test]
fn a_circuit_that_cannot_settle_says_where() {
    // an op-amp whose supply is its own output: the output stays a little below its supply, which is itself
    let c = circuit(vec![dc(1, 5.0), amp(1, 0, 2, 2, 0), r(2, 0, 1e3)]);
    assert_eq!(operating_point(&c), Err(Error::NotSettled { time: None, node: 2 }));
}

#[test]
fn bad_values_are_refused_and_wild_ones_end() {
    let bad = [f64::NAN, f64::INFINITY, -1.0, 0.0];
    for b in bad {
        for e in [r(1, 0, b), c(1, 0, b), Element::Inductor { a: 1, b: 0, henries: b }] {
            assert_eq!(operating_point(&circuit(vec![dc(1, 1.0), e])), Err(Error::BadValue { element: 1 }));
        }
        let _ = transient(&circuit(vec![dc(1, 1.0), r(1, 0, 1.0)]), &Span { stop: b, from_nothing: true }, &mut |_| true).unwrap_err();
    }
    assert_eq!(operating_point(&Circuit { nodes: 2, elements: vec![r(1, 7, 1.0)] }), Err(Error::BadValue { element: 0 }));
    // random circuits of every part: an answer that obeys Kirchhoff, or an error
    let mut seed = 12345_u64;
    let mut dice = |n: u64| {
        seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
        (seed >> 33) % n
    };
    let (mut fine, mut total) = (0, 0);
    for _ in 0..400 {
        let mut e = vec![dc(1, 12.0), r(1, 2, 1e3)];
        for _ in 0..8 {
            let mut n = || dice(7) as usize;
            let (a, b, x) = (n(), n(), n());
            let size = 10f64.powi(dice(7) as i32);
            e.push(match dice(9) {
                0 | 1 => r(a, b, size),
                2 => c(a, b, 1e-9 * size),
                3 => Element::Inductor { a, b, henries: 1e-6 * size },
                4 => d(a, b),
                5 => Element::Bjt { c: a, b, e: x, model: Bjt { pnp: dice(2) == 0, ..NPN } },
                6 => Element::Fet { d: a, g: b, s: x, model: Fet { p_channel: dice(2) == 0, ..FET } },
                7 => Element::Diode { anode: a, cathode: b, model: RED },
                _ => amp(a, b, x, 1, 0),
            });
        }
        let c = circuit(e);
        let answer = operating_point(&c);
        if matches!(answer, Err(Error::SourceLoop { .. })) {
            continue;
        }
        total += 1;
        if let Ok(s) = answer {
            kirchhoff(&c, &s);
            fine += 1;
        } else {
            println!("{answer:?} {c:?}");
        }
        let mut steps = 0;
        let _ = transient(&c, &Span { stop: 1e-3, from_nothing: true }, &mut |s| {
            assert!(s.volts.iter().all(|v| v.is_finite()));
            steps += 1;
            steps < 300
        });
    }
    println!("{fine} of {total}");
    assert!(fine * 100 >= total * 97, "{fine} of {total}");
}
