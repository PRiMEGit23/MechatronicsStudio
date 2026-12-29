//! The data of the native schematic and PCB editors (Altium's ground, in Mechatronics Studio):
//! parts and their symbols and footprints, the schematic's wires and labels, the netlist worked out
//! from them, the board (outline, placed parts, tracks, vias, pours), the design-rule and
//! electrical-rule checks, the bill of materials, and the fabrication outputs (Gerber RS-274X,
//! Excellon drill, pick-and-place). Plain Rust with no UI, so it can be checked on its own.
//!
//! Units: millimetres. The schematic grid is 2.54 mm; the board's origin is its lower-left corner
//! and y runs up (as on a fabrication drawing).
#![allow(unexpected_cfgs)]
use std::collections::{BTreeMap, BTreeSet, HashMap};
use std::fmt::Write as _;

pub type P = [f64; 2];

pub const GRID: f64 = 2.54;

// ------------------------------------------------------------------------------------------ library

/// How a symbol is drawn and where its pins sit (in schematic mm, rotation 0).
#[cfg_attr(not(standalone), derive(serde::Serialize, serde::Deserialize))]
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Kind {
    Resistor,
    Capacitor,
    Polarized,
    Inductor,
    Diode,
    Led,
    Npn,
    Nmos,
    Regulator,
    Ic,
    Connector,
    Switch,
    Crystal,
    Power,
    Ground,
    Potentiometer,
    Thermistor,
    Varistor,
    Ldr,
    Ferrite,
    Transformer,
    Fuse,
    Zener,
    Schottky,
    Tvs,
    Bridge,
    Pnp,
    Pmos,
    Njf,
    Pjf,
    Igbt,
    Scr,
    Triac,
    Opto,
    Relay,
    SwitchSpdt,
    Buzzer,
    TestPoint,
    /// A source of the circuit simulation: drawn and simulated, never built.
    Source,
}

/// A pad of a footprint.
#[cfg_attr(not(standalone), derive(serde::Serialize, serde::Deserialize))]
#[derive(Clone, Debug, PartialEq)]
pub struct Pad {
    pub num: String,
    pub at: P,
    pub size: P,
    /// Round (true) or rectangular.
    pub round: bool,
    /// Through-hole drill diameter, 0 for SMD.
    pub drill: f64,
    /// A slot instead of a round hole: how much longer than `drill` it is, along the pad's long side.
    #[cfg_attr(not(standalone), serde(default))]
    pub slot: f64,
}

#[cfg_attr(not(standalone), derive(serde::Serialize, serde::Deserialize))]
#[derive(Clone, Debug, PartialEq)]
pub struct Footprint {
    pub name: String,
    pub pads: Vec<Pad>,
    /// Courtyard half-size (the part's outline for placement and silkscreen).
    pub half: P,
    /// Body height for the 3D board (mm).
    pub height: f64,
    /// Silkscreen lines: [x0, y0, x1, y1].
    #[cfg_attr(not(standalone), serde(default))]
    pub silk: Vec<[f64; 4]>,
    /// Where the dimensions come from: "standard", "datasheet" or "typical"; empty for one read from a file.
    #[cfg_attr(not(standalone), serde(default))]
    pub source: String,
}

/// One pad of a built-in package: number, x, y, width, height, round, drill, slot length.
pub type PadRow = (&'static str, f64, f64, f64, f64, bool, f64, f64);

/// A built-in package (see `mechatronics/app/workbench/parts/packages.py`).
pub struct PackageData {
    pub name: &'static str,
    /// The id of its 3D part in the parts library, empty for bare copper.
    pub model: &'static str,
    pub source: &'static str,
    pub half: P,
    pub height: f64,
    pub pads: &'static [PadRow],
    pub silk: &'static [[f64; 4]],
}

/// A library part in one of its packages.
pub struct LibOption {
    pub footprint: &'static str,
    pub model: &'static str,
    pub mpn: &'static str,
    /// Pin names, pin 1 first; "A4=VBUS" names pad A4. Empty: numbered pins.
    pub pins: &'static [&'static str],
    /// The maker's datasheet its ratings were read in (empty for none), and which of them.
    pub sheet: &'static str,
    pub read: &'static [&'static str],
}

/// A library part: what the place tool offers.
pub struct LibPart {
    pub name: &'static str,
    pub group: &'static str,
    pub kind: Kind,
    pub prefix: &'static str,
    /// The value it is placed with; empty: its package's name.
    pub value: &'static str,
    pub ratings: &'static str,
    /// The single ratings in that text.
    pub rated: &'static [&'static str],
    /// An approximate SPICE model, empty when there is none.
    pub spice: &'static str,
    /// The most volts, amps and watts it stands; 0 where that is not known.
    pub limits: [f64; 3],
    pub source: &'static str,
    pub tags: &'static str,
    pub options: &'static [LibOption],
}

#[rustfmt::skip]
#[allow(clippy::approx_constant)]
#[path = "mech_ecad_parts.rs"]
mod parts;
pub use parts::{LIBRARY, PACKAGES, WATTS};

#[path = "mech_ecad_copper.rs"]
mod copper;
pub use copper::{corner, on_layer, on_track, via_at};

/// What stands behind a rating that was not read in a datasheet.
pub const TYPICAL: &str = "typical";

/// A built-in package's data, by name.
pub fn package(name: &str) -> Option<&'static PackageData> {
    PACKAGES.binary_search_by(|p| p.name.cmp(name)).ok().and_then(|i| PACKAGES.get(i))
}

/// The built-in footprints, by name.
pub fn footprint(name: &str) -> Option<Footprint> {
    let p = package(name)?;
    let pads =
        p.pads.iter().map(|&(num, x, y, w, h, round, drill, slot)| Pad { num: num.into(), at: [x, y], size: [w, h], round, drill, slot }).collect();
    Some(Footprint { name: name.into(), pads, half: p.half, height: p.height, silk: p.silk.to_vec(), source: p.source.into() })
}

/// The built-in footprints' names, numbers in counting order (1x2 before 1x10).
pub fn footprint_names() -> Vec<String> {
    let key = |s: &str| -> Vec<(u64, char)> {
        let mut out = Vec::new();
        let mut number: Option<u64> = None;
        for c in s.chars() {
            if let Some(d) = c.to_digit(10) {
                number = Some(number.unwrap_or(0).saturating_mul(10).saturating_add(u64::from(d)));
            } else {
                if let Some(n) = number.take() {
                    out.push((n, '0'));
                }
                out.push((0, c));
            }
        }
        if let Some(n) = number {
            out.push((n, '0'));
        }
        out
    };
    let mut v: Vec<String> = PACKAGES.iter().map(|p| p.name.to_string()).collect();
    v.sort_by_cached_key(|n| key(n));
    v
}

pub fn lib_part(name: &str) -> Option<&'static LibPart> {
    LIBRARY.iter().find(|l| l.name == name)
}

/// The library parts' groups, in library order.
pub fn lib_groups() -> Vec<&'static str> {
    let mut v: Vec<&'static str> = Vec::new();
    for l in LIBRARY {
        if !v.contains(&l.group) {
            v.push(l.group);
        }
    }
    v
}

impl LibPart {
    /// Whether every word of `query` (lower case) is in the part's name, value, tags, group, packages or part numbers,
    /// and the package that matches the most words best (None: the part does not match).
    pub fn matches(&self, query: &str) -> Option<usize> {
        let own = format!("{} {} {} {}", self.name, self.value, self.tags, self.group).to_lowercase();
        let words: Vec<&str> = query.split_whitespace().filter(|w| !own.contains(w)).collect();
        if words.is_empty() {
            return Some(0);
        }
        self.options.iter().position(|o| {
            let t = format!("{} {}", o.footprint, o.mpn).to_lowercase();
            // "1x4" must not find "1x40"
            words.iter().all(|w| {
                t.match_indices(w)
                    .any(|(i, _)| !(w.ends_with(|c: char| c.is_ascii_digit()) && t[i + w.len()..].starts_with(|c: char| c.is_ascii_digit())))
            })
        })
    }
}

// ------------------------------------------------------------------------------------------ values

pub const E24: [f64; 24] = [1.0, 1.1, 1.2, 1.3, 1.5, 1.6, 1.8, 2.0, 2.2, 2.4, 2.7, 3.0, 3.3, 3.6, 3.9, 4.3, 4.7, 5.1, 5.6, 6.2, 6.8, 7.5, 8.2, 9.1];

/// A preferred-number series.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Series {
    E12,
    E24,
    E96,
}

/// The value of the series nearest to `v` (by ratio).
pub fn nearest(series: Series, v: f64) -> f64 {
    if !v.is_finite() || v <= 0.0 {
        return v;
    }
    let decade = 10f64.powf(v.log10().floor());
    let steps: Vec<f64> = match series {
        Series::E12 => E24.iter().step_by(2).copied().collect(),
        Series::E24 => E24.to_vec(),
        Series::E96 => (0..96).map(|i| (10f64.powf(f64::from(i) / 96.0) * 100.0).round() / 100.0).collect(),
    };
    let off = |x: f64| (x / v).ln().abs();
    steps.iter().copied().chain([10.0]).map(|x| x * decade).min_by(|a, b| off(*a).total_cmp(&off(*b))).unwrap_or(v)
}

/// The number in a component value: "4k7", "0R1", "100n", "100u 16V", "5V1", "600R@100MHz", "1M".
pub fn parse_value(text: &str) -> Option<f64> {
    let t = text.trim().trim_start_matches('+');
    let (sign, t) = t.strip_prefix('-').map_or((1.0, t), |r| (-1.0, r));
    let end = t.find(|c: char| !(c.is_ascii_digit() || c == '.')).unwrap_or(t.len());
    let (whole, rest) = t.split_at(end);
    let base: f64 = whole.parse().ok()?;
    let rest = rest.trim_start();
    let Some(unit) = rest.chars().next() else { return Some(sign * base) };
    let mult = match unit {
        'p' => 1e-12,
        'n' => 1e-9,
        'u' | 'µ' | 'μ' => 1e-6,
        'm' => 1e-3,
        'k' | 'K' => 1e3,
        'M' => 1e6,
        'G' => 1e9,
        _ => 1.0,
    };
    // The unit letter may stand for the decimal point: 4k7.
    let decimals: String = rest[unit.len_utf8()..].chars().take_while(char::is_ascii_digit).collect();
    let number = if decimals.is_empty() || whole.contains('.') { base } else { format!("{whole}.{decimals}").parse().ok()? };
    Some(sign * number * mult)
}

/// What a simulation source gives, from its value.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct SourceValue {
    /// A current source (A), not a voltage source (V).
    pub current: bool,
    /// The steady value, a sine's peak, or a pulse's height.
    pub size: f64,
    pub offset: f64,
    pub hertz: Option<f64>,
    /// The part of the time a pulse is high (0 to 1); None: not a pulse.
    pub duty: Option<f64>,
}

/// Read a source's value: "5V", "10mA", "12V 50Hz" (sine, peak), "12Vrms 50Hz", "5V 1kHz 50%" (pulse),
/// "1V 1kHz +2.5V" (shifted).
pub fn parse_source(text: &str) -> Option<SourceValue> {
    // A unit written apart belongs to the number before it.
    let mut words: Vec<String> = Vec::new();
    for w in text.split_whitespace() {
        match words.last_mut() {
            Some(last) if !w.contains(|c: char| c.is_ascii_digit()) => last.push_str(w),
            _ => words.push(w.to_string()),
        }
    }
    let (mut size, mut offset, mut hertz, mut duty) = (None, None, None, None);
    for w in &words {
        let l = w.to_ascii_lowercase();
        let v = parse_value(w).filter(|v| v.is_finite())?;
        let place = if l.ends_with("hz") {
            &mut hertz
        } else if l.ends_with('%') {
            &mut duty
        } else if size.is_none() {
            let effective = l.ends_with("vrms") || l.ends_with("vac") || l.ends_with("arms");
            size = Some((v * if effective { std::f64::consts::SQRT_2 } else { 1.0 }, l.trim_end_matches("rms").ends_with('a')));
            continue;
        } else {
            &mut offset
        };
        if place.replace(v).is_some() {
            return None;
        }
    }
    let (size, current) = size?;
    let good = hertz.is_none_or(|h| h > 0.0) && duty.is_none_or(|d| (0.0..=100.0).contains(&d) && hertz.is_some());
    good.then(|| SourceValue { current, size, offset: offset.unwrap_or(0.0), hertz, duty: duty.map(|d| d / 100.0) })
}

