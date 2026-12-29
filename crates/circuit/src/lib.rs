//! Circuit simulation for Mechatronics Studio: the DC operating point and the course over time of a
//! circuit of sources, resistors, capacitors, inductors, switches, diodes, transistors and op-amps.
//!
//! The crate knows nothing of schematics or libraries: a [`Circuit`] lists [`Element`]s between
//! numbered nodes (0 is ground, where voltages are measured from); [`operating_point`] and
//! [`transient`] answer with [`Solution`]s: every node's voltage and the current into every terminal.
//!
//! The method is the textbook one, modified nodal analysis: Kirchhoff's current law at each node, plus
//! one equation for each element whose current is an unknown of its own (voltage sources, inductors,
//! op-amps), solved by Newton's method (`solve.rs`). Where Newton's method does not settle from
//! nothing, the circuit is led to its operating point: with a leak at every node that is taken away in
//! steps, with the sources turned up slowly, and last by letting it start up in time. The course over
//! time uses the second-order backward differentiation formula with a step that follows the error
//! (`transient.rs`). The device equations are in `devices.rs`.
//!
//! What the models leave out: temperature (everything is at 27 °C), and the charge stored in diodes and
//! transistors, so switching looks faster than it is. Units are SI: V, A, Ω, F, H, s, W.
//!
//! Every input is checked ([`Circuit::validate`]) and every size and loop is capped: a bad circuit is an
//! [`Error`], never a panic.
#![deny(clippy::unwrap_used, clippy::expect_used, clippy::panic, clippy::unimplemented, clippy::todo, clippy::unreachable)]
#![forbid(unsafe_code)]

mod devices;
mod solve;
mod transient;

#[cfg(test)]
mod tests;

pub use solve::operating_point;
pub use transient::{Span, transient};

/// A node's number; 0 is ground.
pub type Node = usize;

/// The most nodes, and the most unknowns (nodes plus source, inductor and op-amp currents).
pub const MAX_UNKNOWNS: usize = 400;
/// The most time steps of one run.
pub const MAX_STEPS: usize = 200_000;
/// A closed switch's resistance.
pub const SWITCH_ON: f64 = 0.01;
/// An open switch's resistance.
pub const SWITCH_OFF: f64 = 1e9;
/// Every inductor's winding resistance, so that one across a source has a current.
pub const WINDING: f64 = 1e-3;
/// A voltage past this has no meaning: a current source has nowhere to send its current.
const NO_PATH: f64 = 1e7;

/// What a source gives over time.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Wave {
    Dc(f64),
    /// `offset + peak · sin(2π·hertz·t)`.
    Sine {
        offset: f64,
        peak: f64,
        hertz: f64,
    },
    /// Between `low` and `high`, starting low-to-high at 0 s, `duty` (0 to 1) of each period high. The
    /// edges take a thousandth of a period.
    Pulse {
        low: f64,
        high: f64,
        hertz: f64,
        duty: f64,
    },
}

/// A diode: `I = is·(exp(V/(n·Vt)) − 1)` behind `rs`, with a breakdown that carries `ibv` at `bv`.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Diode {
    pub is: f64,
    pub n: f64,
    pub rs: f64,
    /// The breakdown voltage, `f64::INFINITY` for none.
    pub bv: f64,
    pub ibv: f64,
}

/// A bipolar transistor (the transport form of the Ebers–Moll equations, with the Early effect).
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Bjt {
    pub pnp: bool,
    pub is: f64,
    /// Current gain, forward and reverse.
    pub bf: f64,
    pub br: f64,
    /// The Early voltage, `f64::INFINITY` for none.
    pub vaf: f64,
}

/// A field-effect transistor by the square law. `vt` is positive for one that is off with no gate
/// voltage, in both channel types; negative for one that conducts then (a JFET).
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Fet {
    pub p_channel: bool,
    pub vt: f64,
    /// `I = kp/2 · (Vgs − vt)²` in saturation.
    pub kp: f64,
    pub lambda: f64,
    /// Whether it has a diode between source and drain (every power MOSFET does).
    pub body_diode: bool,
}

/// An op-amp with ideal inputs whose output reaches its supplies.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct OpAmp {
    pub gain: f64,
    /// The frequency where the gain has dropped to 1.
    pub hertz: f64,
}

/// A part of the circuit. Its terminals are in the order of its fields (see [`Element::nodes`]).
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Element {
    Resistor {
        a: Node,
        b: Node,
        ohms: f64,
    },
    Capacitor {
        a: Node,
        b: Node,
        farads: f64,
    },
    Inductor {
        a: Node,
        b: Node,
        henries: f64,
    },
    Voltage {
        plus: Node,
        minus: Node,
        wave: Wave,
    },
    /// A current that leaves the source at `plus` and comes back at `minus`.
    Current {
        plus: Node,
        minus: Node,
        wave: Wave,
    },
    Switch {
        a: Node,
        b: Node,
        closed: bool,
    },
    Diode {
        anode: Node,
        cathode: Node,
        model: Diode,
    },
    Bjt {
        c: Node,
        b: Node,
        e: Node,
        model: Bjt,
    },
    Fet {
        d: Node,
        g: Node,
        s: Node,
        model: Fet,
    },
    /// `high` and `low` are its supply pins.
    OpAmp {
        plus: Node,
        minus: Node,
        out: Node,
        high: Node,
        low: Node,
        model: OpAmp,
    },
}

