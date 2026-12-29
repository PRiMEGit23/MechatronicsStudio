//! Simulating a schematic: the drawn parts as a circuit for `mstudio-circuit`, the run, and the check
//! of every part against what it stands. No UI: `mech_ecad_sim_ui.rs` draws what this works out.
//!
//! The models are approximate, worked out from each part's headline ratings (`components.py`), and the
//! same ones the SPICE netlist has. A part without one is left out and named, never guessed at.
use std::collections::{BTreeMap, HashMap};
use std::sync::atomic::{AtomicU32, Ordering};

use mstudio_circuit::{Bjt, Circuit, Diode, Element, Error, Fet, Node, OpAmp, Solution, Span, Wave, operating_point, transient};

use crate::mech_ecad_model::{self as m, Design, Kind, Netlist, Part};

/// The most moments kept for the plot; a longer run keeps every second one, then every fourth.
const KEPT: usize = 6000;
/// How far past its rating a part may be before it is worth a warning.
const MARGIN: f64 = 1.005;

/// Why a schematic cannot be simulated.
#[derive(Clone, Debug, PartialEq)]
pub enum Problem {
    /// Nothing on it can be simulated.
    Nothing,
    NoGround,
    /// No source and no power symbol.
    NoSource,
    /// A power symbol whose name says no voltage, and none was given.
    Rail(String),
    /// Two power symbols on one net.
    Joined(String, String),
    /// A part's value cannot be read.
    Value(String, String),
    /// A source is short-circuited by another, by a rail or by an op-amp's output.
    Short(String),
    /// A current source's current has nowhere to go; the net.
    NoPath(String),
    /// It did not settle; the net, and when.
    NotSettled(String, Option<f64>),
    TooBig,
    TooLong,
    Stopped,
}

/// What a limit is on.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Quantity {
    Volts,
    Amps,
    /// The current on average.
    MeanAmps,
    /// The power on average.
    MeanWatts,
    /// A polarized capacitor's voltage the wrong way round.
    Backwards,
}

/// A part past its rating.
#[derive(Clone, Debug, PartialEq)]
pub struct Warning {
    pub part: usize,
    pub quantity: Quantity,
    pub value: f64,
    pub limit: f64,
}

/// How a limit's quantity is read from a solution.
#[derive(Clone, Debug)]
enum Measure {
    /// The voltage from one node to another, in one direction.
    Drop(Node, Node),
    /// The voltage between two nodes, either way.
    Across(Node, Node),
    /// The sum of currents into terminals: (element, terminal).
    Into(Vec<(usize, usize)>),
    /// The power of elements.
    Power(Vec<usize>),
}

struct Check {
    part: usize,
    quantity: Quantity,
    measure: Measure,
    limit: f64,
    top: f64,
    sum: f64,
}

/// A part whose current is shown.
#[derive(Clone, Debug, PartialEq)]
pub struct Shown {
    pub part: usize,
    /// The pad where the current is measured, into the part.
    pub pad: String,
    into: Vec<(usize, usize)>,
    elements: Vec<usize>,
}

/// What an element of the circuit is on the schematic.
#[derive(Clone, Debug)]
enum Owner {
    Part(usize),
    Rail(String),
}

/// A schematic as a circuit.
pub struct Built {
    pub circuit: Circuit,
    /// Each node's net (ground first); a pin on no net has a node with no name.
    pub nets: Vec<String>,
    pub shown: Vec<Shown>,
    /// Parts without a model.
    pub left_out: Vec<usize>,
    /// Connectors: nothing is plugged into them.
    pub open: Vec<usize>,
    /// Simulated parts whose limits are not known.
    pub unchecked: Vec<usize>,
    owner: Vec<Owner>,
    checks: Vec<Check>,
}

/// One moment: every net's voltage and every shown part's current and power.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Sample {
    pub time: f64,
    pub volts: Vec<f32>,
    pub amps: Vec<f32>,
    pub watts: Vec<f32>,
}

