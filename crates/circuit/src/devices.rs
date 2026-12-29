//! The equations of the parts: the current into every terminal at given voltages, and how it changes
//! with each of them.

use crate::{Bjt, Diode, Element, Fet, SWITCH_OFF, SWITCH_ON, WINDING, Wave};

/// The thermal voltage at 27 °C.
pub const VT: f64 = 0.025_865;
/// A pulse's edges, as a part of its period.
pub const EDGE: f64 = 1e-3;
/// Where the terminals' voltages end and the element's own current starts, in the slopes.
pub const BRANCH: usize = 5;

impl Wave {
    pub(crate) fn at(&self, t: f64) -> f64 {
        match *self {
            Wave::Dc(v) => v,
            Wave::Sine { offset, peak, hertz } => offset + peak * (std::f64::consts::TAU * (hertz * t).fract()).sin(),
            Wave::Pulse { low, high, hertz, duty } => {
                if duty <= 0.0 {
                    return low;
                }
                if duty >= 1.0 {
                    return high;
                }
                let p = (hertz * t).fract();
                let up = (p / EDGE).min(1.0);
                let down = ((p - fall(duty)) / EDGE).clamp(0.0, 1.0);
                low + (high - low) * (up - down)
            }
        }
    }
    pub(crate) fn hertz(&self) -> Option<f64> {
        match *self {
            Wave::Dc(_) => None,
            Wave::Sine { hertz, .. } | Wave::Pulse { hertz, .. } => Some(hertz),
        }
    }
    /// The next corner of the wave after `t`.
    pub(crate) fn corner_after(&self, t: f64) -> Option<f64> {
        let Wave::Pulse { hertz, duty, .. } = *self else { return None };
        if duty <= 0.0 || duty >= 1.0 {
            return None;
        }
        let start = (hertz * t).floor();
        let corners = [0.0, EDGE, fall(duty), fall(duty) + EDGE];
        // A corner that t stands on, to rounding, is behind it.
        let past = t * (1.0 + 1e-12) + 1e-9 * EDGE / hertz;
        (0..3).flat_map(|k| corners.map(|c| (start + f64::from(k) + c) / hertz)).filter(|c| *c > past).min_by(f64::total_cmp)
    }
}

/// Where in the period a pulse starts to fall: it is at half height for `duty` of the period.
fn fall(duty: f64) -> f64 {
    duty.clamp(EDGE, 1.0 - 2.0 * EDGE)
}

/// What an element does at given voltages: the current into each terminal, its own equation's
/// remainder (for an element with a current of its own), and their slopes along each terminal's
/// voltage and that current.
#[derive(Clone, Copy, Debug, Default)]
pub struct Response {
    pub i: [f64; 5],
    pub di: [[f64; 6]; 5],
    pub f: f64,
    pub df: [f64; 6],
}

/// How a run treats time: the operating point (`rate` 0), or a step in which a quantity `q` that takes
/// time changes at `rate · q + past`.
#[derive(Clone, Copy, Debug)]
pub struct Moment {
    pub time: f64,
    /// Every source's share of its value (1 but while the sources are turned up).
    pub scale: f64,
    pub rate: f64,
    pub past: f64,
}

/// `ln(1 + exp(x))` and its slope, with no overflow.
fn soft(x: f64) -> (f64, f64) {
    if x > 40.0 {
        (x, 1.0)
    } else if x < -40.0 {
        (x.exp(), x.exp())
    } else {
        let e = x.exp();
        (e.ln_1p(), e / (1.0 + e))
    }
}

/// `exp(x)` that goes on as a straight line past `top`, and its slope.
fn exp_to(x: f64, top: f64) -> (f64, f64) {
    if x > top {
        let e = top.exp();
        (e * (1.0 + x - top), e)
    } else {
        (x.exp(), x.exp())
    }
}

