//! The simulator against ngspice, on schematics written as this app's own SPICE netlist.
//!
//! ngspice is not needed for a test run: what it found is kept in `ngspice-reference.json`, with the
//! netlist it was given. To ask it again (after a change of a model or of the export), and to write the
//! log in docs/mechatronics/ngspice-comparison.md:
//!
//! `MSTUDIO_NGSPICE=<path of ngspice_con.exe> cargo test -p mstudio-ui-egui --lib ngspice -- --ignored`
use std::collections::BTreeMap;
use std::fmt::Write as _;
use std::path::Path;

use serde::{Deserialize, Serialize};

use super::*;

/// The most the two may differ, as a share of the signal's largest value.
const TARGET: f64 = 0.02;
const REFERENCE: &str = include_str!("ngspice-reference.json");
/// Moments kept of each run.
const MOMENTS: usize = 100;

struct Case {
    name: &'static str,
    /// The kinds of part it is a test of.
    kinds: &'static [Kind],
    d: Design,
}

type Pins = [(&'static str, &'static str)];

fn case(name: &'static str, kinds: &'static [Kind], ms: f64, from_nothing: bool, parts: &[(&str, &str, &str, &Pins)]) -> Case {
    let mut d = schematic(parts);
    d.name = name.replace(' ', "_");
    (d.sim.seconds, d.sim.from_nothing) = (ms * 1e-3, from_nothing);
    Case { name, kinds, d }
}