/// What a simulation found.
#[derive(Clone, Debug, PartialEq)]
pub struct Run {
    /// Whether it covers a time; else it is the operating point, one sample.
    pub over_time: bool,
    pub nets: Vec<String>,
    pub shown: Vec<Shown>,
    pub samples: Vec<Sample>,
    pub warnings: Vec<Warning>,
    pub left_out: Vec<usize>,
    pub open: Vec<usize>,
    pub unchecked: Vec<usize>,
}

impl Run {
    /// The moment at `time`, or the nearest kept one before it.
    pub fn at(&self, time: f64) -> Option<&Sample> {
        let k = self.samples.partition_point(|s| s.time <= time);
        self.samples.get(k.saturating_sub(1))
    }
}

/// A model's numbers: "D(IS=1e-12 N=1.5)" has IS and N.
fn model(text: &str) -> HashMap<&str, f64> {
    let inside = text.split_once('(').map_or("", |(_, t)| t.trim_end_matches(')'));
    inside.split_whitespace().filter_map(|w| w.split_once('=')).filter_map(|(k, v)| Some((k, number(v)?))).collect()
}

/// A SPICE number: 1.5e-12, or 10u.
fn number(text: &str) -> Option<f64> {
    text.parse().ok().or_else(|| m::parse_value(text))
}

fn diode(p: &HashMap<&str, f64>, zener: Option<f64>) -> Option<Diode> {
    let get = |k: &str| p.get(k).copied();
    let (bv, ibv) = zener.map_or((get("BV").unwrap_or(f64::INFINITY), get("IBV").unwrap_or(1e-5)), |v| (v, 5e-3));
    Some(Diode { is: get("IS")?, n: get("N").unwrap_or(1.0), rs: get("RS").unwrap_or(0.0), bv, ibv })
}

/// A capacitor's rated voltage, from a value such as "100u 16V".
fn rated_volts(value: &str) -> Option<f64> {
    value.split_whitespace().skip(1).find(|w| w.to_ascii_uppercase().contains('V')).and_then(m::parse_value).filter(|v| *v > 0.0)
}

/// An op-amp's unity-gain frequency, from ratings such as "Dual, 3–32 V, 0.7 MHz".
fn megahertz(ratings: &str) -> Option<f64> {
    let before = ratings.split(" MHz").next().filter(|b| b.len() < ratings.len())?;
    before.rsplit([' ', ',']).next()?.parse().ok()
}