impl Element {
    /// The terminals' nodes, and how many of them there are.
    pub fn nodes(&self) -> ([Node; 5], usize) {
        match *self {
            Element::Resistor { a, b, .. } | Element::Capacitor { a, b, .. } | Element::Inductor { a, b, .. } | Element::Switch { a, b, .. } => {
                ([a, b, 0, 0, 0], 2)
            }
            Element::Voltage { plus, minus, .. } | Element::Current { plus, minus, .. } => ([plus, minus, 0, 0, 0], 2),
            Element::Diode { anode, cathode, .. } => ([anode, cathode, 0, 0, 0], 2),
            Element::Bjt { c, b, e, .. } => ([c, b, e, 0, 0], 3),
            Element::Fet { d, g, s, .. } => ([d, g, s, 0, 0], 3),
            Element::OpAmp { plus, minus, out, high, low, .. } => ([plus, minus, out, high, low], 5),
        }
    }
    /// Whether its current is an unknown of its own.
    fn has_branch(&self) -> bool {
        matches!(self, Element::Voltage { .. } | Element::Inductor { .. } | Element::OpAmp { .. })
    }
    fn wave(&self) -> Option<&Wave> {
        match self {
            Element::Voltage { wave, .. } | Element::Current { wave, .. } => Some(wave),
            _ => None,
        }
    }
}

/// A circuit: `nodes` counts them, ground included.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Circuit {
    pub nodes: usize,
    pub elements: Vec<Element>,
}

/// The circuit at one moment.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Solution {
    /// Seconds from the start (0 for an operating point).
    pub time: f64,
    /// Each node's voltage against ground.
    pub volts: Vec<f64>,
    /// For each element, the current into each of its terminals.
    pub currents: Vec<[f64; 5]>,
}

impl Solution {
    /// The power an element takes up (below zero: it gives power).
    pub fn power(&self, circuit: &Circuit, element: usize) -> f64 {
        let (Some(e), Some(i)) = (circuit.elements.get(element), self.currents.get(element)) else { return 0.0 };
        let (nodes, n) = e.nodes();
        nodes.iter().zip(i).take(n).map(|(node, i)| self.volts.get(*node).copied().unwrap_or(0.0) * i).sum()
    }
}

/// Why a circuit has no answer.
#[derive(Clone, Copy, Debug, PartialEq, thiserror::Error)]
pub enum Error {
    #[error("the circuit is empty")]
    Empty,
    #[error("the circuit has more than {MAX_UNKNOWNS} unknowns")]
    TooBig,
    /// An element's value is out of range, or it names a node there is not.
    #[error("element {element} has a value that cannot be used")]
    BadValue { element: usize },
    /// A source that closes a loop of voltage sources (or of sources and op-amp outputs).
    #[error("element {element} is a voltage source short-circuited by others")]
    SourceLoop { element: usize },
    /// A current source drives this node, and the current has nowhere to go.
    #[error("the current into node {node} has nowhere to go")]
    NoPath { node: Node },
    /// The equations did not settle; `node` is the one that moved most in the last try.
    #[error("the voltages did not settle at node {node}")]
    NotSettled { time: Option<f64>, node: Node },
    /// The time asked for needs more than [`MAX_STEPS`] steps.
    #[error("the run needs more than {MAX_STEPS} steps")]
    TooLong,
    /// The caller's function asked to stop.
    #[error("stopped")]
    Stopped,
}

impl Circuit {
    /// Check the sizes and every value.
    pub fn validate(&self) -> Result<(), Error> {
        if self.elements.is_empty() || self.nodes < 2 {
            return Err(Error::Empty);
        }
        let branches = self.elements.iter().filter(|e| e.has_branch()).count();
        if self.nodes.saturating_add(branches) > MAX_UNKNOWNS || self.elements.len() > 20 * MAX_UNKNOWNS {
            return Err(Error::TooBig);
        }
        let positive = |v: f64| (1e-18..=1e15).contains(&v);
        let number = |v: f64| v.abs() <= 1e6;
        for (element, e) in self.elements.iter().enumerate() {
            let values = match *e {
                Element::Resistor { ohms, .. } => positive(ohms),
                Element::Capacitor { farads, .. } => positive(farads),
                Element::Inductor { henries, .. } => positive(henries),
                Element::Switch { .. } => true,
                Element::Diode { model: m, .. } => {
                    (1e-40..=1.0).contains(&m.is) && (0.5..=20.0).contains(&m.n) && (0.0..=1e6).contains(&m.rs) && m.bv > 0.0 && positive(m.ibv)
                }
                Element::Bjt { model: m, .. } => {
                    (1e-30..=1e-3).contains(&m.is) && (0.01..=1e6).contains(&m.bf) && (0.01..=1e6).contains(&m.br) && m.vaf >= 1.0
                }
                Element::Fet { model: m, .. } => number(m.vt) && (1e-12..=1e6).contains(&m.kp) && (0.0..=1.0).contains(&m.lambda),
                Element::OpAmp { model: m, .. } => (1.0..=1e8).contains(&m.gain) && (1e-3..=1e12).contains(&m.hertz),
                Element::Voltage { .. } | Element::Current { .. } => true,
            };
            let hertz = |v: f64| (1e-6..=1e12).contains(&v);
            let wave = e.wave().is_none_or(|w| match *w {
                Wave::Dc(v) => number(v),
                Wave::Sine { offset, peak, hertz: f } => number(offset) && number(peak) && hertz(f),
                Wave::Pulse { low, high, hertz: f, duty } => number(low) && number(high) && hertz(f) && (0.0..=1.0).contains(&duty),
            });
            let (nodes, n) = e.nodes();
            if !values || !wave || nodes.iter().take(n).any(|n| *n >= self.nodes) {
                return Err(Error::BadValue { element });
            }
        }
        Ok(())
    }
}