fn cases() -> Vec<Case> {
    use Kind as K;
    const R: &str = "Resistor";
    const C: &str = "Capacitor, ceramic";
    const E: &str = "Capacitor, electrolytic";
    const L: &str = "Inductor";
    const V: &str = "Voltage source";
    vec![
        case(
            "divider",
            &[K::Resistor],
            1.0,
            false,
            &[(R, "R1", "10k", &[("1", "+12V"), ("2", "OUT")]), (R, "R2", "4.7k", &[("1", "OUT"), ("2", "GND")])],
        ),
        case(
            "RC charging",
            &[K::Capacitor],
            50.0,
            true,
            &[(R, "R1", "10k", &[("1", "+5V"), ("2", "OUT")]), (C, "C1", "1u 16V", &[("1", "OUT"), ("2", "GND")])],
        ),
        case(
            "RL switched on",
            &[K::Inductor],
            0.5,
            true,
            &[(R, "R1", "100", &[("1", "+5V"), ("2", "OUT")]), (L, "L1", "10m", &[("1", "OUT"), ("2", "GND")])],
        ),
        case(
            "RLC ringing",
            &[K::Inductor, K::Capacitor],
            2.0,
            true,
            &[
                (R, "R1", "10", &[("1", "+5V"), ("2", "A")]),
                (L, "L1", "1m", &[("1", "A"), ("2", "OUT")]),
                (C, "C1", "1u 50V", &[("1", "OUT"), ("2", "GND")]),
            ],
        ),
        case(
            "diode rectifier",
            &[K::Diode],
            60.0,
            true,
            &[
                (V, "V1", "10V 50Hz", &[("+", "IN"), ("-", "GND")]),
                ("1N4007", "D1", "", &[("A", "IN"), ("K", "OUT")]),
                (E, "C1", "100u 35V", &[("+", "OUT"), ("-", "GND")]),
                (R, "R1", "1k", &[("1", "OUT"), ("2", "GND")]),
            ],
        ),
        case(
            "diode, no capacitor",
            &[K::Diode],
            40.0,
            false,
            &[
                (V, "V1", "5V 50Hz", &[("+", "IN"), ("-", "GND")]),
                ("1N4148", "D1", "", &[("A", "IN"), ("K", "OUT")]),
                (R, "R1", "1k", &[("1", "OUT"), ("2", "GND")]),
            ],
        ),
        case(
            "Schottky diode",
            &[K::Schottky],
            40.0,
            false,
            &[
                (V, "V1", "5V 50Hz", &[("+", "IN"), ("-", "GND")]),
                ("SS14", "D1", "", &[("A", "IN"), ("K", "OUT")]),
                (R, "R1", "100", &[("1", "OUT"), ("2", "GND")]),
            ],
        ),
        case(
            "LED with resistor",
            &[K::Led],
            1.0,
            false,
            &[(R, "R1", "330", &[("1", "+5V"), ("2", "LED")]), ("LED, red", "D1", "", &[("A", "LED"), ("K", "GND")])],
        ),
        case(
            "Zener regulator",
            &[K::Zener],
            40.0,
            false,
            &[
                (V, "V1", "12V 50Hz", &[("+", "IN"), ("-", "GND")]),
                (R, "R1", "470", &[("1", "IN"), ("2", "OUT")]),
                ("Zener diode, 0.5 W", "D1", "5.1V", &[("K", "OUT"), ("A", "GND")]),
            ],
        ),
        case(
            "BJT switch",
            &[K::Npn],
            2.0,
            false,
            &[
                (V, "V1", "3.3V 1kHz 50%", &[("+", "IN"), ("-", "GND")]),
                (R, "R1", "1k", &[("1", "IN"), ("2", "B")]),
                (R, "R2", "470", &[("1", "+12V"), ("2", "OUT")]),
                ("2N3904", "Q1", "", &[("B", "B"), ("C", "OUT"), ("E", "GND")]),
            ],
        ),
        case(
            "PNP high side switch",
            &[K::Pnp],
            2.0,
            false,
            &[
                (V, "V1", "5V 1kHz 50%", &[("+", "IN"), ("-", "GND")]),
                (R, "R1", "4.7k", &[("1", "IN"), ("2", "B")]),
                (R, "R2", "470", &[("1", "OUT"), ("2", "GND")]),
                ("2N3906", "Q1", "", &[("B", "B"), ("C", "OUT"), ("E", "+5V")]),
            ],
        ),
        case(
            "BJT amplifier",
            &[K::Npn],
            4.0,
            false,
            &[
                (V, "V1", "0.5V 1kHz +2V", &[("+", "IN"), ("-", "GND")]),
                (R, "R1", "1k", &[("1", "E"), ("2", "GND")]),
                (R, "R2", "4.7k", &[("1", "+12V"), ("2", "OUT")]),
                ("2N3904", "Q1", "", &[("B", "IN"), ("C", "OUT"), ("E", "E")]),
            ],
        ),
        case(
            "MOSFET switch",
            &[K::Nmos],
            2.0,
            false,
            &[
                (V, "V1", "5V 1kHz 50%", &[("+", "G"), ("-", "GND")]),
                (R, "R1", "47", &[("1", "+12V"), ("2", "OUT")]),
                ("AO3400A", "Q1", "", &[("G", "G"), ("D", "OUT"), ("S", "GND")]),
            ],
        ),
        case(
            "small MOSFET, ramped gate",
            &[K::Nmos],
            20.0,
            false,
            &[
                (V, "V1", "2.5V 50Hz +2.5V", &[("+", "G"), ("-", "GND")]),
                (R, "R1", "1k", &[("1", "+5V"), ("2", "OUT")]),
                ("2N7002", "Q1", "", &[("G", "G"), ("D", "OUT"), ("S", "GND")]),
            ],
        ),
        case(
            "P-channel high side switch",
            &[K::Pmos],
            2.0,
            false,
            &[
                (V, "V1", "5V 1kHz 50%", &[("+", "G"), ("-", "GND")]),
                (R, "R1", "47", &[("1", "OUT"), ("2", "GND")]),
                ("AO3401A", "Q1", "", &[("G", "G"), ("D", "OUT"), ("S", "+5V")]),
            ],
        ),
        case(
            "bridge rectifier",
            &[K::Bridge],
            60.0,
            true,
            &[
                (V, "V1", "12V 50Hz", &[("+", "A"), ("-", "B")]),
                ("Bridge rectifier MB6S", "D1", "", &[("AC1", "A"), ("AC2", "B"), ("+", "OUT"), ("-", "GND")]),
                (E, "C1", "470u 25V", &[("+", "OUT"), ("-", "GND")]),
                (R, "R1", "220", &[("1", "OUT"), ("2", "GND")]),
            ],
        ),
        case(
            "N-channel JFET, ramped gate",
            &[K::Njf],
            20.0,
            false,
            &[
                (V, "V1", "1V 50Hz -1V", &[("+", "G"), ("-", "GND")]),
                (R, "R1", "1k", &[("1", "+12V"), ("2", "OUT")]),
                ("J113", "Q1", "", &[("G", "G"), ("D", "OUT"), ("S", "GND")]),
            ],
        ),
        case(
            "P-channel JFET, ramped gate",
            &[K::Pjf],
            20.0,
            false,
            &[
                (V, "V1", "1.5V 50Hz +6.5V", &[("+", "G"), ("-", "GND")]),
                (R, "R1", "1k", &[("1", "OUT"), ("2", "GND")]),
                ("2N5460", "Q1", "", &[("G", "G"), ("D", "OUT"), ("S", "+5V")]),
            ],
        ),
        case(
            "op-amp, gain 11",
            &[K::Ic],
            4.0,
            false,
            &[
                (V, "V1", "0.2V 1kHz +0.2V", &[("+", "IN"), ("-", "GND")]),
                ("LM358", "U1", "", &[("IN1+", "IN"), ("IN1-", "FB"), ("OUT1", "OUT"), ("V+", "+12V"), ("V-", "GND")]),
                (R, "R1", "10k", &[("1", "OUT"), ("2", "FB")]),
                (R, "R2", "1k", &[("1", "FB"), ("2", "GND")]),
                (R, "R3", "2.2k", &[("1", "OUT"), ("2", "GND")]),
            ],
        ),
        case(
            "op-amp follower near its bandwidth",
            &[K::Ic],
            0.02,
            false,
            &[
                (V, "V1", "0.5V 300kHz +2.5V", &[("+", "IN"), ("-", "GND")]),
                ("LM358", "U1", "", &[("IN1+", "IN"), ("IN1-", "OUT"), ("OUT1", "OUT"), ("V+", "+12V"), ("V-", "GND")]),
                (R, "R1", "10k", &[("1", "OUT"), ("2", "GND")]),
            ],
        ),
        case(
            "op-amp at its supplies",
            &[K::Ic],
            4.0,
            false,
            &[
                (V, "V1", "1V 1kHz", &[("+", "IN"), ("-", "GND")]),
                ("LM358", "U1", "", &[("IN1+", "IN"), ("IN1-", "FB"), ("OUT1", "OUT"), ("V+", "+12V"), ("V-", "-12V")]),
                (R, "R1", "22k", &[("1", "OUT"), ("2", "FB")]),
                (R, "R2", "1k", &[("1", "FB"), ("2", "GND")]),
            ],
        ),
    ]
}