impl Diode {
    /// The current at `v`, and its slope. The voltage behind the series resistance comes from an
    /// iteration of its own, so the circuit sees a curve that never gets steeper than `1/rs`.
    pub(crate) fn current(&self, v: f64) -> (f64, f64) {
        let w = self.n * VT;
        let rs = self.rs.max(1e-3);
        let inner = |u: f64| {
            let forward = self.is * (u / w).exp();
            let back = if self.bv.is_finite() { self.ibv * (-(u + self.bv) / w).exp() } else { 0.0 };
            (forward - self.is - back, (forward + back) / w)
        };
        // The junction's voltage lies between these: neither side can carry more than |v|/rs.
        let (mut lo, mut hi) = if v >= 0.0 {
            (0.0, v.min(w * (v / (rs * self.is)).ln_1p()))
        } else if self.bv.is_finite() {
            (v.max(-self.bv - w * (-v / (rs * self.ibv)).ln_1p()), 0.0)
        } else {
            (v, 0.0)
        };
        let mut u = if v >= 0.0 { hi } else { lo };
        for _ in 0..100 {
            let (i, g) = inner(u);
            let f = u + rs * i - v;
            if f > 0.0 {
                hi = u;
            } else {
                lo = u;
            }
            let next = u - f / (1.0 + rs * g);
            let next = if next > lo && next < hi { next } else { 0.5 * (lo + hi) };
            let step = (next - u).abs();
            u = next;
            if step <= 1e-13 + 1e-15 * u.abs() {
                break;
            }
        }
        let (i, g) = inner(u);
        (i, g / (1.0 + rs * g))
    }
}

impl Bjt {
    /// The currents into collector and base at the base–emitter and base–collector voltages (as an
    /// NPN's), and their slopes along those two.
    fn currents(&self, vbe: f64, vbc: f64) -> ([f64; 2], [[f64; 2]; 2]) {
        // Past 100 A the exponential goes on straight: such a current is wrong anyway, and stays finite.
        let top = (100.0 / self.is).ln();
        let (ef, sf) = exp_to(vbe / VT, top);
        let (er, sr) = exp_to(vbc / VT, top);
        let (forward, reverse) = (self.is * (ef - 1.0), self.is * (er - 1.0));
        let (gf, gr) = (self.is * sf / VT, self.is * sr / VT);
        let early = 1.0 - vbc / self.vaf;
        let (early, slope) = if early > 0.1 { (early, -1.0 / self.vaf) } else { (0.1, 0.0) };
        let through = (forward - reverse) * early;
        let ic = through - reverse / self.br;
        let ib = forward / self.bf + reverse / self.br;
        ([ic, ib], [[gf * early, -gr * early + (forward - reverse) * slope - gr / self.br], [gf / self.bf, gr / self.br]])
    }
}

impl Fet {
    /// The channel current from drain to source for `vds ≥ 0` (as an N channel), and its slopes along
    /// `vgs` and `vds`.
    fn channel(&self, vgs: f64, vds: f64) -> (f64, f64, f64) {
        // The square law's start is rounded off just enough for the solver: SPICE's level 1 has a sharp corner there.
        const W: f64 = 5e-3;
        let (over, slope) = soft((vgs - self.vt) / W);
        let over = over * W;
        let long = 1.0 + self.lambda * vds;
        if vds < over {
            let shape = (over - 0.5 * vds) * vds;
            (self.kp * shape * long, self.kp * vds * long * slope, self.kp * ((over - vds) * long + shape * self.lambda))
        } else {
            let half = 0.5 * self.kp * over * over;
            (half * long, self.kp * over * long * slope, half * self.lambda)
        }
    }
}

/// The diode between a MOSFET's source and drain.
const BODY: Diode = Diode { is: 1e-14, n: 1.0, rs: 0.01, bv: f64::INFINITY, ibv: 1.0 };

/// How sharp the corners are where an op-amp's output meets its supplies (V).
const CORNER: f64 = 2e-3;
/// An op-amp's input offset: far less than a real one's, but enough to start an oscillator, which would
/// otherwise stay balanced for ever.
const OFFSET: f64 = 1e-5;

