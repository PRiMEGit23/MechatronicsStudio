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
}

fn chip(name: &str, pitch: f64, pad: P, half: P, height: f64) -> Footprint {
    Footprint {
        name: name.into(),
        pads: vec![
            Pad { num: "1".into(), at: [-pitch / 2.0, 0.0], size: pad, round: false, drill: 0.0 },
            Pad { num: "2".into(), at: [pitch / 2.0, 0.0], size: pad, round: false, drill: 0.0 },
        ],
        half,
        height,
    }
}

fn dual_row(name: &str, n: usize, pitch: f64, row_x: f64, pad: P, drill: f64, half: P, height: f64) -> Footprint {
    let per = n / 2;
    let top = (per as f64 - 1.0) * pitch / 2.0;
    let mut pads = Vec::new();
    for i in 0..per {
        pads.push(Pad { num: format!("{}", i + 1), at: [-row_x, top - i as f64 * pitch], size: pad, round: drill > 0.0 && i > 0, drill });
    }
    for i in 0..per {
        pads.push(Pad { num: format!("{}", per + i + 1), at: [row_x, -top + i as f64 * pitch], size: pad, round: drill > 0.0, drill });
    }
    Footprint { name: name.into(), pads, half, height }
}

fn quad(name: &str, n: usize, pitch: f64, row: f64, pad: P, exposed: f64, half: P, height: f64) -> Footprint {
    let per = n / 4;
    let first = (per as f64 - 1.0) * pitch / 2.0;
    let mut pads = Vec::new();
    for side in 0..4 {
        for i in 0..per {
            let t = first - i as f64 * pitch;
            let (at, size) = match side {
                0 => ([-row, t], pad),
                1 => ([-t, -row], [pad[1], pad[0]]),
                2 => ([row, -t], pad),
                _ => ([t, row], [pad[1], pad[0]]),
            };
            pads.push(Pad { num: format!("{}", side * per + i + 1), at, size, round: false, drill: 0.0 });
        }
    }
    if exposed > 0.0 {
        pads.push(Pad { num: format!("{}", n + 1), at: [0.0, 0.0], size: [exposed, exposed], round: false, drill: 0.0 });
    }
    Footprint { name: name.into(), pads, half, height }
}

fn single_row(name: &str, n: usize, pitch: f64, pad: f64, drill: f64, height: f64) -> Footprint {
    let first = (n as f64 - 1.0) * pitch / 2.0;
    let pads =
        (0..n).map(|i| Pad { num: format!("{}", i + 1), at: [0.0, first - i as f64 * pitch], size: [pad, pad], round: i > 0, drill }).collect();
    Footprint { name: name.into(), pads, half: [pitch / 2.0 + 0.2, first + pitch / 2.0 + 0.2], height }
}