/// Moments when a source is on an edge, or was within the last 1 % of its period: levels are compared
/// between them, and the time of the edges on their own.
fn on_edge(d: &Design, t: f64) -> bool {
    d.parts.iter().filter(|p| p.kind == Kind::Source).filter_map(|p| m::parse_source(&p.value)).any(|v| {
        let (Some(f), Some(duty)) = (v.hertz, v.duty) else { return false };
        let at = (t * f).fract();
        at < 0.01 || (duty..duty + 0.01).contains(&at)
    })
}

/// When a signal first passes halfway between its lowest and highest value after `from`.
fn halfway(times: &[f64], values: &[f64], from: f64) -> Option<f64> {
    let (lo, hi) = times.iter().zip(values).filter(|(t, _)| **t >= from).fold((f64::MAX, f64::MIN), |(a, b), (_, v)| (a.min(*v), b.max(*v)));
    let mid = (lo + hi) / 2.0;
    let k = (1..times.len()).find(|k| times[*k] > from && (values[k - 1] - mid) * (values[*k] - mid) <= 0.0 && values[k - 1] != values[*k])?;
    Some(times[k - 1] + (times[k] - times[k - 1]) * (mid - values[k - 1]) / (values[k] - values[k - 1]))
}

/// What ngspice found for a case: the steady voltages, and the voltages at moments of the run.
#[derive(Clone, Debug, Default, Serialize, Deserialize)]
struct Found {
    netlist: String,
    steady: BTreeMap<String, f64>,
    time: Vec<f64>,
    volts: BTreeMap<String, Vec<f64>>,
}