/// A value the way it is written on a schematic: 4.7k, 100n, 10u.
pub fn write_value(v: f64) -> String {
    for (m, s) in [(1e9, "G"), (1e6, "M"), (1e3, "k"), (1.0, ""), (1e-3, "m"), (1e-6, "u"), (1e-9, "n"), (1e-12, "p")] {
        if v.abs() >= m * 0.9995 {
            let q = v / m;
            let digits = if q >= 99.95 {
                0
            } else if q >= 9.995 {
                1
            } else {
                2
            };
            let t = format!("{q:.digits$}");
            let t = if t.contains('.') { t.trim_end_matches('0').trim_end_matches('.') } else { &t };
            return format!("{t}{s}");
        }
    }
    format!("{v}")
}

// ------------------------------------------------------------------------------------------ design

#[cfg_attr(not(standalone), derive(serde::Serialize, serde::Deserialize))]
#[derive(Clone, Debug, PartialEq)]
pub struct Part {
    pub refdes: String,
    pub kind: Kind,
    pub value: String,
    pub footprint: String,
    /// Pin names, pin 1 first; "A4=VBUS" names pad A4 (empty: numbered pins).
    pub pins: Vec<String>,
    pub mpn: String,
    pub manufacturer: String,
    pub supplier_pn: String,
    pub price: f64,
    /// Schematic position and rotation (quarter turns).
    pub at: P,
    pub rot: u8,
    /// Board position (mm), rotation (degrees) and side.
    pub pcb: Option<(P, f64, bool)>,
    /// The library part it was placed from, empty when unknown.
    #[cfg_attr(not(standalone), serde(default))]
    pub lib: String,
    /// How it is set for the simulation: a switch's position (0 open or NC, 1 closed or NO), a
    /// potentiometer's wiper (0 at pin 1, 1 at pin 3).
    #[cfg_attr(not(standalone), serde(default))]
    pub setting: Option<f64>,
}

/// A pin entry's pad number and name.
fn split_pin(entry: &str, i: usize) -> (String, String) {
    match entry.split_once('=') {
        Some((num, name)) if !num.is_empty() && !name.is_empty() => (num.to_string(), name.to_string()),
        _ => (format!("{}", i + 1), entry.to_string()),
    }
}

impl Part {
    pub fn is_power(&self) -> bool {
        matches!(self.kind, Kind::Power | Kind::Ground)
    }
    /// Whether it is a real part, that is bought and put on the board.
    pub fn is_real(&self) -> bool {
        !self.is_power() && self.kind != Kind::Source
    }
    /// Its library entry, also for a part placed before it was noted down.
    pub fn library(&self) -> Option<&'static LibPart> {
        lib_part(&self.lib).or_else(|| LIBRARY.iter().find(|l| l.name == self.value))
    }
    /// Whether a switch is closed (or thrown over to NO).
    pub fn thrown(&self) -> bool {
        self.setting.is_some_and(|v| v >= 0.5)
    }
    /// Where a potentiometer's wiper stands, from pin 1 (0) to pin 3 (1).
    pub fn wiper(&self) -> f64 {
        self.setting.unwrap_or(0.5).clamp(0.0, 1.0)
    }
    /// A library part in one of its packages.
    pub fn from_lib(lib: &LibPart, option: usize, refdes: String, at: P, rot: u8) -> Part {
        let o = lib.options.get(option).or_else(|| lib.options.first());
        let fp = o.map_or("", |o| o.footprint);
        Part {
            refdes,
            kind: lib.kind,
            value: if lib.value.is_empty() { fp.to_string() } else { lib.value.to_string() },
            footprint: fp.to_string(),
            pins: o.map(|o| o.pins.iter().map(|s| s.to_string()).collect()).unwrap_or_default(),
            mpn: o.map_or("", |o| o.mpn).to_string(),
            manufacturer: String::new(),
            supplier_pn: String::new(),
            price: 0.0,
            at,
            rot,
            pcb: None,
            lib: lib.name.to_string(),
            setting: None,
        }
    }
    /// Its library part's data for the package it has now.
    pub fn option(&self) -> Option<&'static LibOption> {
        lib_part(&self.lib)?.options.iter().find(|o| o.footprint == self.footprint)
    }
    /// Change the package. A library part takes that package's pins and part number with it, unless they were edited.
    pub fn set_footprint(&mut self, name: &str) {
        let old = self.option();
        let was = std::mem::replace(&mut self.footprint, name.to_string());
        // A supplier's code and price are for the package they were given for.
        if was != name {
            self.supplier_pn.clear();
            self.price = 0.0;
        }
        let Some(new) = self.option() else { return };
        let same = |pins: &[String], o: &LibOption| pins.iter().map(String::as_str).eq(o.pins.iter().copied());
        if old.is_none_or(|o| same(&self.pins, o)) {
            self.pins = new.pins.iter().map(|s| s.to_string()).collect();
        }
        if old.is_none_or(|o| o.mpn == self.mpn) {
            self.mpn = new.mpn.to_string();
        }
        if self.value == was {
            self.value = name.to_string();
        }
    }
    /// Its ratings, each with its source: the link of the datasheet it was read in, or "typical".
    pub fn ratings(&self) -> Vec<(String, &'static str)> {
        let lib = self.library();
        // The datasheet is of one part number: another one typed in has ratings of its own.
        let o = self.option().filter(|o| o.mpn == self.mpn && !o.sheet.is_empty());
        let source = |t: &str| o.filter(|o| o.read.contains(&t)).map_or(TYPICAL, |o| o.sheet);
        let mut out: Vec<(String, &'static str)> = lib.map_or(&[][..], |l| l.rated).iter().map(|t| (t.to_string(), source(t))).collect();
        // The heat the simulator lets the package have.
        let heats = matches!(self.kind, Kind::Resistor | Kind::Npn | Kind::Pnp | Kind::Nmos | Kind::Pmos | Kind::Njf | Kind::Pjf);
        if let Some((name, w)) = WATTS.iter().find(|(n, _)| heats && *n == self.footprint) {
            out.push((format!("{w} W in {name}"), TYPICAL));
        }
        out
    }
    /// Where its ratings come from, in one line for the BOM.
    pub fn rating_source(&self) -> String {
        const CHECK: &str = "typical: check datasheet";
        let all = self.ratings();
        let link = all.iter().map(|(_, s)| *s).find(|s| *s != TYPICAL);
        let typical: Vec<&str> = all.iter().filter(|(_, s)| *s == TYPICAL).map(|(t, _)| t.as_str()).collect();
        match link {
            None => CHECK.to_string(),
            Some(url) if typical.is_empty() => format!("datasheet: {url}"),
            Some(url) => format!("datasheet: {url}; {CHECK} for {}", typical.join(", ")),
        }
    }
    /// The id of its 3D part in the parts library, empty when it has none.
    pub fn model(&self) -> &'static str {
        self.option().map(|o| o.model).or_else(|| package(&self.footprint).map(|p| p.model)).unwrap_or("")
    }
    /// The number of schematic pins: from the footprint's distinct pad numbers, else the kind's.
    pub fn pin_count(&self) -> usize {
        match self.kind {
            Kind::Ic | Kind::Connector => self.pin_table().len(),
            _ => self.sch_pins().len(),
        }
    }
    /// Every pin's (pad number, name): the named ones, then the footprint's remaining pads by number.
    pub fn pin_table(&self) -> Vec<(String, String)> {
        let mut out: Vec<(String, String)> = self.pins.iter().enumerate().map(|(i, e)| split_pin(e, i)).collect();
        for pad in package(&self.footprint).map_or(&[][..], |p| p.pads) {
            if !out.iter().any(|(n, _)| n == pad.0) {
                out.push((pad.0.to_string(), pad.0.to_string()));
            }
        }
        if out.is_empty() {
            out.push(("1".into(), "1".into()));
        }
        out
    }
    /// A pad's pin name, by its number.
    pub fn name_of(&self, num: &str) -> String {
        self.pins.iter().enumerate().map(|(i, e)| split_pin(e, i)).find(|(n, _)| n == num).map_or_else(|| num.to_string(), |(_, name)| name)
    }
    /// The pad a symbol's pin sits on: the one with that name, else `pad` (parts placed before pins had names).
    pub fn slot(&self, name: &str, pad: &str) -> String {
        self.pins.iter().enumerate().map(|(i, e)| split_pin(e, i)).find(|(_, n)| n == name).map_or_else(|| pad.to_string(), |(num, _)| num)
    }
    /// The schematic pins: (pad number, offset at rotation 0, outward direction).
    pub fn sch_pins(&self) -> Vec<(String, P, P)> {
        const G: f64 = GRID;
        const LEFT: P = [-1.0, 0.0];
        const RIGHT: P = [1.0, 0.0];
        const UP: P = [0.0, -1.0];
        const DOWN: P = [0.0, 1.0];
        let pin = |name: &str, pad: &str, at: P, dir: P| (self.slot(name, pad), at, dir);
        let two = |a: (&str, &str), b: (&str, &str)| vec![pin(a.0, a.1, [-2.0 * G, 0.0], LEFT), pin(b.0, b.1, [2.0 * G, 0.0], RIGHT)];
        // A transistor: the control pin on the left, one pin up and one down.
        let three = |a: (&str, &str), b: (&str, &str), c: (&str, &str)| {
            vec![pin(a.0, a.1, [-2.0 * G, 0.0], LEFT), pin(b.0, b.1, [G, -2.0 * G], UP), pin(c.0, c.1, [G, 2.0 * G], DOWN)]
        };
        match self.kind {
            Kind::Power | Kind::TestPoint => vec![("1".into(), [0.0, 0.0], DOWN)],
            Kind::Ground => vec![("1".into(), [0.0, 0.0], UP)],
            Kind::Resistor
            | Kind::Capacitor
            | Kind::Polarized
            | Kind::Inductor
            | Kind::Switch
            | Kind::Thermistor
            | Kind::Varistor
            | Kind::Ldr
            | Kind::Ferrite
            | Kind::Fuse
            | Kind::Buzzer => two(("1", "1"), ("2", "2")),
            // Diodes: anode on the left, cathode on the right (pad 1 is the cathode).
            Kind::Diode | Kind::Led | Kind::Zener | Kind::Schottky | Kind::Tvs => two(("A", "2"), ("K", "1")),
            // A four-pad crystal has its second end on pad 3.
            Kind::Crystal => {
                let far = if package(&self.footprint).is_some_and(|p| p.pads.len() < 3) { "2" } else { "3" };
                two(("1", "1"), ("2", far))
            }
            Kind::Npn => three(("B", "1"), ("C", "3"), ("E", "2")),
            Kind::Pnp => three(("B", "1"), ("E", "2"), ("C", "3")),
            Kind::Nmos | Kind::Njf => three(("G", "1"), ("D", "3"), ("S", "2")),
            Kind::Pmos | Kind::Pjf => three(("G", "1"), ("S", "2"), ("D", "3")),
            Kind::Igbt => three(("G", "1"), ("C", "2"), ("E", "3")),
            Kind::Regulator => {
                vec![pin("IN", "3", [-3.0 * G, 0.0], LEFT), pin("OUT", "2", [3.0 * G, 0.0], RIGHT), pin("GND", "1", [0.0, 2.0 * G], DOWN)]
            }
            Kind::Potentiometer => {
                vec![pin("1", "1", [-2.0 * G, 0.0], LEFT), pin("3", "3", [2.0 * G, 0.0], RIGHT), pin("W", "2", [0.0, 2.0 * G], DOWN)]
            }
            Kind::Scr => vec![pin("A", "2", [-2.0 * G, 0.0], LEFT), pin("K", "1", [2.0 * G, 0.0], RIGHT), pin("G", "3", [G, 2.0 * G], DOWN)],
            Kind::Triac => vec![pin("MT2", "2", [-2.0 * G, 0.0], LEFT), pin("MT1", "1", [2.0 * G, 0.0], RIGHT), pin("G", "3", [G, 2.0 * G], DOWN)],
            Kind::Transformer => vec![
                pin("P1", "1", [-2.0 * G, -G], LEFT),
                pin("P2", "2", [-2.0 * G, G], LEFT),
                pin("S1", "4", [2.0 * G, -G], RIGHT),
                pin("S2", "3", [2.0 * G, G], RIGHT),
            ],
            Kind::Source => vec![pin("+", "1", [0.0, -2.0 * G], UP), pin("-", "2", [0.0, 2.0 * G], DOWN)],
            Kind::Bridge => vec![
                pin("AC1", "1", [0.0, -2.0 * G], UP),
                pin("AC2", "2", [0.0, 2.0 * G], DOWN),
                pin("+", "3", [2.0 * G, 0.0], RIGHT),
                pin("-", "4", [-2.0 * G, 0.0], LEFT),
            ],
            Kind::Opto => vec![
                pin("A", "1", [-3.0 * G, -G], LEFT),
                pin("K", "2", [-3.0 * G, G], LEFT),
                pin("C", "4", [3.0 * G, -G], RIGHT),
                pin("E", "3", [3.0 * G, G], RIGHT),
            ],
            Kind::Relay => vec![
                pin("COIL1", "2", [-2.0 * G, -2.0 * G], UP),
                pin("COIL2", "5", [-2.0 * G, 2.0 * G], DOWN),
                pin("COM", "1", [G, 2.0 * G], DOWN),
                pin("NC", "4", [0.0, -2.0 * G], UP),
                pin("NO", "3", [2.0 * G, -2.0 * G], UP),
            ],
            Kind::SwitchSpdt => {
                vec![pin("COM", "2", [-2.0 * G, 0.0], LEFT), pin("NC", "1", [2.0 * G, -G], RIGHT), pin("NO", "3", [2.0 * G, G], RIGHT)]
            }
            Kind::Connector => self.pin_table().into_iter().enumerate().map(|(i, (num, _))| (num, [-2.0 * G, i as f64 * G], LEFT)).collect(),
            Kind::Ic => {
                let table = self.pin_table();
                let n = table.len();
                let left = n.div_ceil(2);
                table
                    .into_iter()
                    .enumerate()
                    .map(
                        |(i, (num, _))| {
                            if i < left { (num, [-4.0 * G, i as f64 * G], LEFT) } else { (num, [4.0 * G, (n - 1 - i) as f64 * G], RIGHT) }
                        },
                    )
                    .collect()
            }
        }
    }
    /// The symbol's box half-size at rotation 0 (for picking and the IC outline).
    pub fn sch_half(&self) -> P {
        match self.kind {
            Kind::Ic => [3.0 * GRID, (self.pin_count().div_ceil(2) as f64) * GRID / 2.0 + GRID / 2.0],
            Kind::Connector => [GRID, (self.pin_count() as f64) * GRID / 2.0],
            Kind::Regulator => [2.0 * GRID, 1.5 * GRID],
            Kind::Power | Kind::Ground => [GRID, GRID],
            Kind::Transformer | Kind::Bridge | Kind::SwitchSpdt | Kind::Source => [1.5 * GRID, 1.5 * GRID],
            Kind::Opto => [2.0 * GRID, 1.6 * GRID],
            Kind::Relay => [2.7 * GRID, 1.4 * GRID],
            Kind::TestPoint => [0.6 * GRID, 0.7 * GRID],
            _ => [1.5 * GRID, GRID],
        }
    }
    /// The symbol's centre offset at rotation 0 (ICs and connectors grow downward from the pin 1 row).
    pub fn sch_center(&self) -> P {
        match self.kind {
            Kind::Ic => [0.0, (self.pin_count().div_ceil(2) as f64 - 1.0) * GRID / 2.0],
            Kind::Connector => [-GRID, (self.pin_count() as f64 - 1.0) * GRID / 2.0],
            Kind::Regulator => [0.0, 0.5 * GRID],
            Kind::Power => [0.0, -GRID * 0.6],
            Kind::Ground => [0.0, GRID * 0.6],
            Kind::TestPoint => [0.0, -GRID * 0.6],
            _ => [0.0, 0.0],
        }
    }
    /// Where a schematic pin (by its offset) lands at this part's position and rotation.
    pub fn place(&self, off: P) -> P {
        let r = rot(off, self.rot);
        [self.at[0] + r[0], self.at[1] + r[1]]
    }
}