/// Turn the schematic into a circuit.
pub fn build(d: &Design, nl: &Netlist) -> Result<Built, Problem> {
    let mut nets = vec!["GND".to_string()];
    let mut node_of: HashMap<&str, Node> = HashMap::new();
    for net in nl.nets.keys() {
        if m::is_ground(net) {
            node_of.insert(net, 0);
        } else {
            node_of.insert(net, nets.len());
            nets.push(net.clone());
        }
    }
    let grounded = nl.nets.keys().any(|n| m::is_ground(n)) || nl.rails.keys().any(|n| m::is_ground(n));
    let mut b = Built {
        circuit: Circuit::default(),
        nets,
        shown: Vec::new(),
        left_out: Vec::new(),
        open: Vec::new(),
        unchecked: Vec::new(),
        owner: Vec::new(),
        checks: Vec::new(),
    };
    let mut held: Vec<Node> = Vec::new();
    let mut driven = false;
    for (i, p) in d.parts.iter().enumerate().filter(|(_, p)| !p.is_power()) {
        let mut pin = |name: &str, pad: &str| -> Node {
            let num = p.slot(name, pad);
            match nl.of_pin.get(&(i, num)).and_then(|n| node_of.get(n.as_str())) {
                Some(n) => *n,
                None => {
                    b.nets.push(String::new());
                    b.nets.len() - 1
                }
            }
        };
        let value =
            || m::parse_value(&p.value).filter(|v| v.is_finite() && *v > 0.0).ok_or_else(|| Problem::Value(p.refdes.clone(), p.value.clone()));
        let lib = p.library();
        let spice = lib.map_or("", |l| l.spice);
        let numbers = model(spice);
        let [volts, amps, watts] = lib.map_or([0.0; 3], |l| l.limits);
        let package = m::WATTS.iter().find(|(n, _)| *n == p.footprint).map_or(0.0, |(_, w)| *w);
        let first = b.circuit.elements.len();
        // The elements of this part, the pad its current is read at and the terminals that carry it,
        // and what it must stand: (quantity, measure, limit), a limit of 0 being unknown.
        let mut parts: Vec<Element> = Vec::new();
        let mut read: (String, Vec<(usize, usize)>) = (p.slot("1", "1"), vec![(0, 0)]);
        let mut limits: Vec<(Quantity, Measure, f64)> = Vec::new();
        let power = |n: usize| Measure::Power((first..first + n).collect());
        match p.kind {
            Kind::Resistor | Kind::Thermistor => {
                // "0R" is a wire bridge.
                let ohms = if m::parse_value(&p.value) == Some(0.0) { 1e-3 } else { value()? };
                parts.push(Element::Resistor { a: pin("1", "1"), b: pin("2", "2"), ohms });
                limits.push((Quantity::MeanWatts, power(1), if p.kind == Kind::Resistor { package } else { 0.0 }));
            }
            Kind::Fuse | Kind::Ferrite => {
                parts.push(Element::Resistor { a: pin("1", "1"), b: pin("2", "2"), ohms: 0.05 });
                let limit = if p.kind == Kind::Fuse { value()? } else { 0.0 };
                limits.push((Quantity::MeanAmps, Measure::Into(vec![(first, 0)]), limit));
            }
            Kind::Potentiometer => {
                let ohms = value()?;
                let (a, w, c) = (pin("1", "1"), pin("W", "2"), pin("3", "3"));
                parts.push(Element::Resistor { a, b: w, ohms: (ohms * p.wiper()).max(1e-3) });
                parts.push(Element::Resistor { a: w, b: c, ohms: (ohms * (1.0 - p.wiper())).max(1e-3) });
                limits.push((Quantity::MeanWatts, power(2), watts));
            }
            Kind::Capacitor | Kind::Polarized => {
                let (a, c) = (pin("1", "1"), pin("2", "2"));
                parts.push(Element::Capacitor { a, b: c, farads: value()? });
                limits.push((Quantity::Volts, Measure::Across(a, c), rated_volts(&p.value).unwrap_or(0.0)));
                if p.kind == Kind::Polarized {
                    limits.push((Quantity::Backwards, Measure::Drop(c, a), 0.5));
                }
            }
            Kind::Inductor => {
                parts.push(Element::Inductor { a: pin("1", "1"), b: pin("2", "2"), henries: value()? });
                limits.push((Quantity::Amps, Measure::Into(vec![(first, 0)]), 0.0));
            }
            Kind::Switch => {
                parts.push(Element::Switch { a: pin("1", "1"), b: pin("2", "2"), closed: p.thrown() });
                limits.push((Quantity::Amps, Measure::Into(vec![(first, 0)]), amps));
            }
            Kind::SwitchSpdt => {
                let com = pin("COM", "2");
                parts.push(Element::Switch { a: com, b: pin("NC", "1"), closed: !p.thrown() });
                parts.push(Element::Switch { a: com, b: pin("NO", "3"), closed: p.thrown() });
                read = (p.slot("COM", "2"), vec![(0, 0), (1, 0)]);
                limits.push((Quantity::Amps, Measure::Into(vec![(first, 0), (first + 1, 0)]), amps));
            }
            Kind::Diode | Kind::Led | Kind::Schottky | Kind::Zener => {
                let zener = if p.kind == Kind::Zener && !spice.is_empty() { Some(value()?) } else { None };
                if let Some(model) = diode(&numbers, zener) {
                    let (anode, cathode) = (pin("A", "2"), pin("K", "1"));
                    parts.push(Element::Diode { anode, cathode, model });
                    read.0 = p.slot("A", "2");
                    if watts > 0.0 {
                        limits.push((Quantity::MeanWatts, power(1), watts));
                    }
                    if volts > 0.0 {
                        limits.push((Quantity::Volts, Measure::Drop(cathode, anode), volts));
                    }
                    limits.push((Quantity::MeanAmps, Measure::Into(vec![(first, 0)]), amps));
                }
            }
            Kind::Bridge => {
                if let Some(model) = diode(&numbers, None) {
                    let (a, c, plus, minus) = (pin("AC1", "1"), pin("AC2", "2"), pin("+", "3"), pin("-", "4"));
                    for (anode, cathode) in [(a, plus), (c, plus), (minus, a), (minus, c)] {
                        parts.push(Element::Diode { anode, cathode, model });
                        limits.push((Quantity::Volts, Measure::Drop(cathode, anode), volts));
                    }
                    read = (p.slot("+", "3"), vec![(0, 1), (1, 1)]);
                    limits.push((Quantity::MeanAmps, Measure::Into(vec![(first, 1), (first + 1, 1)]), amps));
                }
            }
            Kind::Npn | Kind::Pnp => {
                if let (Some(is), Some(bf)) = (numbers.get("IS"), numbers.get("BF")) {
                    let (c, base, e) = (pin("C", "3"), pin("B", "1"), pin("E", "2"));
                    let vaf = numbers.get("VAF").copied().unwrap_or(f64::INFINITY);
                    parts.push(Element::Bjt { c, b: base, e, model: Bjt { pnp: p.kind == Kind::Pnp, is: *is, bf: *bf, br: 1.0, vaf } });
                    read.0 = p.slot("C", "3");
                    limits.push((Quantity::Volts, Measure::Across(c, e), volts));
                    limits.push((Quantity::Amps, Measure::Into(vec![(first, 0)]), amps));
                    limits.push((Quantity::MeanWatts, power(1), package));
                }
            }
            Kind::Nmos | Kind::Pmos | Kind::Njf | Kind::Pjf => {
                let mos = matches!(p.kind, Kind::Nmos | Kind::Pmos);
                let p_channel = matches!(p.kind, Kind::Pmos | Kind::Pjf);
                let strength = if mos { numbers.get("KP").copied() } else { numbers.get("BETA").map(|b| 2.0 * b) };
                if let (Some(vto), Some(kp)) = (numbers.get("VTO").copied(), strength) {
                    let (drain, g, s) = (pin("D", "3"), pin("G", "1"), pin("S", "2"));
                    // A P-channel MOSFET's threshold is written below zero, a JFET's is as an N channel's.
                    let vt = if mos && p_channel { -vto } else { vto };
                    let lambda = numbers.get("LAMBDA").copied().unwrap_or(0.0);
                    parts.push(Element::Fet { d: drain, g, s, model: Fet { p_channel, vt, kp, lambda, body_diode: mos } });
                    if !mos {
                        // Its gate is one end of a diode to the channel.
                        let model = Diode { is: 1e-14, n: 1.0, rs: 10.0, bv: f64::INFINITY, ibv: 1.0 };
                        for end in [s, drain] {
                            let (anode, cathode) = if p_channel { (end, g) } else { (g, end) };
                            parts.push(Element::Diode { anode, cathode, model });
                        }
                    }
                    read.0 = p.slot("D", "3");
                    limits.push((Quantity::Volts, Measure::Across(drain, s), volts));
                    if amps > 0.0 {
                        limits.push((Quantity::Amps, Measure::Into(vec![(first, 0)]), amps));
                    }
                    limits.push((Quantity::MeanWatts, power(1), package));
                }
            }
            Kind::Source => {
                let v = m::parse_source(&p.value).ok_or_else(|| Problem::Value(p.refdes.clone(), p.value.clone()))?;
                let wave = match (v.hertz, v.duty) {
                    (None, _) => Wave::Dc(v.size + v.offset),
                    (Some(hertz), None) => Wave::Sine { offset: v.offset, peak: v.size, hertz },
                    (Some(hertz), Some(duty)) => Wave::Pulse { low: v.offset, high: v.offset + v.size, hertz, duty },
                };
                let (plus, minus) = (pin("+", "1"), pin("-", "2"));
                read.0 = p.slot("+", "1");
                driven = true;
                if v.current {
                    parts.push(Element::Current { plus, minus, wave });
                } else {
                    // A battery drawn from a rail to ground is that rail's supply.
                    if minus == 0 {
                        held.push(plus);
                    }
                    parts.push(Element::Voltage { plus, minus, wave });
                }
            }
            Kind::Ic if lib.is_some_and(|l| l.tags.split_whitespace().any(|t| t == "op-amp")) => {
                let model = OpAmp { gain: 1e5, hertz: lib.and_then(|l| megahertz(l.ratings)).unwrap_or(1.0) * 1e6 };
                let names: Vec<String> = p.pin_table().into_iter().map(|(_, n)| n).collect();
                let one = |options: [&str; 2]| options.into_iter().find(|o| names.iter().any(|n| n == o)).unwrap_or("").to_string();
                let (high, low) = (one(["V+", "VDD"]), one(["V-", "VSS"]));
                let (high, low) = (pin(&high, ""), pin(&low, ""));
                read = (String::new(), Vec::new());
                for k in ["", "1", "2", "3", "4"] {
                    let (plus, minus, out) = (format!("IN{k}+"), format!("IN{k}-"), format!("OUT{k}"));
                    if [&plus, &minus, &out].iter().all(|n| names.contains(n)) {
                        // An amplifier with nothing on its output is not in use.
                        if !nl.of_pin.contains_key(&(i, p.slot(&out, ""))) {
                            continue;
                        }
                        if read.0.is_empty() {
                            read.0 = p.slot(&out, "");
                            read.1 = vec![(parts.len(), 2)];
                        }
                        parts.push(Element::OpAmp { plus: pin(&plus, ""), minus: pin(&minus, ""), out: pin(&out, ""), high, low, model });
                    }
                }
                limits.push((Quantity::Volts, Measure::Across(high, low), 0.0));
            }
            Kind::Connector => {
                // A mounting hole has nothing to plug in.
                if p.lib != "Mounting hole" {
                    b.open.push(i);
                }
                continue;
            }
            Kind::TestPoint => continue,
            _ => {}
        }
        if parts.is_empty() {
            b.left_out.push(i);
            continue;
        }
        if limits.iter().any(|(q, _, limit)| *limit <= 0.0 && *q != Quantity::Backwards) {
            b.unchecked.push(i);
        }
        b.checks.extend(limits.into_iter().filter(|(_, _, limit)| *limit > 0.0).map(|(quantity, measure, limit)| Check {
            part: i,
            quantity,
            measure,
            limit,
            top: 0.0,
            sum: 0.0,
        }));
        b.shown.push(Shown {
            part: i,
            pad: read.0,
            into: read.1.into_iter().map(|(e, t)| (first + e, t)).collect(),
            elements: (first..first + parts.len()).collect(),
        });
        b.owner.extend(parts.iter().map(|_| Owner::Part(i)));
        b.circuit.elements.extend(parts);
    }
    if b.circuit.elements.is_empty() {
        return Err(Problem::Nothing);
    }
    // The power symbols hold their nets.
    for (net, names) in &nl.rails {
        let mut names = names.iter();
        let (Some(name), other) = (names.next(), names.next()) else { continue };
        if let Some(other) = other {
            return Err(Problem::Joined(name.clone(), other.clone()));
        }
        let Some(plus) = node_of.get(net.as_str()).copied() else { continue };
        if plus == 0 || held.contains(&plus) {
            continue;
        }
        let volts = d.sim.rail(name).filter(|v| v.is_finite()).ok_or_else(|| Problem::Rail(name.clone()))?;
        b.circuit.elements.push(Element::Voltage { plus, minus: 0, wave: Wave::Dc(volts) });
        b.owner.push(Owner::Rail(name.clone()));
        driven = true;
    }
    if !driven {
        return Err(Problem::NoSource);
    }
    if !grounded {
        return Err(Problem::NoGround);
    }
    b.circuit.nodes = b.nets.len();
    Ok(b)
}

