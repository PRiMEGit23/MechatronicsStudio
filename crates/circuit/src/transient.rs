//! The course over time, by the backward differentiation formula of second order: implicit, and calm
//! after a switch opens or a diode turns off. The step follows the error, found by comparing each
//! capacitor's voltage, inductor's current and op-amp's output with where its last values pointed.

use crate::devices::Moment;
use crate::solve::{Aids, LEAK, System};
use crate::{Circuit, Element, Error, MAX_STEPS, Solution};

/// The time to run.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Span {
    /// Seconds.
    pub stop: f64,
    /// Start with nothing charged, as when the power is switched on at 0 s; else from the operating point.
    pub from_nothing: bool,
}

/// The largest error of a step, as a part of the quantity's largest value so far, and what is added to it.
fn allowed(e: &Element) -> (f64, f64) {
    match e {
        // An op-amp's own speed is there to make its jumps possible, not to be followed closely.
        Element::OpAmp { .. } => (1e-3, 1e-3),
        Element::Inductor { .. } => (3e-5, 1e-7),
        _ => (3e-5, 1e-5),
    }
}

/// The capacitance from every node to ground, as any wiring has. It lets a circuit jump from one state
/// to another (a flip-flop, a latch) where the equations without it have no way across.
const STRAY: f64 = 1e-12;