pub fn rot(p: P, q: u8) -> P {
    match q % 4 {
        0 => p,
        1 => [-p[1], p[0]],
        2 => [-p[0], -p[1]],
        _ => [p[1], -p[0]],
    }
}

#[cfg_attr(not(standalone), derive(serde::Serialize, serde::Deserialize))]
#[derive(Clone, Debug, PartialEq)]
pub struct Wire {
    pub a: P,
    pub b: P,
}

#[cfg_attr(not(standalone), derive(serde::Serialize, serde::Deserialize))]
#[derive(Clone, Debug, PartialEq)]
pub struct Label {
    pub name: String,
    pub at: P,
}

#[cfg_attr(not(standalone), derive(serde::Serialize, serde::Deserialize))]
#[derive(Clone, Debug, PartialEq)]
pub struct Track {
    pub a: P,
    pub b: P,
    pub width: f64,
    /// 0: top copper (F.Cu), 1: bottom (B.Cu).
    pub layer: u8,
    pub net: String,
}

#[cfg_attr(not(standalone), derive(serde::Serialize, serde::Deserialize))]
#[derive(Clone, Debug, PartialEq)]
pub struct Via {
    pub at: P,
    pub size: f64,
    pub drill: f64,
    pub net: String,
}

#[cfg_attr(not(standalone), derive(serde::Serialize, serde::Deserialize))]
#[derive(Clone, Debug, PartialEq)]
pub struct Rules {
    pub clearance: f64,
    pub track: f64,
    pub via: f64,
    pub via_drill: f64,
    pub edge: f64,
}

impl Default for Rules {
    fn default() -> Self {
        Rules { clearance: 0.2, track: 0.25, via: 0.6, via_drill: 0.3, edge: 0.3 }
    }
}

#[cfg_attr(not(standalone), derive(serde::Serialize, serde::Deserialize))]
#[derive(Clone, Debug, PartialEq)]
pub struct Board {
    pub width: f64,
    pub height: f64,
    pub corner: f64,
    pub thickness: f64,
    /// A copper pour: (net, layer).
    pub pours: Vec<(String, u8)>,
}

impl Default for Board {
    fn default() -> Self {
        Board { width: 60.0, height: 40.0, corner: 2.0, thickness: 1.6, pours: Vec::new() }
    }
}

#[cfg_attr(not(standalone), derive(serde::Serialize, serde::Deserialize))]
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Design {
    pub name: String,
    pub parts: Vec<Part>,
    pub wires: Vec<Wire>,
    pub labels: Vec<Label>,
    pub tracks: Vec<Track>,
    pub vias: Vec<Via>,
    pub board: Board,
    pub rules: Rules,
    /// Footprints read from KiCad files, by name (they take precedence over the built-in ones).
    #[cfg_attr(not(standalone), serde(default))]
    pub custom: BTreeMap<String, Footprint>,
    #[cfg_attr(not(standalone), serde(default))]
    pub sim: SimSetup,
}

/// How the circuit is simulated.
#[cfg_attr(not(standalone), derive(serde::Serialize, serde::Deserialize))]
#[cfg_attr(not(standalone), serde(default))]
#[derive(Clone, Debug, PartialEq)]
pub struct SimSetup {
    /// The time a run covers (s).
    pub seconds: f64,
    /// Whether a run starts with nothing charged, as when the power is switched on.
    pub from_nothing: bool,
    /// The voltages of power symbols whose name does not say it (VCC, VBAT).
    pub rails: BTreeMap<String, f64>,
}

impl Default for SimSetup {
    fn default() -> Self {
        SimSetup { seconds: 0.01, from_nothing: true, rails: BTreeMap::new() }
    }
}

impl SimSetup {
    /// A power symbol's voltage: from its name (+5V, -12V, +3V3), else the one given to it.
    pub fn rail(&self, name: &str) -> Option<f64> {
        parse_value(name).or_else(|| self.rails.get(name).copied())
    }
}

/// Whether a net is the one voltages are measured from.
pub fn is_ground(net: &str) -> bool {
    net.eq_ignore_ascii_case("GND") || net == "0"
}

fn close(a: P, b: P) -> bool {
    (a[0] - b[0]).abs() < 1e-3 && (a[1] - b[1]).abs() < 1e-3
}

fn on_segment(p: P, a: P, b: P) -> bool {
    let (dx, dy) = (b[0] - a[0], b[1] - a[1]);
    let len2 = dx * dx + dy * dy;
    if len2 < 1e-12 {
        return close(p, a);
    }
    let t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / len2;
    if !(-1e-6..=1.0 + 1e-6).contains(&t) {
        return false;
    }
    let q = [a[0] + t * dx, a[1] + t * dy];
    close(p, q)
}

struct Dsu(Vec<usize>);
impl Dsu {
    fn new(n: usize) -> Self {
        Dsu((0..n).collect())
    }
    fn find(&mut self, x: usize) -> usize {
        let mut r = x;
        while self.0[r] != r {
            r = self.0[r];
        }
        let mut y = x;
        while self.0[y] != r {
            let n = self.0[y];
            self.0[y] = r;
            y = n;
        }
        r
    }
    fn union(&mut self, a: usize, b: usize) {
        let (ra, rb) = (self.find(a), self.find(b));
        if ra != rb {
            self.0[ra] = rb;
        }
    }
}

/// A connection point of a part: (part index, pad number).
pub type PinRef = (usize, String);

#[derive(Clone, Debug, Default, PartialEq)]
pub struct Netlist {
    /// Net name → its pins (power symbols excluded).
    pub nets: BTreeMap<String, Vec<PinRef>>,
    /// (part, pad) → net name.
    pub of_pin: HashMap<(usize, String), String>,
    /// Pins no wire or label reaches.
    pub unconnected: Vec<PinRef>,
    /// Each wire's net, empty for one that reaches no pin.
    pub of_wire: Vec<String>,
    /// The power and ground symbols on each net that has any.
    pub rails: BTreeMap<String, BTreeSet<String>>,
}

impl Design {
    /// A footprint by name: one read into this design, else a built-in one.
    pub fn fp(&self, name: &str) -> Option<Footprint> {
        self.custom.get(name).cloned().or_else(|| footprint(name))
    }