impl Built {
    fn sample(&self, s: &Solution) -> Sample {
        let into = |v: &[(usize, usize)]| v.iter().map(|(e, t)| s.currents[*e][*t]).sum::<f64>() as f32;
        Sample {
            time: s.time,
            volts: s.volts.iter().map(|v| *v as f32).collect(),
            amps: self.shown.iter().map(|p| into(&p.into)).collect(),
            watts: self.shown.iter().map(|p| p.elements.iter().map(|e| s.power(&self.circuit, *e)).sum::<f64>() as f32).collect(),
        }
    }

    /// Take a moment that stands for `share` of the time into account for the ratings.
    fn check(&mut self, s: &Solution, share: f64) {
        let circuit = &self.circuit;
        for c in &mut self.checks {
            let v = match &c.measure {
                Measure::Drop(a, b) => s.volts[*a] - s.volts[*b],
                Measure::Across(a, b) => (s.volts[*a] - s.volts[*b]).abs(),
                Measure::Into(v) => v.iter().map(|(e, t)| s.currents[*e][*t]).sum::<f64>().abs(),
                Measure::Power(v) => v.iter().map(|e| s.power(circuit, *e)).sum(),
            };
            c.top = c.top.max(v);
            c.sum += v * share;
        }
    }

    fn warnings(&self) -> Vec<Warning> {
        let value = |c: &Check| if matches!(c.quantity, Quantity::MeanAmps | Quantity::MeanWatts) { c.sum } else { c.top };
        let mut out: Vec<Warning> = Vec::new();
        for c in self.checks.iter().filter(|c| value(c) > c.limit * MARGIN) {
            let w = Warning { part: c.part, quantity: c.quantity, value: value(c), limit: c.limit };
            // A bridge's four diodes are one part.
            match out.iter_mut().find(|o| o.part == w.part && o.quantity == w.quantity) {
                Some(o) => o.value = o.value.max(w.value),
                None => out.push(w),
            }
        }
        out
    }