/// The built-in footprints, by name.
pub fn footprint(name: &str) -> Option<Footprint> {
    let f = match name {
        "0402" => chip(name, 1.0, [0.6, 0.6], [1.0, 0.5], 0.35),
        "0603" => chip(name, 1.6, [0.9, 0.95], [1.5, 0.75], 0.45),
        "0805" => chip(name, 1.9, [1.0, 1.45], [1.75, 1.0], 0.6),
        "1206" => chip(name, 2.9, [1.15, 1.8], [2.3, 1.2], 0.7),
        "SOD-123" => chip(name, 3.3, [0.9, 1.2], [2.35, 0.95], 1.2),
        "SMA" => chip(name, 4.0, [1.5, 2.0], [3.2, 1.6], 2.3),
        "Electrolytic 6.3x5.4" => chip(name, 4.9, [2.2, 1.6], [3.6, 3.4], 5.4),
        "Inductor 1210" => chip(name, 3.0, [1.4, 2.6], [2.4, 1.6], 2.0),
        "Crystal 3225" => Footprint {
            name: name.into(),
            pads: vec![
                Pad { num: "1".into(), at: [-1.1, -0.8], size: [1.4, 1.15], round: false, drill: 0.0 },
                Pad { num: "2".into(), at: [1.1, -0.8], size: [1.4, 1.15], round: false, drill: 0.0 },
                Pad { num: "3".into(), at: [1.1, 0.8], size: [1.4, 1.15], round: false, drill: 0.0 },
                Pad { num: "4".into(), at: [-1.1, 0.8], size: [1.4, 1.15], round: false, drill: 0.0 },
            ],
            half: [2.1, 1.7],
            height: 0.8,
        },
        "SOT-23" => Footprint {
            name: name.into(),
            pads: vec![
                Pad { num: "1".into(), at: [-0.95, -1.1], size: [0.6, 1.0], round: false, drill: 0.0 },
                Pad { num: "2".into(), at: [0.95, -1.1], size: [0.6, 1.0], round: false, drill: 0.0 },
                Pad { num: "3".into(), at: [0.0, 1.1], size: [0.6, 1.0], round: false, drill: 0.0 },
            ],
            half: [1.7, 1.75],
            height: 1.1,
        },
        "SOT-223" => Footprint {
            name: name.into(),
            pads: vec![
                Pad { num: "1".into(), at: [-2.3, -3.15], size: [1.2, 2.0], round: false, drill: 0.0 },
                Pad { num: "2".into(), at: [0.0, -3.15], size: [1.2, 2.0], round: false, drill: 0.0 },
                Pad { num: "3".into(), at: [2.3, -3.15], size: [1.2, 2.0], round: false, drill: 0.0 },
                Pad { num: "4".into(), at: [0.0, 3.15], size: [3.6, 2.0], round: false, drill: 0.0 },
            ],
            half: [3.6, 4.5],
            height: 1.8,
        },
        "SOIC-8" => dual_row(name, 8, 1.27, 2.7, [1.55, 0.6], 0.0, [3.7, 2.7], 1.75),
        "SOIC-14" => dual_row(name, 14, 1.27, 2.7, [1.55, 0.6], 0.0, [3.7, 4.6], 1.75),
        "SOIC-16" => dual_row(name, 16, 1.27, 2.7, [1.55, 0.6], 0.0, [3.7, 5.2], 1.75),
        "DIP-8" => dual_row(name, 8, 2.54, 3.81, [1.6, 1.6], 0.8, [4.9, 5.3], 4.5),
        "DIP-14" => dual_row(name, 14, 2.54, 3.81, [1.6, 1.6], 0.8, [4.9, 9.1], 4.5),
        "TQFP-32" => quad(name, 32, 0.8, 4.25, [1.5, 0.55], 0.0, [5.3, 5.3], 1.2),
        "QFN-32 5x5" => quad(name, 32, 0.5, 2.45, [0.8, 0.3], 3.45, [3.0, 3.0], 0.9),
        "Tactile 6x6 THT" => Footprint {
            name: name.into(),
            pads: vec![
                Pad { num: "1".into(), at: [-3.25, 2.25], size: [2.0, 2.0], round: true, drill: 1.0 },
                Pad { num: "2".into(), at: [3.25, 2.25], size: [2.0, 2.0], round: true, drill: 1.0 },
                Pad { num: "1".into(), at: [-3.25, -2.25], size: [2.0, 2.0], round: true, drill: 1.0 },
                Pad { num: "2".into(), at: [3.25, -2.25], size: [2.0, 2.0], round: true, drill: 1.0 },
            ],
            half: [4.2, 3.6],
            height: 5.0,
        },
        "Mounting hole M3" => Footprint {
            name: name.into(),
            pads: vec![Pad { num: "1".into(), at: [0.0, 0.0], size: [6.0, 6.0], round: true, drill: 3.2 }],
            half: [3.2, 3.2],
            height: 0.0,
        },
        _ => {
            for n in 1..=20 {
                if name == format!("Header 1x{n} 2.54") {
                    return Some(single_row(name, n, 2.54, 1.7, 1.0, 8.5));
                }
                if name == format!("JST XH 1x{n}") {
                    let mut f = single_row(name, n, 2.5, 1.7, 0.95, 7.0);
                    f.half[0] = 3.0;
                    return Some(f);
                }
            }
            return None;
        }
    };
    Some(f)
}