    /// Work the netlist out of the schematic: wires join at their ends and where an end lies on
    /// another wire; pins and labels join what they touch; labels and power symbols of one name are
    /// one net. Nets are named by a label or power symbol on them, else after their first pin.
    pub fn netlist(&self) -> Netlist {
        let mut pts: Vec<P> = Vec::new();
        let mut owner: Vec<Option<PinRef>> = Vec::new();
        let mut names: Vec<Option<String>> = Vec::new();
        for (i, part) in self.parts.iter().enumerate() {
            for (num, off, _) in part.sch_pins() {
                pts.push(part.place(off));
                owner.push(Some((i, num)));
                names.push(if part.is_power() { Some(part.value.clone()) } else { None });
            }
        }
        let wire_start = pts.len();
        for w in &self.wires {
            pts.push(w.a);
            owner.push(None);
            names.push(None);
            pts.push(w.b);
            owner.push(None);
            names.push(None);
        }
        for l in &self.labels {
            pts.push(l.at);
            owner.push(None);
            names.push(Some(l.name.clone()));
        }
        let n = pts.len();
        let mut d = Dsu::new(n);
        for (k, _) in self.wires.iter().enumerate() {
            d.union(wire_start + 2 * k, wire_start + 2 * k + 1);
        }
        // Coincident points, and points on a wire's run.
        let mut grid: HashMap<(i64, i64), Vec<usize>> = HashMap::new();
        for (i, p) in pts.iter().enumerate() {
            grid.entry(((p[0] * 100.0).round() as i64, (p[1] * 100.0).round() as i64)).or_default().push(i);
        }
        for v in grid.values() {
            for w in v.windows(2) {
                d.union(w[0], w[1]);
            }
        }
        for (k, w) in self.wires.iter().enumerate() {
            for (i, p) in pts.iter().enumerate() {
                if i != wire_start + 2 * k && i != wire_start + 2 * k + 1 && on_segment(*p, w.a, w.b) {
                    d.union(i, wire_start + 2 * k);
                }
            }
        }
        // One name, one net.
        let mut by_name: HashMap<String, usize> = HashMap::new();
        for (i, name) in names.iter().enumerate().take(n) {
            if let Some(nm) = name {
                if let Some(&j) = by_name.get(nm) {
                    d.union(i, j);
                } else {
                    by_name.insert(nm.clone(), i);
                }
            }
        }
        let mut groups: BTreeMap<usize, Vec<usize>> = BTreeMap::new();
        for i in 0..n {
            groups.entry(d.find(i)).or_default().push(i);
        }
        let mut out = Netlist { of_wire: vec![String::new(); self.wires.len()], ..Default::default() };
        let mut used = BTreeSet::new();
        for members in groups.values() {
            let pins: Vec<PinRef> = members.iter().filter_map(|i| owner[*i].clone()).filter(|(p, _)| !self.parts[*p].is_power()).collect();
            let name = members.iter().filter_map(|i| names[*i].clone()).min();
            let touched = members.len() > 1;
            if pins.is_empty() {
                continue;
            }
            if !touched && name.is_none() {
                out.unconnected.push(pins[0].clone());
                continue;
            }
            let mut name = name.unwrap_or_else(|| {
                let (p, num) = &pins[0];
                format!("Net-({}-Pad{})", self.parts[*p].refdes, num)
            });
            while used.contains(&name) {
                name.push('_');
            }
            used.insert(name.clone());
            for i in members {
                if let Some(w) = i.checked_sub(wire_start).map(|k| k / 2).and_then(|k| out.of_wire.get_mut(k)) {
                    w.clone_from(&name);
                }
                if let Some((p, _)) = owner[*i].as_ref().filter(|(p, _)| self.parts[*p].is_power()) {
                    out.rails.entry(name.clone()).or_default().insert(self.parts[*p].value.clone());
                }
            }
            for pin in &pins {
                out.of_pin.insert(pin.clone(), name.clone());
                // A symbol shows one pin where the package has several pads of that name (a regulator's
                // tab, a power transistor's drain pads): they are all on the net.
                let part = &self.parts[pin.0];
                if !matches!(part.kind, Kind::Ic | Kind::Connector) {
                    let pin_name = part.name_of(&pin.1);
                    for (num, _) in part.pin_table().into_iter().filter(|(_, n)| *n == pin_name) {
                        out.of_pin.insert((pin.0, num), name.clone());
                    }
                }
            }
            if pins.len() == 1 && !touched {
                out.unconnected.push(pins[0].clone());
            }
            out.nets.insert(name, pins);
        }
        out
    }

    /// Electrical rule check: duplicate designators, pins left open, nets with one pin, parts
    /// without a footprint.
    pub fn erc(&self) -> Vec<String> {
        let mut out = Vec::new();
        let mut seen = BTreeMap::new();
        for p in self.parts.iter().filter(|p| !p.is_power()) {
            *seen.entry(p.refdes.clone()).or_insert(0) += 1;
            if p.is_real() && self.fp(&p.footprint).is_none() {
                out.push(format!("{}: no footprint", p.refdes));
            }
        }
        for (r, n) in seen {
            if n > 1 {
                out.push(format!("{r} is used {n} times: Annotate"));
            }
        }
        out.extend(self.pins_without_pads());
        let nl = self.netlist();
        for (p, num) in &nl.unconnected {
            let part = &self.parts[*p];
            let name = part.name_of(num);
            if !name.eq_ignore_ascii_case("NC") {
                out.push(format!("{} pin {num} ({name}) is not connected", part.refdes));
            }
        }
        for (net, pins) in &nl.nets {
            if pins.len() == 1 && !net.starts_with("Net-(") {
                out.push(format!("net {net} reaches only {} pin {}", self.parts[pins[0].0].refdes, pins[0].1));
            }
        }
        out
    }

    /// Give every part a designator in reading order (top to bottom, left to right) by prefix.
    pub fn annotate(&mut self) {
        let mut idx: Vec<usize> = (0..self.parts.len()).filter(|i| !self.parts[*i].is_power()).collect();
        idx.sort_by(|a, b| {
            let (pa, pb) = (self.parts[*a].at, self.parts[*b].at);
            ((pa[1] / 10.0).round() as i64, (pa[0] * 10.0) as i64).cmp(&((pb[1] / 10.0).round() as i64, (pb[0] * 10.0) as i64))
        });
        let mut count: BTreeMap<String, usize> = BTreeMap::new();
        for i in idx {
            let prefix: String = self.parts[i].refdes.chars().take_while(|c| c.is_alphabetic()).collect();
            let prefix = if prefix.is_empty() { "U".to_string() } else { prefix };
            let n = count.entry(prefix.clone()).or_insert(0);
            *n += 1;
            self.parts[i].refdes = format!("{prefix}{n}");
        }
    }

    pub fn next_ref(&self, prefix: &str) -> String {
        let used: BTreeSet<usize> = self.parts.iter().filter_map(|p| p.refdes.strip_prefix(prefix).and_then(|n| n.parse().ok())).collect();
        let mut n = 1;
        while used.contains(&n) {
            n += 1;
        }
        format!("{prefix}{n}")
    }

    // -------------------------------------------------------------------------------------- board

    /// The parts that go on the board (not power symbols, with a known footprint).
    pub fn board_parts(&self) -> Vec<usize> {
        (0..self.parts.len()).filter(|i| self.parts[*i].is_real() && self.fp(&self.parts[*i].footprint).is_some()).collect()
    }

    /// Bring the board up to the schematic: new parts are set out in a row beside the board.
    pub fn update_board(&mut self) -> usize {
        let mut added = 0;
        let mut x = 0.0;
        for i in self.board_parts() {
            if self.parts[i].pcb.is_none() {
                let Some(f) = self.fp(&self.parts[i].footprint) else { continue };
                x += f.half[0] + 1.0;
                self.parts[i].pcb = Some(([x, -f.half[1] - 4.0], 0.0, true));
                x += f.half[0] + 1.0;
                added += 1;
            }
        }
        added
    }

    /// The pads on the board: (part, pad, centre, size rotated into place, round, drill, top side, net).
    pub fn pads(&self, nl: &Netlist) -> Vec<BoardPad> {
        let mut out = Vec::new();
        for i in self.board_parts() {
            let part = &self.parts[i];
            let Some((at, angle, top)) = part.pcb else { continue };
            let Some(f) = self.fp(&part.footprint) else { continue };
            for pad in &f.pads {
                let mut off = pad.at;
                if !top {
                    off[0] = -off[0];
                }
                let r = rot_deg(off, angle);
                let quarter = ((angle / 90.0).round() as i64).rem_euclid(2) == 1;
                let size = if quarter { [pad.size[1], pad.size[0]] } else { pad.size };
                out.push(BoardPad {
                    part: i,
                    num: pad.num.clone(),
                    at: [at[0] + r[0], at[1] + r[1]],
                    size,
                    round: pad.round,
                    drill: pad.drill,
                    slot: pad.slot,
                    top,
                    net: nl.of_pin.get(&(i, pad.num.clone())).cloned().unwrap_or_default(),
                });
            }
        }
        out
    }

    /// A placed part's silkscreen on the board: its package's lines, or its courtyard when the
    /// footprint was read from a file.
    pub fn silk(&self, i: usize) -> Vec<(P, P)> {
        let Some(part) = self.parts.get(i) else { return Vec::new() };
        let (Some((at, angle, top)), Some(f)) = (part.pcb, self.fp(&part.footprint)) else { return Vec::new() };
        let h = f.half;
        let lines = if f.source.is_empty() {
            vec![[-h[0], -h[1], h[0], -h[1]], [h[0], -h[1], h[0], h[1]], [h[0], h[1], -h[0], h[1]], [-h[0], h[1], -h[0], -h[1]]]
        } else {
            f.silk
        };
        let place = |x: f64, y: f64| {
            let r = rot_deg([if top { x } else { -x }, y], angle);
            [at[0] + r[0], at[1] + r[1]]
        };
        lines.iter().map(|l| (place(l[0], l[1]), place(l[2], l[3]))).collect()
    }

    /// Which nets still need copper: for each net, the pad pairs of a spanning tree between the
    /// islands that tracks, vias and pours have not joined yet.
    pub fn ratsnest(&self, nl: &Netlist) -> Vec<(String, P, P)> {
        self.missing(nl, false)
    }

    /// The ratsnest; `cut` also finds pads that a pour cut apart by other copper leaves unjoined.
    fn missing(&self, nl: &Netlist, cut: bool) -> Vec<(String, P, P)> {
        let pads = self.pads(nl);
        let mut out = Vec::new();
        for net in nl.nets.keys() {
            let idx: Vec<usize> = (0..pads.len()).filter(|i| pads[*i].net == *net).collect();
            if idx.len() < 2 {
                continue;
            }
            let islands = self.islands(&pads, net, cut);
            // Prim's over islands with pad-to-pad distances.
            let mut in_tree: BTreeSet<usize> = BTreeSet::new();
            in_tree.insert(islands[&idx[0]]);
            let all: BTreeSet<usize> = idx.iter().map(|i| islands[i]).collect();
            while in_tree.len() < all.len() {
                let mut best: Option<(f64, usize, usize)> = None;
                for &a in &idx {
                    if !in_tree.contains(&islands[&a]) {
                        continue;
                    }
                    for &b in &idx {
                        if in_tree.contains(&islands[&b]) {
                            continue;
                        }
                        let dd = dist(pads[a].at, pads[b].at);
                        if best.is_none_or(|x| dd < x.0) {
                            best = Some((dd, a, b));
                        }
                    }
                }
                let Some((_, a, b)) = best else { break };
                in_tree.insert(islands[&b]);
                out.push((net.clone(), pads[a].at, pads[b].at));
            }
        }
        out
    }

    /// Design rule check: shorts and clearance between copper of different nets, copper off the board or
    /// too near its edge, track width, via and drill sizes, copper left disconnected, parts overlapping,
    /// pins without a pad, and nets left unrouted.
    pub fn drc(&self) -> Vec<(String, P)> {
        let nl = self.netlist();
        let pads = self.pads(&nl);
        let r = &self.rules;
        let mut out = Vec::new();
        for t in self.tracks.iter().filter(|t| t.width + 1e-9 < r.track) {
            out.push((format!("track on {} is {:.2} mm, under the {:.2} mm rule", t.net, t.width, r.track), t.a));
        }
        for v in &self.vias {
            if v.drill + 1e-9 < r.via_drill {
                out.push((format!("via drill {:.2} mm under the {:.2} mm rule", v.drill, r.via_drill), v.at));
            }
            if v.size + 1e-9 < r.via {
                out.push((format!("via {:.2} mm wide, under the {:.2} mm rule", v.size, r.via), v.at));
            }
        }
        self.check_copper(&pads, &mut out);
        out.extend(self.loose_ends(&nl, &pads));
        out.extend(self.pins_without_pads().into_iter().map(|t| (t, [0.0, 0.0])));
        // Courtyards that overlap on one side.
        let bp = self.board_parts();
        for (k, &i) in bp.iter().enumerate() {
            for &j in &bp[k + 1..] {
                let (Some((pa, aa, ta)), Some((pb, ab, tb))) = (self.parts[i].pcb, self.parts[j].pcb) else { continue };
                if ta != tb {
                    continue;
                }
                let (Some(fa), Some(fb)) = (self.fp(&self.parts[i].footprint), self.fp(&self.parts[j].footprint)) else { continue };
                let ha = rot_half(fa.half, aa);
                let hb = rot_half(fb.half, ab);
                if (pa[0] - pb[0]).abs() < ha[0] + hb[0] && (pa[1] - pb[1]).abs() < ha[1] + hb[1] {
                    out.push((format!("{} and {} overlap", self.parts[i].refdes, self.parts[j].refdes), pa));
                }
            }
        }
        let open = self.ratsnest(&nl);
        for (net, a, b) in self.missing(&nl, true) {
            let cut = !open.iter().any(|(n, _, _)| *n == net);
            out.push((
                if cut { format!("{net}: its pour is cut apart, so a pad is not joined") } else { format!("{net} is not fully routed") },
                if cut { b } else { a },
            ));
        }
        out
    }
}