    /// An error of the solver in the schematic's own names.
    fn explain(&self, d: &Design, e: Error) -> Problem {
        let element = |k: usize| match self.owner.get(k) {
            Some(Owner::Part(i)) => d.parts.get(*i).map(|p| p.refdes.clone()).unwrap_or_default(),
            Some(Owner::Rail(name)) => name.clone(),
            None => String::new(),
        };
        let net = |n: Node| match self.nets.get(n) {
            Some(name) if !name.is_empty() && n > 0 => name.clone(),
            _ => self.part_at(d, n),
        };
        match e {
            Error::Empty => Problem::Nothing,
            Error::TooBig => Problem::TooBig,
            Error::BadValue { element: k } => {
                let value = match self.owner.get(k) {
                    Some(Owner::Part(i)) => d.parts.get(*i).map(|p| p.value.clone()).unwrap_or_default(),
                    _ => String::new(),
                };
                Problem::Value(element(k), value)
            }
            Error::SourceLoop { element: k } => Problem::Short(element(k)),
            Error::NoPath { node } => Problem::NoPath(net(node)),
            Error::NotSettled { time, node } => Problem::NotSettled(net(node), time),
            Error::TooLong => Problem::TooLong,
            Error::Stopped => Problem::Stopped,
        }
    }

    /// The first part on a node that has no net.
    fn part_at(&self, d: &Design, node: Node) -> String {
        let on = |e: &Element| {
            let (nodes, n) = e.nodes();
            nodes[..n].contains(&node)
        };
        let part = self.circuit.elements.iter().zip(&self.owner).find_map(|(e, o)| match o {
            Owner::Part(i) if on(e) => d.parts.get(*i),
            _ => None,
        });
        part.map(|p| p.refdes.clone()).unwrap_or_default()
    }
}