/// The plots of an ASCII raw file: a name, and each variable's values.
fn plots(text: &str) -> Vec<(String, BTreeMap<String, Vec<f64>>)> {
    let mut out: Vec<(String, BTreeMap<String, Vec<f64>>)> = Vec::new();
    let (mut names, mut values): (Vec<String>, bool) = (Vec::new(), false);
    let mut numbers: Vec<f64> = Vec::new();
    let close = |names: &mut Vec<String>, numbers: &mut Vec<f64>, out: &mut Vec<(String, BTreeMap<String, Vec<f64>>)>| {
        // Each point is its number and then one value for each variable.
        let row = names.len() + 1;
        if let (Some(last), true) = (out.last_mut(), row > 1) {
            for (k, n) in names.iter().enumerate() {
                last.1.insert(n.clone(), numbers.chunks_exact(row).map(|c| c[k + 1]).collect());
            }
        }
        names.clear();
        numbers.clear();
    };
    let mut naming = false;
    for line in text.lines() {
        if let Some(n) = line.strip_prefix("Plotname: ") {
            close(&mut names, &mut numbers, &mut out);
            out.push((n.trim().to_owned(), BTreeMap::new()));
            (values, naming) = (false, false);
        } else if line.starts_with("Variables:") {
            naming = true;
        } else if line.starts_with("Values:") {
            (values, naming) = (true, false);
        } else if line.starts_with("Title:") {
            values = false;
        } else if naming {
            names.extend(line.split_whitespace().nth(1).map(str::to_owned));
        } else if values {
            numbers.extend(line.split_whitespace().filter_map(|w| w.parse::<f64>().ok()));
        }
    }
    close(&mut names, &mut numbers, &mut out);
    out
}

fn between(times: &[f64], values: &[f64], t: f64) -> f64 {
    let k = times.partition_point(|x| *x <= t);
    let (Some(a), Some(b)) = (k.checked_sub(1).and_then(|k| Some((times.get(k)?, values.get(k)?))), times.get(k).zip(values.get(k))) else {
        return if k == 0 { values[0] } else { *values.last().unwrap() };
    };
    a.1 + (b.1 - a.1) * (t - a.0) / (b.0 - a.0).max(1e-300)
}

fn ask(ngspice: &str, dir: &Path, c: &Case) -> (Found, BTreeMap<String, Vec<f64>>) {
    ask_with(ngspice, dir, c, "as-exported", c.d.spice())
}

fn ask_with(ngspice: &str, dir: &Path, c: &Case, kind: &str, netlist: String) -> (Found, BTreeMap<String, Vec<f64>>) {
    let (file, raw) = (dir.join(format!("{}-{kind}.cir", c.d.name)), dir.join(format!("{}-{kind}.raw", c.d.name)));
    std::fs::write(&file, &netlist).unwrap();
    let said = std::process::Command::new(ngspice).arg("-b").arg(&file).arg("-r").arg(&raw).output().unwrap();
    let text = String::from_utf8_lossy(&std::fs::read(&raw).unwrap_or_else(|e| panic!("{}: {e} {said:?}", c.name))).into_owned();
    let all = plots(&text);
    let plot = |word: &str| all.iter().find(|p| p.0.contains(word)).unwrap_or_else(|| panic!("{}: no {word} in {all:?}", c.name)).1.clone();
    let (steady, run) = (plot("Operating"), plot("Transient"));
    let mut f = Found { netlist, ..Default::default() };
    let end = c.d.sim.seconds;
    // ngspice ends a run it cannot go on with early, and says so only in its output.
    let wanted = if kind == "fine" { 0.0 } else { end };
    assert!(run["time"].last().is_some_and(|t| *t >= wanted * 0.999), "{}: ngspice gave up: {said:?}", c.name);
    f.time = (0..MOMENTS).map(|k| end * (k as f64 + 0.37) / MOMENTS as f64).collect();
    for net in nets(&c.d) {
        let key = format!("v({})", net.trim_start_matches('+').trim_start_matches('-').to_lowercase());
        f.steady.insert(net.clone(), steady[&key][0]);
        let round = |v: f64| format!("{v:.6e}").parse::<f64>().unwrap();
        f.volts.insert(net, f.time.iter().map(|t| round(between(&run["time"], &run[&key], *t))).collect());
    }
    (f, run)
}