#[derive(Clone, Debug, PartialEq)]
pub struct BoardPad {
    pub part: usize,
    pub num: String,
    pub at: P,
    pub size: P,
    pub round: bool,
    pub drill: f64,
    pub slot: f64,
    pub top: bool,
    pub net: String,
}

impl BoardPad {
    /// The two ends of the hole's centre line (the same point for a round hole).
    pub fn hole(&self) -> (P, P) {
        let d = if self.size[0] >= self.size[1] { [self.slot / 2.0, 0.0] } else { [0.0, self.slot / 2.0] };
        ([self.at[0] - d[0], self.at[1] - d[1]], [self.at[0] + d[0], self.at[1] + d[1]])
    }
}

pub fn rot_deg(p: P, deg: f64) -> P {
    let (s, c) = deg.to_radians().sin_cos();
    [p[0] * c - p[1] * s, p[0] * s + p[1] * c]
}

fn rot_half(h: P, deg: f64) -> P {
    if ((deg / 90.0).round() as i64).rem_euclid(2) == 1 { [h[1], h[0]] } else { h }
}

pub fn dist(a: P, b: P) -> f64 {
    ((a[0] - b[0]).powi(2) + (a[1] - b[1]).powi(2)).sqrt()
}

pub fn inside_pad(p: &BoardPad, q: P) -> bool {
    pad_gap(p, q) <= 1e-6
}

/// How far a point is from a pad's copper; zero or less inside.
pub fn pad_gap(p: &BoardPad, q: P) -> f64 {
    copper::Shape::pad(p).gap(&copper::Shape::disc(q, 0.0))
}