/// How far a run is, and whether to stop it: shared with the window.
#[derive(Default)]
pub struct Progress(AtomicU32);
impl Progress {
    const STOP: u32 = u32::MAX;
    pub fn stop(&self) {
        self.0.store(Self::STOP, Ordering::Relaxed);
    }
    /// Percent.
    pub fn percent(&self) -> u32 {
        self.0.load(Ordering::Relaxed).min(100)
    }
    /// Note how far it is; false when it is to stop.
    fn at(&self, percent: u32) -> bool {
        self.0.try_update(Ordering::Relaxed, Ordering::Relaxed, |v| (v != Self::STOP).then_some(percent)).is_ok()
    }
}

/// Simulate the schematic: its operating point, or its course over the time it is set to.
pub fn simulate(d: &Design, over_time: bool, progress: &Progress) -> Result<Run, Problem> {
    let mut b = build(d, &d.netlist())?;
    let mut samples = Vec::new();
    if over_time {
        let circuit = b.circuit.clone();
        let span = Span { stop: d.sim.seconds, from_nothing: d.sim.from_nothing };
        let (mut every, mut count, mut last) = (1_usize, 0_usize, 0.0);
        let mut end = None;
        let ran = transient(&circuit, &span, &mut |s| {
            b.check(s, (s.time - last) / span.stop);
            last = s.time;
            if count % every == 0 {
                samples.push(b.sample(s));
                end = None;
            } else {
                end = Some(s.clone());
            }
            count += 1;
            if samples.len() >= KEPT {
                let mut k = 0;
                samples.retain(|_| {
                    k += 1;
                    k % 2 == 1
                });
                every *= 2;
            }
            progress.at((100.0 * s.time / span.stop) as u32)
        });
        ran.map_err(|e| b.explain(d, e))?;
        samples.extend(end.map(|s| b.sample(&s)));
    } else {
        let s = operating_point(&b.circuit).map_err(|e| b.explain(d, e))?;
        b.check(&s, 1.0);
        samples.push(b.sample(&s));
    }
    let warnings = b.warnings();
    Ok(Run { over_time, nets: b.nets, shown: b.shown, samples, warnings, left_out: b.left_out, open: b.open, unchecked: b.unchecked })
}