pub fn footprint_names() -> Vec<String> {
    let mut v: Vec<String> = [
        "0402",
        "0603",
        "0805",
        "1206",
        "SOD-123",
        "SMA",
        "Electrolytic 6.3x5.4",
        "Inductor 1210",
        "Crystal 3225",
        "SOT-23",
        "SOT-223",
        "SOIC-8",
        "SOIC-14",
        "SOIC-16",
        "DIP-8",
        "DIP-14",
        "TQFP-32",
        "QFN-32 5x5",
        "Tactile 6x6 THT",
        "Mounting hole M3",
    ]
    .iter()
    .map(|s| s.to_string())
    .collect();
    for n in 1..=12 {
        v.push(format!("Header 1x{n} 2.54"));
    }
    for n in 2..=8 {
        v.push(format!("JST XH 1x{n}"));
    }
    v
}

/// A library part: what the place tool offers.
pub struct LibPart {
    pub name: &'static str,
    pub kind: Kind,
    pub prefix: &'static str,
    pub value: &'static str,
    pub footprint: &'static str,
    /// Pin names by pin number (pin 1 first), for ICs and connectors.
    pub pins: &'static [&'static str],
    pub mpn: &'static str,
}

pub const LIBRARY: &[LibPart] = &[
    LibPart { name: "Resistor 0603", kind: Kind::Resistor, prefix: "R", value: "10k", footprint: "0603", pins: &[], mpn: "" },
    LibPart { name: "Resistor 0805", kind: Kind::Resistor, prefix: "R", value: "10k", footprint: "0805", pins: &[], mpn: "" },
    LibPart { name: "Capacitor 0603", kind: Kind::Capacitor, prefix: "C", value: "100n", footprint: "0603", pins: &[], mpn: "" },
    LibPart { name: "Capacitor 0805", kind: Kind::Capacitor, prefix: "C", value: "10u", footprint: "0805", pins: &[], mpn: "" },
    LibPart {
        name: "Electrolytic SMD",
        kind: Kind::Polarized,
        prefix: "C",
        value: "100u 16V",
        footprint: "Electrolytic 6.3x5.4",
        pins: &[],
        mpn: "",
    },
    LibPart { name: "Inductor 1210", kind: Kind::Inductor, prefix: "L", value: "10u", footprint: "Inductor 1210", pins: &[], mpn: "" },
    LibPart { name: "Diode SOD-123", kind: Kind::Diode, prefix: "D", value: "1N4148W", footprint: "SOD-123", pins: &["K", "A"], mpn: "1N4148W" },
    LibPart { name: "Schottky SMA", kind: Kind::Diode, prefix: "D", value: "SS34", footprint: "SMA", pins: &["K", "A"], mpn: "SS34" },
    LibPart { name: "LED 0603", kind: Kind::Led, prefix: "D", value: "Green", footprint: "0603", pins: &["K", "A"], mpn: "" },
    LibPart { name: "NPN SOT-23", kind: Kind::Npn, prefix: "Q", value: "MMBT3904", footprint: "SOT-23", pins: &["B", "E", "C"], mpn: "MMBT3904" },
    LibPart { name: "N-MOSFET SOT-23", kind: Kind::Nmos, prefix: "Q", value: "AO3400A", footprint: "SOT-23", pins: &["G", "S", "D"], mpn: "AO3400A" },
    LibPart {
        name: "LDO 3.3 V SOT-223",
        kind: Kind::Regulator,
        prefix: "U",
        value: "AMS1117-3.3",
        footprint: "SOT-223",
        pins: &["GND", "OUT", "IN", "OUT"],
        mpn: "AMS1117-3.3",
    },
    LibPart {
        name: "Dual op-amp SOIC-8",
        kind: Kind::Ic,
        prefix: "U",
        value: "LM358",
        footprint: "SOIC-8",
        pins: &["OUT1", "IN1-", "IN1+", "GND", "IN2+", "IN2-", "OUT2", "VCC"],
        mpn: "LM358DR",
    },
    LibPart {
        name: "555 timer SOIC-8",
        kind: Kind::Ic,
        prefix: "U",
        value: "NE555",
        footprint: "SOIC-8",
        pins: &["GND", "TRIG", "OUT", "RESET", "CTRL", "THR", "DIS", "VCC"],
        mpn: "NE555DR",
    },
    LibPart {
        name: "ATmega328P TQFP-32",
        kind: Kind::Ic,
        prefix: "U",
        value: "ATmega328P-AU",
        footprint: "TQFP-32",
        pins: &[
            "PD3", "PD4", "GND", "VCC", "GND", "VCC", "PB6", "PB7", "PD5", "PD6", "PD7", "PB0", "PB1", "PB2", "PB3", "PB4", "PB5", "AVCC", "ADC6",
            "AREF", "GND", "ADC7", "PC0", "PC1", "PC2", "PC3", "PC4", "PC5", "RESET", "PD0", "PD1", "PD2",
        ],
        mpn: "ATMEGA328P-AU",
    },
    LibPart { name: "IC SOIC-8", kind: Kind::Ic, prefix: "U", value: "IC", footprint: "SOIC-8", pins: &[], mpn: "" },
    LibPart { name: "IC SOIC-14", kind: Kind::Ic, prefix: "U", value: "IC", footprint: "SOIC-14", pins: &[], mpn: "" },
    LibPart { name: "IC SOIC-16", kind: Kind::Ic, prefix: "U", value: "IC", footprint: "SOIC-16", pins: &[], mpn: "" },
    LibPart { name: "IC QFN-32", kind: Kind::Ic, prefix: "U", value: "IC", footprint: "QFN-32 5x5", pins: &[], mpn: "" },
    LibPart {
        name: "Crystal 3225",
        kind: Kind::Crystal,
        prefix: "Y",
        value: "16MHz",
        footprint: "Crystal 3225",
        pins: &["1", "GND", "2", "GND"],
        mpn: "",
    },
    LibPart { name: "Tactile switch", kind: Kind::Switch, prefix: "SW", value: "SW_Push", footprint: "Tactile 6x6 THT", pins: &[], mpn: "" },
    LibPart { name: "Header 1x2", kind: Kind::Connector, prefix: "J", value: "Conn_01x02", footprint: "Header 1x2 2.54", pins: &[], mpn: "" },
    LibPart { name: "Header 1x3", kind: Kind::Connector, prefix: "J", value: "Conn_01x03", footprint: "Header 1x3 2.54", pins: &[], mpn: "" },
    LibPart { name: "Header 1x4", kind: Kind::Connector, prefix: "J", value: "Conn_01x04", footprint: "Header 1x4 2.54", pins: &[], mpn: "" },
    LibPart { name: "Header 1x6", kind: Kind::Connector, prefix: "J", value: "Conn_01x06", footprint: "Header 1x6 2.54", pins: &[], mpn: "" },
    LibPart { name: "JST XH 2-pin", kind: Kind::Connector, prefix: "J", value: "B2B-XH-A", footprint: "JST XH 1x2", pins: &[], mpn: "B2B-XH-A" },
    LibPart { name: "JST XH 3-pin", kind: Kind::Connector, prefix: "J", value: "B3B-XH-A", footprint: "JST XH 1x3", pins: &[], mpn: "B3B-XH-A" },
    LibPart { name: "JST XH 4-pin", kind: Kind::Connector, prefix: "J", value: "B4B-XH-A", footprint: "JST XH 1x4", pins: &[], mpn: "B4B-XH-A" },
    LibPart { name: "Mounting hole M3", kind: Kind::Connector, prefix: "H", value: "M3", footprint: "Mounting hole M3", pins: &[], mpn: "" },
    LibPart { name: "GND", kind: Kind::Ground, prefix: "#PWR", value: "GND", footprint: "", pins: &[], mpn: "" },
    LibPart { name: "+3V3", kind: Kind::Power, prefix: "#PWR", value: "+3V3", footprint: "", pins: &[], mpn: "" },
    LibPart { name: "+5V", kind: Kind::Power, prefix: "#PWR", value: "+5V", footprint: "", pins: &[], mpn: "" },
    LibPart { name: "VBAT", kind: Kind::Power, prefix: "#PWR", value: "VBAT", footprint: "", pins: &[], mpn: "" },
];