/// Element `e` at terminal voltages `v` and its own current `j`.
pub fn respond(e: &Element, v: &[f64; 5], j: f64, m: &Moment) -> Response {
    let mut r = Response::default();
    let mut conduct = |g: f64| {
        r.i[0] = g * (v[0] - v[1]);
        r.i[1] = -r.i[0];
        r.di[0][0] = g;
        r.di[0][1] = -g;
        r.di[1][0] = -g;
        r.di[1][1] = g;
    };
    // An element with one current of its own, in at the first terminal and out at the second.
    let through = |r: &mut Response| {
        r.i[0] = j;
        r.i[1] = -j;
        r.di[0][BRANCH] = 1.0;
        r.di[1][BRANCH] = -1.0;
    };
    match e {
        Element::Resistor { ohms, .. } => conduct(1.0 / ohms),
        Element::Switch { closed, .. } => conduct(1.0 / if *closed { SWITCH_ON } else { SWITCH_OFF }),
        Element::Capacitor { farads, .. } => {
            conduct(farads * m.rate);
            r.i[0] += farads * m.past;
            r.i[1] -= farads * m.past;
        }
        Element::Inductor { henries, .. } => {
            through(&mut r);
            r.f = v[0] - v[1] - WINDING * j - henries * (m.rate * j + m.past);
            r.df = [1.0, -1.0, 0.0, 0.0, 0.0, -WINDING - henries * m.rate];
        }
        Element::Voltage { wave, .. } => {
            through(&mut r);
            r.f = v[0] - v[1] - m.scale * wave.at(m.time);
            r.df = [1.0, -1.0, 0.0, 0.0, 0.0, 0.0];
        }
        Element::Current { wave, .. } => {
            r.i[1] = m.scale * wave.at(m.time);
            r.i[0] = -r.i[1];
        }
        Element::Diode { model, .. } => {
            let (i, g) = model.current(v[0] - v[1]);
            conduct(g);
            r.i[0] = i;
            r.i[1] = -i;
        }
        Element::Bjt { model, .. } => {
            let s = if model.pnp { -1.0 } else { 1.0 };
            let ([ic, ib], [dc, db]) = model.currents(s * (v[1] - v[2]), s * (v[1] - v[0]));
            r.i = [s * ic, s * ib, -s * (ic + ib), 0.0, 0.0];
            // The two signs cancel in the slopes. Columns: collector, base, emitter.
            for (row, d) in [dc, db].into_iter().enumerate() {
                r.di[row][0] = -d[1];
                r.di[row][1] = d[0] + d[1];
                r.di[row][2] = -d[0];
            }
            for k in 0..3 {
                r.di[2][k] = -(r.di[0][k] + r.di[1][k]);
            }
        }
        Element::Fet { model, .. } => {
            let s = if model.p_channel { -1.0 } else { 1.0 };
            let vds = s * (v[0] - v[2]);
            // The channel works either way round: its source is the lower end.
            let (d, src) = if vds >= 0.0 { (0, 2) } else { (2, 0) };
            let (i, gm, gds) = model.channel(s * (v[1] - v[src]), vds.abs());
            r.i[d] = s * i;
            r.i[src] = -s * i;
            for (row, sign) in [(d, 1.0), (src, -1.0)] {
                r.di[row][d] = sign * gds;
                r.di[row][1] = sign * gm;
                r.di[row][src] = -sign * (gds + gm);
            }
            if model.body_diode {
                let (i, g) = BODY.current(-vds);
                r.i[2] += s * i;
                r.i[0] -= s * i;
                r.di[2][2] += g;
                r.di[2][0] -= g;
                r.di[0][0] += g;
                r.di[0][2] -= g;
            }
        }
        Element::OpAmp { model, .. } => {
            // The output's current comes from the upper supply or goes to the lower one.
            const SMALL: f64 = 1e-9;
            let part = |u: f64| {
                let root = (u * u + SMALL * SMALL).sqrt();
                (0.5 * (u + root), 0.5 * (1.0 + u / root))
            };
            let ((up, dup), (down, ddown)) = (part(-j), part(j));
            r.i = [0.0, 0.0, j, up, -down];
            r.di[2][BRANCH] = 1.0;
            r.di[3][BRANCH] = -dup;
            r.di[4][BRANCH] = -ddown;
            // One pole: gain/lag · (V+ − V−) − out/lag is the output's rate of change, until it meets a supply.
            let lag = model.gain / (std::f64::consts::TAU * model.hertz);
            let below = 1.0 + m.rate * lag;
            let want = (model.gain * (v[0] - v[1] + m.scale * OFFSET) - m.past * lag) / below;
            let slope = model.gain / below;
            let (over, dover) = soft((want - v[3]) / CORNER);
            let (under, dunder) = soft((v[4] - want) / CORNER);
            r.f = v[2] - (want - CORNER * over + CORNER * under);
            let along = 1.0 - dover - dunder;
            r.df = [-along * slope, along * slope, 1.0, -dover, -dunder, 0.0];
        }
    }
    r
}