/// Whether two designs have the same schematic, so that a result of one is right for the other.
pub fn same_schematic(a: &Design, b: &Design) -> bool {
    let part = |p: &Part, q: &Part| {
        p.kind == q.kind
            && p.at == q.at
            && p.rot == q.rot
            && p.setting == q.setting
            && p.refdes == q.refdes
            && p.value == q.value
            && p.footprint == q.footprint
            && p.lib == q.lib
            && p.pins == q.pins
    };
    a.parts.len() == b.parts.len()
        && a.parts.iter().zip(&b.parts).all(|(p, q)| part(p, q))
        && a.wires == b.wires
        && a.labels == b.labels
        && a.sim == b.sim
}

/// The parts by designator, for a message: "R1, R2".
pub fn names(d: &Design, parts: &[usize]) -> String {
    let mut v: BTreeMap<(String, usize), String> = BTreeMap::new();
    for p in parts.iter().filter_map(|i| d.parts.get(*i)) {
        let digits = p.refdes.trim_start_matches(|c: char| !c.is_ascii_digit());
        let named = if p.value.is_empty() { p.refdes.clone() } else { format!("{} ({})", p.refdes, p.value) };
        v.insert((p.refdes[..p.refdes.len() - digits.len()].to_string(), digits.parse().unwrap_or(0)), named);
    }
    v.into_values().collect::<Vec<_>>().join(", ")
}

#[cfg(test)]
#[path = "mech_ecad_sim_tests.rs"]
mod tests;