// ------------------------------------------------------------------------------------------ design

#[cfg_attr(not(standalone), derive(serde::Serialize, serde::Deserialize))]
#[derive(Clone, Debug, PartialEq)]
pub struct Part {
    pub refdes: String,
    pub kind: Kind,
    pub value: String,
    pub footprint: String,
    /// Pin names by number (empty: numbered pins).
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
}

impl Part {
    pub fn is_power(&self) -> bool {
        matches!(self.kind, Kind::Power | Kind::Ground)
    }
    /// The number of schematic pins: from the footprint's distinct pad numbers, else the kind's.
    pub fn pin_count(&self) -> usize {
        match self.kind {
            Kind::Power | Kind::Ground => 1,
            Kind::Resistor | Kind::Capacitor | Kind::Polarized | Kind::Inductor | Kind::Diode | Kind::Led | Kind::Switch => 2,
            Kind::Npn | Kind::Nmos | Kind::Regulator => 3,
            Kind::Crystal => 2,
            _ => {
                let fp = footprint(&self.footprint).map(|f| f.pads.iter().map(|p| p.num.clone()).collect::<BTreeSet<_>>().len()).unwrap_or(0);
                fp.max(self.pins.len()).max(1)
            }
        }
    }
    pub fn pin_name(&self, i: usize) -> String {
        self.pins.get(i).cloned().unwrap_or_else(|| format!("{}", i + 1))
    }
    /// The schematic pins: (pad number, offset at rotation 0, outward direction).
    pub fn sch_pins(&self) -> Vec<(String, P, P)> {
        let two = |a: &str, b: &str| vec![(a.to_string(), [-2.0 * GRID, 0.0], [-1.0, 0.0]), (b.to_string(), [2.0 * GRID, 0.0], [1.0, 0.0])];
        match self.kind {
            Kind::Power => vec![("1".into(), [0.0, 0.0], [0.0, 1.0])],
            Kind::Ground => vec![("1".into(), [0.0, 0.0], [0.0, -1.0])],
            Kind::Resistor | Kind::Capacitor | Kind::Polarized | Kind::Inductor | Kind::Switch => two("1", "2"),
            // Diodes: anode on the left, cathode on the right (pad 1 is the cathode).
            Kind::Diode | Kind::Led => two("2", "1"),
            Kind::Crystal => two("1", "3"),
            Kind::Npn | Kind::Nmos => vec![
                ("1".into(), [-2.0 * GRID, 0.0], [-1.0, 0.0]),
                ("3".into(), [GRID, -2.0 * GRID], [0.0, -1.0]),
                ("2".into(), [GRID, 2.0 * GRID], [0.0, 1.0]),
            ],
            Kind::Regulator => vec![
                ("3".into(), [-3.0 * GRID, 0.0], [-1.0, 0.0]),
                ("2".into(), [3.0 * GRID, 0.0], [1.0, 0.0]),
                ("1".into(), [0.0, 2.0 * GRID], [0.0, 1.0]),
            ],
            Kind::Connector => {
                let n = self.pin_count();
                (0..n).map(|i| (format!("{}", i + 1), [-2.0 * GRID, i as f64 * GRID], [-1.0, 0.0])).collect()
            }
            Kind::Ic => {
                let n = self.pin_count();
                let left = n.div_ceil(2);
                (0..n)
                    .map(|i| {
                        if i < left {
                            (format!("{}", i + 1), [-4.0 * GRID, i as f64 * GRID], [-1.0, 0.0])
                        } else {
                            let k = n - 1 - i;
                            (format!("{}", i + 1), [4.0 * GRID, k as f64 * GRID], [1.0, 0.0])
                        }
                    })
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
        let mut out = Netlist::default();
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
            for pin in &pins {
                out.of_pin.insert(pin.clone(), name.clone());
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
            if self.fp(&p.footprint).is_none() {
                out.push(format!("{}: no footprint", p.refdes));
            }
        }
        for (r, n) in seen {
            if n > 1 {
                out.push(format!("{r} is used {n} times: Annotate"));
            }
        }
        let nl = self.netlist();
        for (p, num) in &nl.unconnected {
            let part = &self.parts[*p];
            let idx = num.parse::<usize>().unwrap_or(1).saturating_sub(1);
            let name = part.pin_name(idx);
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
        (0..self.parts.len()).filter(|i| !self.parts[*i].is_power() && self.fp(&self.parts[*i].footprint).is_some()).collect()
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
                    top,
                    net: nl.of_pin.get(&(i, pad.num.clone())).cloned().unwrap_or_default(),
                });
            }
        }
        out
    }

    /// Which nets still need copper: for each net, the pad pairs of a spanning tree between the
    /// islands that tracks, vias and pours have not joined yet.
    pub fn ratsnest(&self, nl: &Netlist) -> Vec<(String, P, P)> {
        let pads = self.pads(nl);
        let mut out = Vec::new();
        for net in nl.nets.keys() {
            let idx: Vec<usize> = (0..pads.len()).filter(|i| pads[*i].net == *net).collect();
            if idx.len() < 2 {
                continue;
            }
            let islands = self.islands(&pads, net);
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

    /// Copper islands of one net: pad index → island id (pads joined by tracks, vias or a pour).
    fn islands(&self, pads: &[BoardPad], net: &str) -> HashMap<usize, usize> {
        let tracks: Vec<&Track> = self.tracks.iter().filter(|t| t.net == net).collect();
        let vias: Vec<&Via> = self.vias.iter().filter(|v| v.net == net).collect();
        let pad_idx: Vec<usize> = (0..pads.len()).filter(|i| pads[*i].net == net).collect();
        let n = pad_idx.len() + tracks.len() + vias.len();
        let mut d = Dsu::new(n + 2);
        let (np, nt) = (pad_idx.len(), tracks.len());
        let pour_node = [n, n + 1];
        let on_layer = |pad: &BoardPad, layer: u8| pad.drill > 0.0 || (pad.top == (layer == 0));
        for (ti, t) in tracks.iter().enumerate() {
            for (pi, &p) in pad_idx.iter().enumerate() {
                let pad = &pads[p];
                if on_layer(pad, t.layer) && (inside_pad(pad, t.a) || inside_pad(pad, t.b)) {
                    d.union(np + ti, pi);
                }
            }
            for (tj, u) in tracks.iter().enumerate().skip(ti + 1) {
                if u.layer == t.layer
                    && (close(t.a, u.a)
                        || close(t.a, u.b)
                        || close(t.b, u.a)
                        || close(t.b, u.b)
                        || on_segment(t.a, u.a, u.b)
                        || on_segment(t.b, u.a, u.b)
                        || on_segment(u.a, t.a, t.b)
                        || on_segment(u.b, t.a, t.b))
                {
                    d.union(np + ti, np + tj);
                }
            }
            for (vi, v) in vias.iter().enumerate() {
                if dist(v.at, t.a) <= v.size / 2.0 || dist(v.at, t.b) <= v.size / 2.0 {
                    d.union(np + ti, np + nt + vi);
                }
            }
            if self.board.pours.iter().any(|(pn, l)| pn == net && *l == t.layer) {
                d.union(np + ti, pour_node[t.layer as usize]);
            }
        }
        for (vi, v) in vias.iter().enumerate() {
            for (pi, &p) in pad_idx.iter().enumerate() {
                if inside_pad(&pads[p], v.at) {
                    d.union(np + nt + vi, pi);
                }
            }
            for (l, node) in pour_node.iter().enumerate() {
                if self.board.pours.iter().any(|(pn, pl)| pn == net && *pl as usize == l) {
                    d.union(np + nt + vi, *node);
                }
            }
        }
        for (pi, &p) in pad_idx.iter().enumerate() {
            for (l, node) in pour_node.iter().enumerate() {
                if on_layer(&pads[p], l as u8) && self.board.pours.iter().any(|(pn, pl)| pn == net && *pl as usize == l) {
                    d.union(pi, *node);
                }
            }
        }
        pad_idx.iter().enumerate().map(|(pi, p)| (*p, d.find(pi))).collect()
    }

    /// Design rule check: clearance between copper of different nets, track width, drill and via
    /// sizes, copper off the board or too near its edge, parts overlapping, and nets left unrouted.
    pub fn drc(&self) -> Vec<(String, P)> {
        let nl = self.netlist();
        let pads = self.pads(&nl);
        let r = &self.rules;
        let mut out = Vec::new();
        // Copper shapes as capsules: (a, b, radius, layer mask, net, what).
        let mut cu: Vec<(P, P, f64, u8, String, String)> = Vec::new();
        for p in &pads {
            let mask = if p.drill > 0.0 {
                3
            } else if p.top {
                1
            } else {
                2
            };
            let half = [p.size[0] / 2.0, p.size[1] / 2.0];
            let (a, b, rad) = if half[0] >= half[1] {
                (
                    [p.at[0] - half[0] + half[1], p.at[1]],
                    [p.at[0] + half[0] - half[1], p.at[1]],
                    if p.round { half[1] } else { (half[1] * half[1] + 0.0).sqrt() },
                )
            } else {
                ([p.at[0], p.at[1] - half[1] + half[0]], [p.at[0], p.at[1] + half[1] - half[0]], half[0])
            };
            cu.push((a, b, rad, mask, p.net.clone(), format!("{} pad {}", self.parts[p.part].refdes, p.num)));
        }
        for t in &self.tracks {
            cu.push((t.a, t.b, t.width / 2.0, 1 << t.layer, t.net.clone(), format!("track {}", if t.net.is_empty() { "(no net)" } else { &t.net })));
            if t.width + 1e-9 < r.track {
                out.push((format!("track on {} is {:.2} mm, under the {:.2} mm rule", t.net, t.width, r.track), t.a));
            }
        }
        for v in &self.vias {
            cu.push((v.at, v.at, v.size / 2.0, 3, v.net.clone(), format!("via {}", v.net)));
            if v.drill + 1e-9 < r.via_drill {
                out.push((format!("via drill {:.2} mm under the {:.2} mm rule", v.drill, r.via_drill), v.at));
            }
        }
        for i in 0..cu.len() {
            for j in i + 1..cu.len() {
                let (a, b) = (&cu[i], &cu[j]);
                if a.3 & b.3 == 0 || (a.4 == b.4 && !a.4.is_empty()) {
                    continue;
                }
                let gap = seg_seg(a.0, a.1, b.0, b.1) - a.2 - b.2;
                if gap + 1e-6 < r.clearance {
                    let at = [(a.0[0] + b.0[0]) / 2.0, (a.0[1] + b.0[1]) / 2.0];
                    out.push((format!("{} and {} are {:.2} mm apart (rule {:.2})", a.5, b.5, gap.max(0.0), r.clearance), at));
                }
            }
        }
        let (w, h) = (self.board.width, self.board.height);
        for c in &cu {
            for p in [c.0, c.1] {
                let edge = p[0].min(p[1]).min(w - p[0]).min(h - p[1]) - c.2;
                if edge < r.edge {
                    out.push((format!("{} is {:.2} mm from the board edge (rule {:.2})", c.5, edge, r.edge), p));
                    break;
                }
            }
        }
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
        for (net, a, _) in self.ratsnest(&nl) {
            out.push((format!("{net} is not fully routed"), a));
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
    pub top: bool,
    pub net: String,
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
    if p.round {
        dist(p.at, q) <= p.size[0].max(p.size[1]) / 2.0 + 1e-6
    } else {
        (q[0] - p.at[0]).abs() <= p.size[0] / 2.0 + 1e-6 && (q[1] - p.at[1]).abs() <= p.size[1] / 2.0 + 1e-6
    }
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
}

impl Design {
    /// Parts grouped by value, footprint and part number.
    pub fn bom(&self) -> Vec<BomLine> {
        let mut map: BTreeMap<(String, String, String), BomLine> = BTreeMap::new();
        for p in self.parts.iter().filter(|p| !p.is_power()) {
            let key = (p.value.clone(), p.footprint.clone(), p.mpn.clone());
            let line = map.entry(key).or_insert_with(|| BomLine {
                refs: Vec::new(),
                value: p.value.clone(),
                footprint: p.footprint.clone(),
                mpn: p.mpn.clone(),
                manufacturer: p.manufacturer.clone(),
                supplier_pn: p.supplier_pn.clone(),
                price: p.price,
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
        let mut s = String::from("Designator,Quantity,Value,Footprint,Manufacturer,MPN,Supplier part,Unit price,Line total\n");
        for l in self.bom() {
            let q = l.refs.len() * boards;
            let _ = writeln!(
                s,
                "\"{}\",{q},\"{}\",\"{}\",\"{}\",\"{}\",\"{}\",{:.4},{:.2}",
                l.refs.join(","),
                l.value,
                l.footprint,
                l.manufacturer,
                l.mpn,
                l.supplier_pn,
                l.price,
                l.price * q as f64
            );
        }
        s
    }

    /// JLCPCB's assembly BOM (Comment, Designator, Footprint, LCSC part).
    pub fn jlc_bom(&self) -> String {
        let mut s = String::from("Comment,Designator,Footprint,LCSC Part #\n");
        for l in self.bom() {
            let _ = writeln!(
                s,
                "\"{}\",\"{}\",\"{}\",\"{}\"",
                if l.mpn.is_empty() { &l.value } else { &l.mpn },
                l.refs.join(","),
                l.footprint,
                l.supplier_pn
            );
        }
        s
    }

    /// Pick-and-place (centroid) file.
    pub fn cpl(&self) -> String {
        let mut s = String::from("Designator,Mid X,Mid Y,Layer,Rotation\n");
        for i in self.board_parts() {
            let p = &self.parts[i];
            if let Some((at, rot, top)) = p.pcb {
                let smd = self.fp(&p.footprint).is_some_and(|f| f.pads.iter().all(|x| x.drill == 0.0));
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
                let inset: Vec<P> = outline
                    .iter()
                    .map(|p| {
                        let c = [self.board.width / 2.0, self.board.height / 2.0];
                        let d = dist(*p, c).max(1e-9);
                        [p[0] - (p[0] - c[0]) / d * (r.edge + 0.2), p[1] - (p[1] - c[1]) / d * (r.edge + 0.2)]
                    })
                    .collect();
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
                let p = &self.parts[i];
                let Some((at, rot, top)) = p.pcb else { continue };
                if top != side {
                    continue;
                }
                let Some(f) = self.fp(&p.footprint) else { continue };
                let half = rot_half(f.half, rot);
                let c = [
                    [at[0] - half[0], at[1] - half[1]],
                    [at[0] + half[0], at[1] - half[1]],
                    [at[0] + half[0], at[1] + half[1]],
                    [at[0] - half[0], at[1] + half[1]],
                ];
                for k in 0..4 {
                    s.draw(c[k], c[(k + 1) % 4], 0.15);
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
        let mut tools: BTreeMap<i64, Vec<P>> = BTreeMap::new();
        for p in pads.iter().filter(|p| p.drill > 0.0) {
            tools.entry((p.drill * 1000.0).round() as i64).or_default().push(p.at);
        }
        for v in &self.vias {
            tools.entry((v.drill * 1000.0).round() as i64).or_default().push(v.at);
        }
        let mut d = String::from("M48\n; Mechatronics Studio drill file\nFMAT,2\nMETRIC\n");
        for (k, (size, _)) in tools.iter().enumerate() {
            let _ = writeln!(d, "T{}C{:.3}", k + 1, *size as f64 / 1000.0);
        }
        d.push_str("%\nG90\nG05\n");
        for (k, (_, pts)) in tools.iter().enumerate() {
            let _ = writeln!(d, "T{}", k + 1);
            for p in pts {
                let _ = writeln!(d, "X{:.3}Y{:.3}", p[0], p[1]);
            }
        }
        d.push_str("T0\nM30\n");
        files.push((format!("{}-PTH.drl", self.name), d));
        files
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
    Some(Footprint { name: name.into(), pads, half, height: 2.0 })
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
        let l = LIBRARY.iter().find(|x| x.name == lib).unwrap();
        Part {
            refdes: refdes.into(),
            kind: l.kind,
            value: l.value.into(),
            footprint: l.footprint.into(),
            pins: l.pins.iter().map(|s| s.to_string()).collect(),
            mpn: l.mpn.into(),
            manufacturer: String::new(),
            supplier_pn: String::new(),
            price: 0.0,
            at,
            rot: 0,
            pcb: None,
        }
    }

    /// A divider: +5V — R1 — mid — R2 — GND, mid labelled OUT and taken to J1 pin 1.
    fn divider() -> Design {
        let mut d = Design { name: "t".into(), ..Default::default() };
        d.parts.push(part("Resistor 0603", "R1", [0.0, 0.0]));
        d.parts.push(part("Resistor 0603", "R2", [20.32, 0.0]));
        d.parts.push(part("+5V", "#PWR1", [-5.08, -5.08]));
        d.parts.push(part("GND", "#PWR2", [25.4, 5.08]));
        d.parts.push(part("Header 1x2", "J1", [12.7, 10.16]));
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
        assert!(drc.iter().any(|(m, _)| m.contains("R1 pad") && m.contains("apart")), "{drc:?}");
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
    }
}