/// Run the circuit, and give `each` every moment worked out, the first at 0 s. It returns false to stop.
pub fn transient(circuit: &Circuit, span: &Span, each: &mut dyn FnMut(&Solution) -> bool) -> Result<(), Error> {
    if !(1e-12..=1e6).contains(&span.stop) {
        return Err(Error::TooLong);
    }
    let mut s = System::new(circuit)?;
    let waves: Vec<_> = circuit.elements.iter().filter_map(|e| e.wave()).collect();
    let fastest = waves.iter().filter_map(|w| w.hertz()).fold(0.0, f64::max);
    let mut longest = span.stop / 1000.0;
    if fastest > 0.0 {
        longest = longest.min(1.0 / (40.0 * fastest));
    }
    if span.stop / longest > 0.8 * MAX_STEPS as f64 {
        return Err(Error::TooLong);
    }
    let elements = circuit.elements.len();
    let states = |s: &System, x: &[f64]| -> Vec<f64> { (0..elements).map(|k| s.state(k, x).unwrap_or(0.0)).collect() };
    let timed: Vec<usize> = (0..elements).filter(|k| s.state(*k, &s.zero()).is_some()).collect();
    let shortest = span.stop * 1e-14;
    let first = span.stop * 1e-9;

    let mut x = if span.from_nothing { s.zero() } else { s.rest()? };
    if span.from_nothing {
        // Two steps too short to charge anything: the first lets a capacitor straight across a source
        // take its voltage, the second shows the currents after that.
        let guess = s.rest().unwrap_or_else(|_| s.zero());
        let mut past = vec![0.0; elements];
        let m = Moment { time: 0.0, scale: 1.0, rate: 1.0 / first, past: 0.0 };
        for _ in 0..2 {
            past = states(&s, &x).iter().map(|q| -q / first).collect();
            let mut y = x.clone();
            let mut done = s.newton(&mut y, &m, &past, Aids::default());
            for from in [&guess, &x] {
                if done.is_err() {
                    y.clone_from(from);
                    done = s.newton(&mut y, &m, &past, Aids { leak: LEAK, hold: Some((STRAY / first, &x)) });
                }
            }
            done.map_err(|e| at(e, 0.0))?;
            x = y;
        }
        if !each(&s.solution(&x, &m, &past)) {
            return Err(Error::Stopped);
        }
    } else if !each(&s.solution(&x, &Moment { time: 0.0, scale: 1.0, rate: 0.0, past: 0.0 }, &[])) {
        return Err(Error::Stopped);
    }

    // The last moments since the start or a corner of a wave, newest first: time and quantities.
    let mut old: Vec<(f64, Vec<f64>)> = vec![(0.0, states(&s, &x))];
    let mut most: Vec<f64> = old[0].1.iter().map(|q| q.abs()).collect();
    let (mut t, mut h, mut steps) = (0.0, first, 0);
    let mut past = vec![0.0; elements];
    while t < span.stop * (1.0 - 1e-12) {
        steps += 1;
        if steps > MAX_STEPS {
            return Err(Error::TooLong);
        }
        // Never step over a corner of a wave.
        let corner = waves.iter().filter_map(|w| w.corner_after(t)).fold(span.stop, f64::min);
        h = h.min(longest);
        let lands = t + h * 1.01 >= corner;
        let next = if lands { corner } else { t + h };
        let step = next - t;
        let rate = match old.as_slice() {
            [(t1, q1), (t2, q2), _, ..] => {
                let r = step / (t1 - t2);
                for k in &timed {
                    past[*k] = (r * r / (1.0 + r) * q2[*k] - (1.0 + r) * q1[*k]) / step;
                }
                (1.0 + 2.0 * r) / (1.0 + r) / step
            }
            _ => {
                for k in &timed {
                    past[*k] = -old[0].1[*k] / step;
                }
                1.0 / step
            }
        };
        let m = Moment { time: next, scale: 1.0, rate, past: 0.0 };
        let mut y = x.clone();
        if let Err(e) = s.newton(&mut y, &m, &past, Aids { leak: LEAK, hold: Some((STRAY / step, &x)) }) {
            h = step / 8.0;
            if h < shortest || matches!(e, Error::NoPath { .. }) {
                return Err(at(e, next));
            }
            // The old moments may be from before a jump: go on from the last one alone.
            old.truncate(1);
            continue;
        }
        let q = states(&s, &y);
        // How far each quantity is from where its last values pointed, times the share of that which is
        // the step's own error (from the Taylor series of both).
        let error = |line: &dyn Fn(usize) -> f64, share: f64| {
            timed
                .iter()
                .map(|k| {
                    let (part, more) = allowed(&circuit.elements[*k]);
                    (q[*k] - line(*k)).abs() * share / (more + part * most[*k].max(q[*k].abs()))
                })
                .fold(0.0, f64::max)
        };
        let (off, order) = match old.as_slice() {
            [(t1, q1), (t2, q2), (t3, q3), ..] => {
                let (a, b, c) = (t1 - t2, t1 - t3, t2 - t3);
                let (h1, h2, h3) = (step, step + a, step + b);
                let line = |k: usize| q1[k] * h2 * h3 / (a * b) - q2[k] * h1 * h3 / (a * c) + q3[k] * h1 * h2 / (b * c);
                let r = step / a;
                let own = step.powi(3) * (1.0 + r) * (1.0 + r) / (r * (1.0 + 2.0 * r));
                (error(&line, own / (own + h1 * h2 * h3)), 3.0)
            }
            [(t1, q1), (t2, q2)] => {
                let a = t1 - t2;
                (error(&|k| q1[k] + (q1[k] - q2[k]) * step / a, step / (2.0 * step + a)), 2.0)
            }
            _ => (0.0, 2.0),
        };
        if off > 1.0 && step > 100.0 * shortest {
            h = step * (0.9 * off.powf(-1.0 / order)).clamp(0.1, 0.7);
            continue;
        }
        (t, x) = (next, y);
        if !each(&s.solution(&x, &m, &past)) {
            return Err(Error::Stopped);
        }
        for (m, q) in most.iter_mut().zip(&q) {
            *m = m.max(q.abs());
        }
        let grow = if off > 0.0 { (0.9 * off.powf(-1.0 / order)).clamp(0.3, 2.0) } else { 2.0 };
        if lands && t < span.stop {
            // A corner: the values go on, their slopes do not.
            old = vec![(t, q)];
            let after = waves.iter().filter_map(|w| w.corner_after(t)).fold(span.stop, f64::min);
            h = (after - t) * 1e-3;
        } else {
            old.insert(0, (t, q));
            old.truncate(3);
            h = h.max(step) * grow;
        }
    }
    Ok(())
}

fn at(e: Error, time: f64) -> Error {
    match e {
        Error::NotSettled { node, .. } => Error::NotSettled { time: Some(time), node },
        e => e,
    }
}