/// The nets with a label: what is compared.
fn nets(d: &Design) -> Vec<String> {
    let mut v: Vec<String> = d.labels.iter().map(|l| l.name.clone()).collect();
    v.sort();
    v.dedup();
    v
}

struct Line {
    net: String,
    ours: f64,
    theirs: f64,
    /// The largest difference over time as a share of the largest value, and when.
    worst: f64,
    when: f64,
    peak: f64,
}
impl Line {
    fn steady(&self) -> f64 {
        (self.ours - self.theirs).abs() / self.theirs.abs().max(self.peak).max(1e-3)
    }
}

/// The simulator beside ngspice's numbers.
fn compare(c: &Case, steady: &BTreeMap<String, f64>, time: &[f64], volts: &BTreeMap<String, Vec<f64>>) -> Vec<Line> {
    let still = now(&c.d);
    let run = over(&mut c.d.clone(), c.d.sim.seconds);
    let at: Vec<f64> = run.samples.iter().map(|s| s.time).collect();
    nets(&c.d)
        .into_iter()
        .map(|net| {
            let k = run.nets.iter().position(|n| *n == net).unwrap();
            let ours: Vec<f64> = run.samples.iter().map(|s| f64::from(s.volts[k])).collect();
            let theirs = &volts[&net];
            let level = time.iter().zip(theirs).filter(|(t, _)| !on_edge(&c.d, **t));
            let peak = level.fold(0.0_f64, |m, (_, v)| m.max(v.abs())).max(1e-3);
            let (worst, when) = time
                .iter()
                .zip(theirs)
                .filter(|(t, _)| !on_edge(&c.d, **t))
                .map(|(t, v)| ((between(&at, &ours, *t) - v).abs() / peak, *t))
                .fold((0.0, 0.0), |m, x| if x.0 > m.0 { x } else { m });
            Line { ours: super::volts(&still, &net, 0.0), theirs: steady[&net], worst, when, peak, net }
        })
        .collect()
}

#[test]
fn the_simulator_agrees_with_ngspice() {
    let kept: BTreeMap<String, Found> = serde_json::from_str(REFERENCE).unwrap();
    for c in cases() {
        let f = kept.get(c.name).unwrap_or_else(|| panic!("{} was never run in ngspice", c.name));
        assert_eq!(c.d.spice(), f.netlist, "{}: the netlist changed, ask ngspice again (see the top of this file)", c.name);
        // What an experimental model gives the rest of the circuit must agree all the same.
        let part = c.kinds.iter().any(|k| experimental(*k));
        for l in compare(&c, &f.steady, &f.time, &f.volts).into_iter().filter(|l| !part || l.net == "OUT") {
            assert!(l.steady() < TARGET, "{} {}: {} V, {} V in ngspice", c.name, l.net, l.ours, l.theirs);
            assert!(l.worst < TARGET, "{} {}: {:.2} % off at {:e} s", c.name, l.net, l.worst * 100.0, l.when);
        }
    }
}