fn pt_seg(p: P, a: P, b: P) -> f64 {
    let (dx, dy) = (b[0] - a[0], b[1] - a[1]);
    let len2 = dx * dx + dy * dy;
    let t = if len2 < 1e-12 { 0.0 } else { (((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / len2).clamp(0.0, 1.0) };
    dist(p, [a[0] + t * dx, a[1] + t * dy])
}

fn seg_seg(a: P, b: P, c: P, d: P) -> f64 {
    let cross = |o: P, p: P, q: P| (p[0] - o[0]) * (q[1] - o[1]) - (p[1] - o[1]) * (q[0] - o[0]);
    let (d1, d2, d3, d4) = (cross(c, d, a), cross(c, d, b), cross(a, b, c), cross(a, b, d));
    if ((d1 > 0.0) != (d2 > 0.0)) && ((d3 > 0.0) != (d4 > 0.0)) && d1 != 0.0 && d2 != 0.0 && d3 != 0.0 && d4 != 0.0 {
        return 0.0;
    }
    pt_seg(a, c, d).min(pt_seg(b, c, d)).min(pt_seg(c, a, b)).min(pt_seg(d, a, b))
}

// ------------------------------------------------------------------------------------------ BOM

#[derive(Clone, Debug, PartialEq)]
pub struct BomLine {
    pub refs: Vec<String>,
    pub value: String,
    pub footprint: String,
    pub mpn: String,
    pub manufacturer: String,
    pub supplier_pn: String,
    pub price: f64,
    /// Where the ratings come from: a datasheet's link, or "typical: check datasheet".
    pub ratings: String,
}

impl Design {
    /// Parts grouped by value, footprint and part number.
    pub fn bom(&self) -> Vec<BomLine> {
        let mut map: BTreeMap<(String, String, String), BomLine> = BTreeMap::new();
        for p in self.parts.iter().filter(|p| p.is_real()) {
            let key = (p.value.clone(), p.footprint.clone(), p.mpn.clone());
            let line = map.entry(key).or_insert_with(|| BomLine {
                refs: Vec::new(),
                value: p.value.clone(),
                footprint: p.footprint.clone(),
                mpn: p.mpn.clone(),
                manufacturer: p.manufacturer.clone(),
                supplier_pn: p.supplier_pn.clone(),
                price: p.price,
                ratings: p.rating_source(),
            });
            line.refs.push(p.refdes.clone());
            if line.supplier_pn.is_empty() {
                line.supplier_pn = p.supplier_pn.clone();
            }
            if line.price == 0.0 {
                line.price = p.price;
            }
        }
        let mut v: Vec<BomLine> = map.into_values().collect();
        for l in &mut v {
            l.refs.sort_by_key(|a| natural(a));
        }
        v.sort_by(|a, b| natural(&a.refs[0]).cmp(&natural(&b.refs[0])));
        v
    }

    pub fn bom_csv(&self, boards: usize) -> String {
        let mut s = String::from("Designator,Quantity,Value,Footprint,Manufacturer,MPN,Supplier part,Unit price,Line total,Rating source\n");
        for l in self.bom() {
            let q = l.refs.len() * boards;
            let _ = writeln!(
                s,
                "\"{}\",{q},\"{}\",\"{}\",\"{}\",\"{}\",\"{}\",{:.4},{:.2},\"{}\"",
                l.refs.join(","),
                l.value,
                l.footprint,
                l.manufacturer,
                l.mpn,
                l.supplier_pn,
                l.price,
                l.price * q as f64,
                l.ratings
            );
        }
        s
    }

    /// JLCPCB's assembly BOM (Comment, Designator, Footprint, LCSC part), and last where the ratings come from.
    pub fn jlc_bom(&self) -> String {
        let mut s = String::from("Comment,Designator,Footprint,LCSC Part #,Rating source\n");
        for l in self.bom() {
            let _ = writeln!(
                s,
                "\"{}\",\"{}\",\"{}\",\"{}\",\"{}\"",
                if l.mpn.is_empty() { &l.value } else { &l.mpn },
                l.refs.join(","),
                l.footprint,
                l.supplier_pn,
                l.ratings
            );
        }
        s
    }

    /// Pick-and-place (centroid) file: the parts with surface-mount pads, not bare copper.
    pub fn cpl(&self) -> String {
        let mut s = String::from("Designator,Mid X,Mid Y,Layer,Rotation\n");
        for i in self.board_parts() {
            let p = &self.parts[i];
            if let Some((at, rot, top)) = p.pcb {
                let smd = self.fp(&p.footprint).is_some_and(|f| f.height > 0.0 && f.pads.iter().any(|x| x.drill == 0.0));
                if smd {
                    let _ =
                        writeln!(s, "{},{:.3}mm,{:.3}mm,{},{:.0}", p.refdes, at[0], at[1], if top { "Top" } else { "Bottom" }, rot.rem_euclid(360.0));
                }
            }
        }
        s
    }
}

fn natural(s: &str) -> (String, u64) {
    let p: String = s.chars().take_while(|c| !c.is_ascii_digit()).collect();
    let n: u64 = s[p.len()..].parse().unwrap_or(0);
    (p, n)
}

// ------------------------------------------------------------------------------------------ fabrication

struct Gerber {
    body: String,
    apertures: Vec<String>,
    index: HashMap<String, usize>,
    current: Option<usize>,
}

impl Gerber {
    fn new() -> Self {
        Gerber { body: String::new(), apertures: Vec::new(), index: HashMap::new(), current: None }
    }
    fn ap(&mut self, def: String) -> usize {
        if let Some(i) = self.index.get(&def) {
            return *i;
        }
        let i = self.apertures.len() + 10;
        self.apertures.push(format!("%ADD{i}{def}*%"));
        self.index.insert(def, i);
        i
    }
    fn select(&mut self, ap: usize) {
        if self.current != Some(ap) {
            let _ = writeln!(self.body, "D{ap}*");
            self.current = Some(ap);
        }
    }
    fn xy(p: P) -> String {
        format!("X{}Y{}", (p[0] * 1e6).round() as i64, (p[1] * 1e6).round() as i64)
    }
    fn circle(d: f64) -> String {
        format!("C,{d:.4}")
    }
    fn flash_pad(&mut self, at: P, size: P, round: bool, grow: f64) {
        let (w, h) = (size[0] + 2.0 * grow, size[1] + 2.0 * grow);
        let def = if round && (w - h).abs() < 1e-9 {
            Self::circle(w)
        } else if round {
            format!("O,{w:.4}X{h:.4}")
        } else {
            format!("R,{w:.4}X{h:.4}")
        };
        let ap = self.ap(def);
        self.select(ap);
        let _ = writeln!(self.body, "{}D03*", Self::xy(at));
    }
    fn draw(&mut self, a: P, b: P, width: f64) {
        let ap = self.ap(Self::circle(width));
        self.select(ap);
        let _ = writeln!(self.body, "{}D02*", Self::xy(a));
        let _ = writeln!(self.body, "{}D01*", Self::xy(b));
    }
    fn region(&mut self, pts: &[P]) {
        let _ = writeln!(self.body, "G36*");
        if let Some(first) = pts.first() {
            let _ = writeln!(self.body, "{}D02*", Self::xy(*first));
            for p in &pts[1..] {
                let _ = writeln!(self.body, "{}D01*", Self::xy(*p));
            }
            let _ = writeln!(self.body, "{}D01*", Self::xy(*first));
        }
        let _ = writeln!(self.body, "G37*");
    }
    fn polarity(&mut self, dark: bool) {
        let _ = writeln!(self.body, "%LP{}*%", if dark { "D" } else { "C" });
    }
    fn finish(self, function: &str) -> String {
        let mut s = String::new();
        let _ = writeln!(s, "%TF.GenerationSoftware,Mechatronics Studio,PCB,1.0*%");
        let _ = writeln!(s, "%TF.FileFunction,{function}*%");
        let _ = writeln!(s, "%FSLAX46Y46*%");
        let _ = writeln!(s, "%MOMM*%");
        let _ = writeln!(s, "G01*");
        for a in &self.apertures {
            let _ = writeln!(s, "{a}");
        }
        s.push_str(&self.body);
        s.push_str("M02*\n");
        s
    }
}

impl Board {
    /// The outline as a closed polygon (rounded corners as short chords).
    pub fn outline(&self) -> Vec<P> {
        let (w, h, r) = (self.width, self.height, self.corner.clamp(0.0, self.width.min(self.height) / 2.0));
        if r <= 1e-6 {
            return vec![[0.0, 0.0], [w, 0.0], [w, h], [0.0, h]];
        }
        let mut pts = Vec::new();
        for (cx, cy, start) in [(w - r, r, -90.0_f64), (w - r, h - r, 0.0), (r, h - r, 90.0), (r, r, 180.0)] {
            for k in 0..=8 {
                let a = (start + 90.0 * k as f64 / 8.0).to_radians();
                pts.push([cx + r * a.cos(), cy + r * a.sin()]);
            }
        }
        pts
    }
}

impl Design {
    /// Gerber and drill files: (file name, contents).
    pub fn fabrication(&self) -> Vec<(String, String)> {
        let nl = self.netlist();
        let pads = self.pads(&nl);
        let r = &self.rules;
        let outline = self.board.outline();
        let mut files = Vec::new();
        for (layer, side, name) in [(0u8, true, "F_Cu"), (1u8, false, "B_Cu")] {
            let mut g = Gerber::new();
            for (net, l) in self.board.pours.iter().filter(|(_, l)| *l == layer) {
                // The pour: the board inset by the edge rule, cut clear around other nets' copper.
                g.polarity(true);
                let inset = self.board.inset(self.pour_inset());
                g.region(&inset);
                g.polarity(false);
                for p in pads.iter().filter(|p| (p.drill > 0.0 || p.top == side) && p.net != *net) {
                    g.flash_pad(p.at, p.size, p.round, r.clearance);
                }
                for t in self.tracks.iter().filter(|t| t.layer == *l && t.net != *net) {
                    g.draw(t.a, t.b, t.width + 2.0 * r.clearance);
                }
                for v in self.vias.iter().filter(|v| v.net != *net) {
                    g.flash_pad(v.at, [v.size, v.size], true, r.clearance);
                }
                g.polarity(true);
            }
            for p in pads.iter().filter(|p| p.drill > 0.0 || p.top == side) {
                g.flash_pad(p.at, p.size, p.round, 0.0);
            }
            for t in self.tracks.iter().filter(|t| t.layer == layer) {
                g.draw(t.a, t.b, t.width);
            }
            for v in &self.vias {
                g.flash_pad(v.at, [v.size, v.size], true, 0.0);
            }
            files.push((format!("{}-{name}.gbr", self.name), g.finish(&format!("Copper,L{},{}", layer + 1, if side { "Top" } else { "Bot" }))));
            // Solder mask openings: pads grown by 0.05 mm (vias stay tented).
            let mut m = Gerber::new();
            for p in pads.iter().filter(|p| p.drill > 0.0 || p.top == side) {
                m.flash_pad(p.at, p.size, p.round, 0.05);
            }
            let mask = if side { "F_Mask" } else { "B_Mask" };
            files.push((
                format!("{}-{mask}.gbs", self.name).replace(".gbs", if side { ".gts" } else { ".gbs" }),
                m.finish(&format!("Soldermask,{}", if side { "Top" } else { "Bot" })),
            ));
            // Silkscreen: part outlines.
            let mut s = Gerber::new();
            for i in self.board_parts() {
                if self.parts[i].pcb.is_none_or(|(_, _, top)| top != side) {
                    continue;
                }
                for (a, b) in self.silk(i) {
                    s.draw(a, b, 0.15);
                }
            }
            let silk = if side { "F_Silkscreen.gto" } else { "B_Silkscreen.gbo" };
            files.push((format!("{}-{silk}", self.name), s.finish(&format!("Legend,{}", if side { "Top" } else { "Bot" }))));
        }
        let mut e = Gerber::new();
        for k in 0..outline.len() {
            e.draw(outline[k], outline[(k + 1) % outline.len()], 0.1);
        }
        files.push((format!("{}-Edge_Cuts.gm1", self.name), e.finish("Profile,NP")));
        // Excellon drill, plated holes and vias by size.
        let mut tools: BTreeMap<i64, Vec<(P, P)>> = BTreeMap::new();
        for p in pads.iter().filter(|p| p.drill > 0.0) {
            tools.entry((p.drill * 1000.0).round() as i64).or_default().push(p.hole());
        }
        for v in &self.vias {
            tools.entry((v.drill * 1000.0).round() as i64).or_default().push((v.at, v.at));
        }
        let mut d = String::from("M48\n; Mechatronics Studio drill file\nFMAT,2\nMETRIC\n");
        for (k, (size, _)) in tools.iter().enumerate() {
            let _ = writeln!(d, "T{}C{:.3}", k + 1, *size as f64 / 1000.0);
        }
        d.push_str("%\nG90\nG05\n");
        for (k, (_, pts)) in tools.iter().enumerate() {
            let _ = writeln!(d, "T{}", k + 1);
            for (p, q) in pts {
                if close(*p, *q) {
                    let _ = writeln!(d, "X{:.3}Y{:.3}", p[0], p[1]);
                } else {
                    let _ = writeln!(d, "X{:.3}Y{:.3}G85X{:.3}Y{:.3}", p[0], p[1], q[0], q[1]);
                }
            }
        }
        d.push_str("T0\nM30\n");
        files.push((format!("{}-PTH.drl", self.name), d));
        files
    }
}

// ------------------------------------------------------------------------------------------ SPICE

/// An op-amp's open-loop gain and input offset, in the simulator and in the SPICE netlist.
pub const AMP_GAIN: f64 = 1e5;
pub const AMP_OFFSET: f64 = 1e-5;

/// The pads of an op-amp package.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Amplifiers {
    /// The supply pads, positive and negative.
    pub high: String,
    pub low: String,
    /// The frequency where the gain has dropped to 1 (Hz).
    pub hertz: f64,
    /// Each amplifier's IN+, IN- and OUT.
    pub each: Vec<[String; 3]>,
}

impl Part {
    /// Its amplifiers, when it is an op-amp.
    pub fn amplifiers(&self) -> Option<Amplifiers> {
        let lib = self.library().filter(|l| self.kind == Kind::Ic && l.tags.split_whitespace().any(|t| t == "op-amp"))?;
        let table = self.pin_table();
        let pad = |name: &str| table.iter().find(|(_, n)| n == name).map(|(num, _)| num.clone());
        // From ratings such as "Dual, 3–30 V, 0.7 MHz".
        let megahertz = lib.rated.iter().find_map(|t| t.strip_suffix(" MHz")?.parse::<f64>().ok());
        let each = ["", "1", "2", "3", "4"]
            .iter()
            .filter_map(|k| Some([pad(&format!("IN{k}+"))?, pad(&format!("IN{k}-"))?, pad(&format!("OUT{k}"))?]))
            .collect();
        Some(Amplifiers {
            high: pad("V+").or_else(|| pad("VDD"))?,
            low: pad("V-").or_else(|| pad("VSS"))?,
            hertz: megahertz.unwrap_or(1.0) * 1e6,
            each,
        })
    }
}

impl Design {
    /// The schematic as a SPICE netlist (ngspice's dialect), with approximate models worked out from
    /// each part's headline ratings. Parts without a model are listed as comments, and so left out.
    pub fn spice(&self) -> String {
        let nl = self.netlist();
        let clean = |s: &str| s.chars().map(|c| if c.is_ascii_alphanumeric() { c } else { '_' }).collect::<String>();
        let at = |i: usize, num: String| match nl.of_pin.get(&(i, num.clone())) {
            Some(n) if is_ground(n) => "0".to_string(),
            Some(n) => {
                let sign = if n.starts_with('-') { "neg_" } else { "" };
                format!("{sign}{}", clean(n.trim_start_matches(['+', '-'])))
            }
            None => format!("open_{}_{}", clean(&self.parts[i].refdes), clean(&num)),
        };
        let node = |i: usize, name: &str, pad: &str| at(i, self.parts[i].slot(name, pad));
        let mut body = String::new();
        let mut models: BTreeMap<String, String> = BTreeMap::new();
        let mut left_out = Vec::new();
        for (i, p) in self.parts.iter().enumerate().filter(|(_, p)| !p.is_power()) {
            let named = |letter: char| if p.refdes.starts_with(letter) { clean(&p.refdes) } else { format!("{letter}{}", clean(&p.refdes)) };
            let ends = || format!("{} {}", node(i, "1", "1"), node(i, "2", "2"));
            let value = parse_value(&p.value).filter(|v| *v > 0.0);
            let spice = p.library().map_or("", |l| l.spice);
            let mut model = |text: String| {
                let name = format!("m_{}", clean(&format!("{} {}", p.lib, p.value)));
                models.insert(name.clone(), text);
                name
            };
            let line = match p.kind {
                Kind::Resistor | Kind::Thermistor => value.map(|v| format!("{} {} {v:e}", named('R'), ends())),
                Kind::Capacitor | Kind::Polarized => value.map(|v| format!("{} {} {v:e}", named('C'), ends())),
                Kind::Inductor => value.map(|v| format!("{} {} {v:e}", named('L'), ends())),
                Kind::Potentiometer => value.map(|v| {
                    let (a, w, b) = (node(i, "1", "1"), node(i, "W", "2"), node(i, "3", "3"));
                    let n = named('R');
                    let at = p.wiper();
                    let (low, high) = ((v * at).max(1e-3), (v * (1.0 - at)).max(1e-3));
                    format!("* {}: wiper at {:.0} %\n{n}_a {a} {w} {low:e}\n{n}_b {w} {b} {high:e}", p.refdes, at * 100.0)
                }),
                Kind::Fuse | Kind::Ferrite => Some(format!("* {}: as a small resistance\n{} {} 0.05", p.refdes, named('R'), ends())),
                Kind::Switch => {
                    let (word, ohms) = if p.thrown() { ("closed", "0.01") } else { ("open", "1e9") };
                    Some(format!("* {}: {word}\n{} {} {ohms}", p.refdes, named('R'), ends()))
                }
                Kind::SwitchSpdt => {
                    let (com, nc, no) = (node(i, "COM", "2"), node(i, "NC", "1"), node(i, "NO", "3"));
                    let (to, open, word) = if p.thrown() { (no, nc, "NO") } else { (nc, no, "NC") };
                    let n = named('R');
                    Some(format!("* {}: at {word}\n{n}_a {com} {to} 0.01\n{n}_b {com} {open} 1e9", p.refdes))
                }
                Kind::Source => parse_source(&p.value).map(|v| {
                    let wave = match (v.hertz, v.duty) {
                        (None, _) => format!("DC {}", v.size + v.offset),
                        (Some(f), None) => format!("DC {} SIN({} {} {f})", v.offset, v.offset, v.size),
                        (Some(f), Some(d)) => {
                            let (low, high, edge) = (v.offset, v.offset + v.size, 1e-3 / f);
                            format!("DC {low} PULSE({low} {high} 0 {edge:e} {edge:e} {:e} {:e})", (d / f - edge).max(edge), 1.0 / f)
                        }
                    };
                    let (plus, minus) = (node(i, "+", "1"), node(i, "-", "2"));
                    // In SPICE a current source's current runs through it from its first node to its second.
                    if v.current { format!("{} {minus} {plus} {wave}", named('I')) } else { format!("{} {plus} {minus} {wave}", named('V')) }
                }),
                Kind::Bridge if !spice.is_empty() => {
                    let (a, b, plus, minus) = (node(i, "AC1", "1"), node(i, "AC2", "2"), node(i, "+", "3"), node(i, "-", "4"));
                    let (n, m) = (named('D'), model(spice.into()));
                    Some(format!("{n}_1 {a} {plus} {m}\n{n}_2 {b} {plus} {m}\n{n}_3 {minus} {a} {m}\n{n}_4 {minus} {b} {m}"))
                }
                Kind::Diode | Kind::Led | Kind::Schottky if !spice.is_empty() => {
                    Some(format!("{} {} {} {}", named('D'), node(i, "A", "2"), node(i, "K", "1"), model(spice.into())))
                }
                Kind::Zener if !spice.is_empty() => value.map(|v| {
                    let text = format!("{} BV={v} IBV=5m)", spice.trim_end_matches(')'));
                    format!("{} {} {} {}", named('D'), node(i, "A", "2"), node(i, "K", "1"), model(text))
                }),
                Kind::Npn | Kind::Pnp if !spice.is_empty() => {
                    Some(format!("{} {} {} {} {}", named('Q'), node(i, "C", "3"), node(i, "B", "1"), node(i, "E", "2"), model(spice.into())))
                }
                Kind::Nmos | Kind::Pmos if !spice.is_empty() => {
                    let s = node(i, "S", "2");
                    Some(format!("{} {} {} {s} {s} {} L=1u W=1u", named('M'), node(i, "D", "3"), node(i, "G", "1"), model(spice.into())))
                }
                Kind::Njf | Kind::Pjf if !spice.is_empty() => {
                    Some(format!("{} {} {} {} {}", named('J'), node(i, "D", "3"), node(i, "G", "1"), node(i, "S", "2"), model(spice.into())))
                }
                Kind::Ic => p.amplifiers().map(|a| {
                    // As the simulator has it: gain and one pole, an output that stops at its supplies and
                    // draws its current from them. X is the output before the supplies stop it.
                    let (high, low, n) = (at(i, a.high), at(i, a.low), clean(&p.refdes));
                    let mut t = format!("* {}: op-amp, gain {AMP_GAIN:e}, {} MHz", p.refdes, a.hertz / 1e6);
                    let used = a.each.into_iter().enumerate().filter(|(_, [_, _, out])| nl.of_pin.contains_key(&(i, out.clone())));
                    for (k, [plus, minus, out]) in used {
                        let (plus, minus, out, x) = (at(i, plus), at(i, minus), at(i, out), format!("{n}_{}_x", k + 1));
                        let rate = std::f64::consts::TAU * a.hertz / AMP_GAIN * 1e-6;
                        let stop = format!("1e3*(max(V({x})-V({high}),0)+min(V({x})-V({low}),0))").replace("V(0)", "0");
                        let input = format!("V({plus})-V({minus})").replace("V(0)", "0");
                        let _ = write!(
                            t,
                            "\nB{x}i 0 {x} I={rate:e}*({AMP_GAIN:e}*({input}+{AMP_OFFSET:e})-V({x}))-{stop}\nC{x} {x} 0 1u\nB{x}o {x}o 0 V=V({x})\nV{x} {x}o {out} 0\n\
                             B{x}h {high} 0 I=max(I(V{x}),0)\nB{x}l 0 {low} I=max(-I(V{x}),0)"
                        );
                    }
                    t
                }),
                _ => None,
            };
            match line {
                Some(l) => {
                    let _ = writeln!(body, "{l}");
                }
                None => left_out.push(format!("{} ({})", p.refdes, p.value)),
            }
        }
        let mut s =
            format!("{} - from Mechatronics Studio\n* Approximate models from headline ratings: not the makers' models.\n", clean(&self.name));
        let rails: BTreeSet<&str> = self.parts.iter().filter(|p| p.kind == Kind::Power).map(|p| p.value.as_str()).collect();
        for r in rails {
            let sign = if r.starts_with('-') { "neg_" } else { "" };
            let n = format!("{sign}{}", clean(r.trim_start_matches(['+', '-'])));
            match self.sim.rail(r) {
                Some(v) => {
                    let _ = writeln!(s, "V_{n} {n} 0 DC {v}");
                }
                None => {
                    let _ = writeln!(s, "* {r}: give it a voltage, for example  V_{n} {n} 0 DC 5");
                }
            }
        }
        s.push_str(&body);
        for (name, text) in models {
            let _ = writeln!(s, ".model {name} {text}");
        }
        for l in left_out {
            let _ = writeln!(s, "* left out, no model: {l}");
        }
        // While the diodes of a rectifier are off, nothing holds a source with no end at ground, and
        // ngspice gives up; the simulator has this leak at every net.
        let floats = |i: usize| ["+", "-"].iter().zip(["1", "2"]).all(|(name, pad)| node(i, name, pad) != "0");
        if self.parts.iter().enumerate().any(|(i, p)| p.kind == Kind::Source && floats(i)) {
            s.push_str("* A leak from every net to ground, for the source that floats (an ngspice option)\n.options rshunt=1e12\n");
        }
        // The run the simulator is set to; "uic": nothing is charged at 0 s.
        let fastest = self.parts.iter().filter(|p| p.kind == Kind::Source).filter_map(|p| parse_source(&p.value)?.hertz).fold(0.0, f64::max);
        let stop = self.sim.seconds;
        let step = if fastest > 0.0 { (stop / 1000.0).min(0.01 / fastest) } else { stop / 1000.0 };
        let _ = writeln!(s, ".op\n.tran {step:e} {stop:e} 0 {step:e}{}\n.end", if self.sim.from_nothing { " uic" } else { "" });
        s
    }
}

// ------------------------------------------------------------------------------------------ KiCad footprints

/// Read the pads of a KiCad footprint (.kicad_mod): pad number, kind, shape, position, size, drill.
pub fn read_kicad_mod(name: &str, text: &str) -> Option<Footprint> {
    let mut pads = Vec::new();
    let (mut lo, mut hi) = ([f64::MAX; 2], [f64::MIN; 2]);
    let mut rest = text;
    while let Some(i) = rest.find("(pad ") {
        rest = &rest[i + 5..];
        let end = matching_paren(rest)?;
        let body = &rest[..end];
        let mut words = body.split_whitespace();
        let num = words.next()?.trim_matches('"').to_string();
        let kind = words.next()?;
        let shape = words.next()?;
        let nums = |key: &str| -> Option<Vec<f64>> {
            let k = body.find(&format!("({key} "))?;
            let s = &body[k + key.len() + 2..];
            let e = s.find(')')?;
            Some(s[..e].split_whitespace().filter_map(|x| x.parse::<f64>().ok()).collect())
        };
        let at = nums("at")?;
        let mut size = nums("size")?;
        if at.len() > 2 && ((at[2] / 90.0).round() as i64).rem_euclid(2) == 1 {
            size.swap(0, 1);
        }
        let drill = if kind == "thru_hole" { nums("drill").and_then(|d| d.first().copied()).unwrap_or(0.0) } else { 0.0 };
        if kind == "np_thru_hole" || num.is_empty() {
            continue;
        }
        let pad = Pad {
            num,
            // KiCad's y runs down; the board's runs up.
            at: [at[0], -at[1]],
            size: [size[0], *size.get(1).unwrap_or(&size[0])],
            round: shape == "circle" || shape == "oval",
            drill,
            slot: 0.0,
        };
        for k in 0..2 {
            lo[k] = lo[k].min(pad.at[k] - pad.size[k] / 2.0);
            hi[k] = hi[k].max(pad.at[k] + pad.size[k] / 2.0);
        }
        pads.push(pad);
    }
    if pads.is_empty() {
        return None;
    }
    let half = [(hi[0] - lo[0]) / 2.0 + 0.5, (hi[1] - lo[1]) / 2.0 + 0.5];
    Some(Footprint { name: name.into(), pads, half, height: 2.0, silk: Vec::new(), source: String::new() })
}

fn matching_paren(s: &str) -> Option<usize> {
    let mut depth = 1;
    for (i, c) in s.char_indices() {
        match c {
            '(' => depth += 1,
            ')' => {
                depth -= 1;
                if depth == 0 {
                    return Some(i);
                }
            }
            _ => {}
        }
    }
    None
}

#[cfg(test)]
mod tests {
    use super::*;

    fn part(lib: &str, refdes: &str, at: P) -> Part {
        Part::from_lib(lib_part(lib).unwrap(), 0, refdes.into(), at, 0)
    }

    fn packed(lib: &str, footprint: &str, refdes: &str, at: P) -> Part {
        let l = lib_part(lib).unwrap();
        let o = l.options.iter().position(|o| o.footprint == footprint).unwrap();
        Part::from_lib(l, o, refdes.into(), at, 0)
    }

    /// A divider: +5V — R1 — mid — R2 — GND, mid labelled OUT and taken to J1 pin 1.
    fn divider() -> Design {
        let mut d = Design { name: "t".into(), ..Default::default() };
        d.parts.push(part("Resistor", "R1", [0.0, 0.0]));
        d.parts.push(part("Resistor", "R2", [20.32, 0.0]));
        d.parts.push(part("+5V", "#PWR1", [-5.08, -5.08]));
        d.parts.push(part("GND", "#PWR2", [25.4, 5.08]));
        d.parts.push(packed("Pin header, 1 row", "Header 1x2 2.54", "J1", [12.7, 10.16]));
        // R1 pin2 (5.08,0) to R2 pin1 (15.24,0)
        d.wires.push(Wire { a: [5.08, 0.0], b: [15.24, 0.0] });
        // +5V to R1 pin1
        d.wires.push(Wire { a: [-5.08, -5.08], b: [-5.08, 0.0] });
        // R2 pin2 to GND
        d.wires.push(Wire { a: [25.4, 0.0], b: [25.4, 5.08] });
        // a T from the middle down to a label, and J1 pin 1 (7.62, 10.16) with the same label
        d.wires.push(Wire { a: [10.16, 0.0], b: [10.16, 5.08] });
        d.labels.push(Label { name: "OUT".into(), at: [10.16, 5.08] });
        d.labels.push(Label { name: "OUT".into(), at: [7.62, 10.16] });
        d
    }

    #[test]
    fn netlist_of_a_divider() {
        let d = divider();
        let nl = d.netlist();
        assert_eq!(nl.nets["+5V"], vec![(0, "1".to_string())]);
        assert_eq!(nl.nets["GND"], vec![(1, "2".to_string())]);
        let mut out = nl.nets["OUT"].clone();
        out.sort();
        assert_eq!(out, vec![(0, "2".to_string()), (1, "1".to_string()), (4, "1".to_string())]);
        // J1 pin 2 is open.
        assert_eq!(nl.unconnected, vec![(4, "2".to_string())]);
        let erc = d.erc();
        assert!(erc.iter().any(|e| e.contains("J1 pin 2")), "{erc:?}");
    }

    #[test]
    fn board_routing_and_checks() {
        let mut d = divider();
        assert_eq!(d.update_board(), 3);
        d.parts[0].pcb = Some(([10.0, 10.0], 0.0, true));
        d.parts[1].pcb = Some(([20.0, 10.0], 0.0, true));
        d.parts[4].pcb = Some(([30.0, 20.0], 0.0, true));
        let nl = d.netlist();
        let rats = d.ratsnest(&nl);
        assert_eq!(rats.iter().filter(|r| r.0 == "OUT").count(), 2);
        // R1 pad 2 (10.8, 10) to R2 pad 1 (19.2, 10).
        d.tracks.push(Track { a: [10.8, 10.0], b: [19.2, 10.0], width: 0.25, layer: 0, net: "OUT".into() });
        assert_eq!(d.ratsnest(&nl).iter().filter(|r| r.0 == "OUT").count(), 1);
        // J1 pad 1 is through-hole at (30, 21.27): a via-less bottom track reaches it.
        d.tracks.push(Track { a: [19.2, 10.0], b: [30.0, 21.27], width: 0.25, layer: 1, net: "OUT".into() });
        assert_eq!(d.ratsnest(&nl).iter().filter(|r| r.0 == "OUT").count(), 1, "bottom track does not reach the top pad of R2");
        d.vias.push(Via { at: [19.2, 10.0], size: 0.6, drill: 0.3, net: "OUT".into() });
        assert_eq!(d.ratsnest(&nl).iter().filter(|r| r.0 == "OUT").count(), 0);
        // A track of another net through R1 is a clearance error.
        d.tracks.push(Track { a: [9.0, 9.0], b: [11.0, 11.0], width: 0.25, layer: 0, net: "X".into() });
        let drc = d.drc();
        assert!(drc.iter().any(|(m, _)| m.starts_with("short: R1 pad") && m.contains("(+5V and X)")), "{drc:?}");
    }

    #[test]
    fn bom_and_fab() {
        let mut d = divider();
        d.update_board();
        d.board.pours.push(("GND".into(), 1));
        let bom = d.bom();
        assert_eq!(bom[0].refs, vec!["J1".to_string()]);
        assert_eq!(bom[1].refs, vec!["R1".to_string(), "R2".to_string()]);
        let files = d.fabrication();
        assert_eq!(files.len(), 8);
        let f_cu = &files[0].1;
        assert!(f_cu.starts_with("%TF.GenerationSoftware"));
        assert!(f_cu.trim_end().ends_with("M02*"));
        let b_cu = &files.iter().find(|f| f.0.ends_with("B_Cu.gbr")).unwrap().1;
        assert!(b_cu.contains("%LPC*%") && b_cu.contains("G36*"));
        let drl = &files.last().unwrap().1;
        assert!(drl.contains("T1C1.000") && drl.contains("M30"));
        assert!(d.cpl().contains("R1,"));
    }

    #[test]
    fn kicad_footprint() {
        let text = r#"(footprint "R_0603" (layer "F.Cu")
            (pad "1" smd roundrect (at -0.825 0) (size 0.8 0.95) (layers "F.Cu" "F.Paste" "F.Mask"))
            (pad "2" smd roundrect (at 0.825 0) (size 0.8 0.95) (layers "F.Cu" "F.Paste" "F.Mask"))
            (pad "" np_thru_hole circle (at 0 2) (size 1 1) (drill 1)))"#;
        let f = read_kicad_mod("R_0603", text).unwrap();
        assert_eq!(f.pads.len(), 2);
        assert_eq!(f.pads[1].at, [0.825, -0.0]);
    }

    #[test]
    fn footprints_are_sane() {
        for n in footprint_names() {
            let f = footprint(&n).unwrap();
            assert!(!f.pads.is_empty(), "{n}");
        }
        let q = footprint("TQFP-32").unwrap();
        assert_eq!(q.pads.len(), 32);
        assert_eq!(footprint("QFN-32 5x5").unwrap().pads.len(), 33);
        assert!(PACKAGES.windows(2).all(|w| w[0].name < w[1].name), "sorted, so that a name is found");
        let names = footprint_names();
        let at = |n: &str| names.iter().position(|x| x == n).unwrap();
        assert!(at("Header 1x2 2.54") < at("Header 1x10 2.54"));
    }

    #[test]
    fn every_library_symbol_reaches_its_pads() {
        for l in LIBRARY {
            for (k, o) in l.options.iter().enumerate() {
                let p = Part::from_lib(l, k, "X1".into(), [0.0, 0.0], 0);
                let fp = footprint(o.footprint).unwrap_or_else(|| panic!("{}: no footprint {}", l.name, o.footprint));
                let pads: BTreeSet<&str> = fp.pads.iter().map(|q| q.num.as_str()).collect();
                let pins = p.sch_pins();
                let nums: BTreeSet<&str> = pins.iter().map(|(n, _, _)| n.as_str()).collect();
                assert_eq!(nums.len(), pins.len(), "{} {}: two symbol pins on one pad", l.name, o.footprint);
                assert!(nums.is_subset(&pads), "{} {}: {nums:?} not in {pads:?}", l.name, o.footprint);
                if matches!(l.kind, Kind::Ic | Kind::Connector) {
                    assert_eq!(nums, pads, "{} {}", l.name, o.footprint);
                }
                let spots: BTreeSet<(i64, i64)> = pins.iter().map(|(_, at, _)| ((at[0] * 100.0) as i64, (at[1] * 100.0) as i64)).collect();
                assert_eq!(spots.len(), pins.len(), "{}: pins on top of each other", l.name);
            }
        }
        // The same part number, two packages, two pin orders.
        let base = |fp: &str| packed("2N3904", fp, "Q1", [0.0, 0.0]).sch_pins()[0].0.clone();
        assert_eq!((base("SOT-23"), base("TO-92")), ("1".to_string(), "2".to_string()));
    }

    #[test]
    fn changing_the_package_keeps_the_part_right() {
        let mut q = part("BC547B", "Q1", [0.0, 0.0]);
        assert_eq!(q.mpn, "BC847B");
        q.set_footprint("TO-92");
        assert_eq!((q.mpn.as_str(), q.name_of("1").as_str()), ("BC547B", "C"));
        q.mpn = "BC547BTA".into();
        q.set_footprint("SOT-23");
        assert_eq!((q.mpn.as_str(), q.name_of("1").as_str()), ("BC547BTA", "B"), "an edited part number stays");
        // A part saved before the library had names keeps its pins.
        let mut old = part("AMS1117-3.3", "U1", [0.0, 0.0]);
        old.lib.clear();
        old.pins = ["GND", "OUT", "IN", "OUT"].map(String::from).to_vec();
        assert_eq!(old.sch_pins().iter().map(|p| p.0.as_str()).collect::<Vec<_>>(), ["3", "2", "1"]);
        let mut led = part("LED, green", "D1", [0.0, 0.0]);
        led.pins.clear();
        assert_eq!(led.sch_pins()[0].0, "2", "the anode is pad 2");
    }

    #[test]
    fn pads_that_share_a_pin_share_its_net() {
        let mut d = Design { name: "t".into(), ..Default::default() };
        d.parts.push(part("AMS1117-3.3", "U1", [0.0, 0.0]));
        d.parts.push(part("Push button", "SW1", [50.8, 0.0]));
        d.labels.push(Label { name: "3V3".into(), at: [7.62, 0.0] });
        d.labels.push(Label { name: "3V3".into(), at: [45.72, 0.0] });
        d.update_board();
        d.parts[0].pcb = Some(([15.0, 20.0], 0.0, true));
        d.parts[1].pcb = Some(([35.0, 20.0], 0.0, true));
        let nl = d.netlist();
        assert_eq!(nl.of_pin.get(&(0, "4".to_string())), Some(&"3V3".to_string()), "the tab is on OUT");
        assert_eq!(d.pads(&nl).iter().filter(|p| p.net == "3V3").count(), 4);
        // The button's two legs of one contact are the ones 6.5 mm apart.
        let ys: Vec<f64> = footprint("Tactile 6x6 THT").unwrap().pads.iter().filter(|p| p.num == "1").map(|p| p.at[1]).collect();
        assert_eq!(ys, vec![2.25, 2.25]);
    }

    #[test]
    fn a_board_with_every_package_checks_and_exports() {
        // Each package on its own board: no clearance fault inside a part, and files that hold its pads.
        for k in PACKAGES {
            let mut p = part("Test point", "X1", [0.0, 0.0]);
            p.kind = Kind::Ic;
            p.lib.clear();
            p.pins.clear();
            p.footprint = k.name.into();
            p.pcb = Some(([60.0, 60.0], 90.0, true));
            let mut d = Design { name: "t".into(), parts: vec![p], ..Default::default() };
            d.board.width = 120.0;
            d.board.height = 120.0;
            assert!(d.drc().is_empty(), "{}: {:?}", k.name, d.drc());
            let files = d.fabrication();
            assert_eq!(files.len(), 8);
            assert_eq!(files[0].1.matches("D03*").count(), k.pads.len(), "{}", k.name);
            let holes = files[7].1.lines().filter(|l| l.starts_with('X')).count();
            assert_eq!(holes, k.pads.iter().filter(|p| p.6 > 0.0).count(), "{}", k.name);
            let smd = k.pads.iter().any(|p| p.6 == 0.0) && k.height > 0.0;
            assert_eq!(d.cpl().contains("X1,"), smd, "{}", k.name);
        }
        // The jack's slots are routed, turned with the part.
        let mut j = part("DC jack", "J1", [0.0, 0.0]);
        j.pcb = Some(([30.0, 20.0], 0.0, true));
        let d = Design { name: "t".into(), parts: vec![j], ..Default::default() };
        let drl = &d.fabrication()[7].1;
        assert_eq!(drl.matches("G85").count(), 3, "{drl}");
    }

    #[test]
    fn silkscreen_follows_the_part() {
        let mut d = Design { name: "t".into(), parts: vec![part("1N4007", "D1", [0.0, 0.0])], ..Default::default() };
        // Lines wholly left and right of the part's middle.
        let sides = |d: &Design| {
            let mid = d.silk(0).iter().map(|(a, b)| (a[0] + b[0]) / 2.0).collect::<Vec<_>>();
            (mid.iter().filter(|x| **x < 29.9).count(), mid.iter().filter(|x| **x > 30.1).count())
        };
        d.parts[0].pcb = Some(([30.0, 20.0], 0.0, true));
        assert_eq!(sides(&d), (2, 1), "the end and the cathode band on the left");
        d.parts[0].pcb = Some(([30.0, 20.0], 0.0, false));
        assert_eq!(sides(&d), (1, 2), "mirrored on the bottom");
    }

    #[test]
    fn values_and_series() {
        for (t, v) in [
            ("4k7", 4700.0),
            ("0R1", 0.1),
            ("100n", 100e-9),
            ("100u 16V", 100e-6),
            ("5V1", 5.1),
            ("1M", 1e6),
            ("10", 10.0),
            ("2.2k", 2200.0),
            ("600R@100MHz", 600.0),
            ("+3V3", 3.3),
            ("-12V", -12.0),
            ("10k B3950", 10e3),
        ] {
            let got = parse_value(t).unwrap();
            assert!((got - v).abs() < v.abs() * 1e-9, "{t}: {got}");
        }
        assert_eq!(parse_value("VBAT"), None);
        assert_eq!(parse_value(""), None);
        assert_eq!(write_value(nearest(Series::E12, 5000.0)), "4.7k");
        assert_eq!(write_value(nearest(Series::E24, 5000.0)), "5.1k");
        assert_eq!(write_value(nearest(Series::E96, 5000.0)), "4.99k");
        assert_eq!(write_value(nearest(Series::E12, 9.7e-9)), "10n");
        assert_eq!(write_value(100e-9), "100n");
        assert_eq!(write_value(4.7e-12), "4.7p");
        assert_eq!(nearest(Series::E24, 0.0), 0.0);
    }

    #[test]
    fn search_finds_parts_packages_and_numbers() {
        let find =
            |q: &str| LIBRARY.iter().filter_map(|l| l.matches(q).map(|o| (l.name, l.options.get(o).map_or("", |o| o.footprint)))).collect::<Vec<_>>();
        assert!(find("resistor 0805").contains(&("Resistor", "0805")));
        assert!(find("header 1x4").contains(&("Pin header, 1 row", "Header 1x4 2.54")), "not 1x40");
        assert!(find("mmbt3904").contains(&("2N3904", "SOT-23")));
        assert!(find("b4b-xh").contains(&("JST XH", "JST XH 1x4")));
        assert!(find("esp32").len() >= 2);
        assert!(find("no such thing").is_empty());
    }

    #[test]
    fn source_values() {
        let v = |t: &str| parse_source(t).unwrap_or_else(|| panic!("{t}"));
        let dc = SourceValue { current: false, size: 5.0, offset: 0.0, hertz: None, duty: None };
        assert_eq!(v("5V"), dc);
        assert_eq!(v("+5 V"), dc);
        assert_eq!(v("10mA"), SourceValue { current: true, size: 0.01, ..dc });
        assert_eq!(v("12V 50Hz"), SourceValue { size: 12.0, hertz: Some(50.0), ..dc });
        assert!((v("230 Vrms 50 Hz").size - 325.27).abs() < 0.01 && !v("230Vrms 50Hz").current);
        assert_eq!(v("5V 1kHz 25%"), SourceValue { hertz: Some(1e3), duty: Some(0.25), ..dc });
        assert_eq!(v("1V 1kHz +2.5V"), SourceValue { size: 1.0, offset: 2.5, hertz: Some(1e3), ..dc });
        for bad in ["", "V", "50Hz", "5V 50%", "5V 0Hz", "5V 1kHz 120%", "5V 1V 2V", "5V 1Hz 2Hz", "five"] {
            assert_eq!(parse_source(bad), None, "{bad}");
        }
    }

    #[test]
    fn sources_are_drawn_but_never_built() {
        let mut d = divider();
        d.parts.push(part("Voltage source", "V1", [50.8, 50.8]));
        let v = d.parts.len() - 1;
        assert!(!d.board_parts().contains(&v));
        assert!(!d.bom().iter().any(|l| l.refs.contains(&"V1".to_string())));
        assert!(!d.erc().iter().any(|e| e.contains("V1: no footprint")));
        d.labels.push(Label { name: "OUT".into(), at: [50.8, 45.72] });
        d.labels.push(Label { name: "GND".into(), at: [50.8, 55.88] });
        d.parts[v].value = "12V 50Hz".into();
        assert!(d.spice().contains("V1 OUT 0 DC 0 SIN(0 12 50)"), "{}", d.spice());
    }

    #[cfg(not(standalone))]
    #[test]
    fn a_design_saved_before_the_simulation_opens() {
        let mut v = serde_json::to_value(divider()).unwrap();
        v.as_object_mut().unwrap().remove("sim");
        for p in v["parts"].as_array_mut().unwrap() {
            p.as_object_mut().unwrap().remove("setting");
        }
        assert_eq!(serde_json::from_value::<Design>(v).unwrap(), divider());
    }

    #[test]
    fn spice_netlist() {
        let mut d = divider();
        d.parts[0].value = "1M".into();
        d.parts.push(part("2N3904", "Q1", [50.8, 50.8]));
        d.parts.push(part("NE555", "U1", [101.6, 101.6]));
        d.labels.push(Label { name: "OUT".into(), at: [45.72, 50.8] });
        let s = d.spice();
        assert!(s.contains("V_5V 5V 0 DC 5"), "{s}");
        assert!(s.contains("R1 5V OUT 1e6"), "M is mega here, milli in SPICE: {s}");
        assert!(s.contains("R2 OUT 0 1e4"), "{s}");
        assert!(s.contains("Q1 open_Q1_3 OUT open_Q1_2 m_2N3904_2N3904"), "{s}");
        assert!(s.contains(".model m_2N3904_2N3904 NPN("), "{s}");
        assert!(s.contains("* left out, no model: U1 (NE555)"), "{s}");
    }
}