#[test]
fn every_simulated_kind_is_compared_or_experimental() {
    // Those that are wires or resistors in both need no comparison.
    let plain = [Kind::Resistor, Kind::Potentiometer, Kind::Thermistor, Kind::Fuse, Kind::Ferrite, Kind::Switch, Kind::SwitchSpdt, Kind::Source];
    let same = [(Kind::Polarized, Kind::Capacitor)];
    let seen: Vec<Kind> = cases().iter().flat_map(|c| c.kinds.to_vec()).collect();
    for l in LIBRARY.iter().filter(|l| !l.spice.is_empty()) {
        let k = same.iter().find(|s| s.0 == l.kind).map_or(l.kind, |s| s.1);
        assert!(plain.contains(&k) || seen.contains(&k) || experimental(k), "{} ({k:?})", l.name);
    }
}

#[test]
#[ignore = "needs ngspice: MSTUDIO_NGSPICE is the path of its console program"]
fn ask_ngspice_again() {
    let ngspice = std::env::var("MSTUDIO_NGSPICE").expect("MSTUDIO_NGSPICE");
    let dir = std::env::temp_dir().join(format!("mstudio-ngspice-{}", std::process::id()));
    std::fs::create_dir_all(&dir).unwrap();
    let mut kept: BTreeMap<String, Found> = BTreeMap::new();
    let (mut rows, mut edges) = (String::new(), String::new());
    let mut over_target = 0;
    for c in cases() {
        let (f, run) = ask(&ngspice, &dir, &c);
        // For the log: every moment ngspice worked out, not only those kept.
        let all: BTreeMap<String, Vec<f64>> =
            nets(&c.d).into_iter().map(|n| (n.clone(), run[&format!("v({})", n.trim_start_matches(['+', '-']).to_lowercase())].clone())).collect();
        for l in compare(&c, &f.steady, &run["time"], &all) {
            let bad = l.steady() >= TARGET || l.worst >= TARGET;
            over_target += usize::from(bad);
            let _ = writeln!(
                rows,
                "| {} | {} | {:.4} | {:.4} | {:.2} % | {:.2} % | {:.3} | {:.3} | {} |",
                c.name,
                l.net,
                l.ours,
                l.theirs,
                l.steady() * 100.0,
                l.worst * 100.0,
                l.when * 1e3,
                l.peak,
                if bad { "**over 2 %**" } else { "yes" }
            );
        }
        // The edges, with steps fine enough to see them.
        let source = c.d.parts.iter().filter(|p| p.kind == Kind::Source).find_map(|p| m::parse_source(&p.value).filter(|v| v.duty.is_some()));
        if let Some((hertz, duty)) = source.and_then(|v| v.hertz.zip(v.duty)) {
            let mut fine = f.netlist.clone();
            let line = fine.lines().find(|l| l.starts_with(".tran")).unwrap().to_owned();
            fine = fine.replace(&line, &format!(".tran 1e-8 {:e} 0 1e-8", 1.2 / hertz));
            let (_, run) = ask_with(&ngspice, &dir, &c, "fine", fine);
            let ours = over(&mut c.d.clone(), c.d.sim.seconds);
            let at: Vec<f64> = ours.samples.iter().map(|s| s.time).collect();
            for net in nets(&c.d) {
                let k = ours.nets.iter().position(|n| *n == net).unwrap();
                let mine: Vec<f64> = ours.samples.iter().map(|s| f64::from(s.volts[k])).collect();
                for from in [0.0, duty / hertz] {
                    let theirs = &run[&format!("v({})", net.to_lowercase())];
                    if let (Some(a), Some(b)) = (halfway(&at, &mine, from), halfway(&run["time"], theirs, from)) {
                        let _ = writeln!(
                            edges,
                            "| {} | {net} | {:.3} | {:.0} | {:.0} | {:.0} |",
                            c.name,
                            from * 1e3,
                            (a - from) * 1e9,
                            (b - from) * 1e9,
                            (a - b) * 1e9
                        );
                    }
                }
            }
        }
        kept.insert(c.name.to_owned(), f);
    }
    let src = Path::new(env!("CARGO_MANIFEST_DIR")).join("src/ngspice-reference.json");
    std::fs::write(src, serde_json::to_string(&kept).unwrap() + "\n").unwrap();
    std::fs::write(dir.join("rows.md"), &rows).unwrap();
    println!("{rows}\n{edges}\n{over_target} over the target; files in {}", dir.display());
}
