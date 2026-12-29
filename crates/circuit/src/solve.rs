//! The equations of a whole circuit at one moment, and Newton's method on them.

use crate::devices::{BRANCH, Moment, Response, respond};
use crate::{Circuit, Element, Error, NO_PATH, Node, Solution};

/// The leak from every node to ground that keeps a node nothing holds from having no voltage at all.
pub const LEAK: f64 = 1e-12;
/// Newton's tries at one moment.
const TRIES: usize = 100;

/// A circuit laid out for solving: node voltages 1.., then the currents of the elements that have one.
pub struct System<'a> {
    pub circuit: &'a Circuit,
    /// Each element's own current's place among the unknowns.
    branch: Vec<Option<usize>>,
    size: usize,
    /// One node of each part of the circuit that nothing joins to ground: held there, as no current can
    /// come back that way. First for the operating point (capacitors join nothing), then for a step.
    loose: [Vec<Node>; 2],
    matrix: Vec<f64>,
    rhs: Vec<f64>,
}

/// What a moment is solved with besides the time.
#[derive(Clone, Copy)]
pub struct Aids<'a> {
    pub leak: f64,
    /// A small capacitor's conductance at every node, and the voltages it holds on to.
    pub hold: Option<(f64, &'a [f64])>,
}

impl Default for Aids<'_> {
    fn default() -> Self {
        Aids { leak: LEAK, hold: None }
    }
}

/// Sets of nodes that are joined.
struct Joined(Vec<Node>);
impl Joined {
    fn root(&mut self, mut n: Node) -> Node {
        while self.0[n] != n {
            self.0[n] = self.0[self.0[n]];
            n = self.0[n];
        }
        n
    }
    /// Join two; false when they were joined already.
    fn join(&mut self, a: Node, b: Node) -> bool {
        let (a, b) = (self.root(a), self.root(b));
        self.0[a.max(b)] = a.min(b);
        a != b
    }
}

/// One node of each set that ground is not in, when `with_capacitors` join as everything else.
fn loose(c: &Circuit, with_capacitors: bool) -> Vec<Node> {
    let mut sets = Joined((0..c.nodes).collect());
    for e in &c.elements {
        match *e {
            Element::Capacitor { .. } if !with_capacitors => {}
            // A gate is on its own, and an op-amp's inputs are; its output is held against ground.
            Element::Fet { d, s, .. } => {
                sets.join(d, s);
            }
            Element::OpAmp { out, high, low, .. } => {
                for n in [out, high, low] {
                    sets.join(0, n);
                }
            }
            _ => {
                let (nodes, n) = e.nodes();
                for w in nodes[..n].windows(2) {
                    sets.join(w[0], w[1]);
                }
            }
        }
    }
    (1..c.nodes).filter(|n| sets.root(*n) == *n).collect()
}

impl<'a> System<'a> {
    pub fn new(circuit: &'a Circuit) -> Result<Self, Error> {
        circuit.validate()?;
        // Two voltage sources round one loop have no answer.
        let mut held = Joined((0..circuit.nodes).collect());
        for (element, e) in circuit.elements.iter().enumerate() {
            let free = match *e {
                Element::Voltage { plus, minus, .. } => held.join(plus, minus),
                Element::OpAmp { out, .. } => held.join(out, 0),
                _ => true,
            };
            if !free {
                return Err(Error::SourceLoop { element });
            }
        }
        let mut size = circuit.nodes - 1;
        let branch = circuit
            .elements
            .iter()
            .map(|e| {
                e.has_branch().then(|| {
                    size += 1;
                    size - 1
                })
            })
            .collect();
        let loose = [loose(circuit, false), loose(circuit, true)];
        Ok(System { circuit, branch, size, loose, matrix: vec![0.0; size * size], rhs: vec![0.0; size] })
    }

    pub fn zero(&self) -> Vec<f64> {
        vec![0.0; self.size]
    }

    fn response(&self, k: usize, x: &[f64], m: &Moment) -> Response {
        let e = &self.circuit.elements[k];
        let (nodes, n) = e.nodes();
        let mut v = [0.0; 5];
        for (v, node) in v.iter_mut().zip(nodes).take(n) {
            *v = volt(x, node);
        }
        respond(e, &v, self.branch[k].map_or(0.0, |b| x[b]), m)
    }

    /// The node to name for the `k`th unknown: itself, or where the element whose current it is drives.
    fn place(&self, k: usize) -> Node {
        if k + 1 < self.circuit.nodes {
            return k + 1;
        }
        match self.branch.iter().position(|b| *b == Some(k)).and_then(|e| self.circuit.elements.get(e)) {
            Some(Element::OpAmp { out, .. }) => *out,
            Some(e) => e.nodes().0[0],
            None => 0,
        }
    }

    /// The quantity of element `k` that takes time to change: a capacitor's voltage, an inductor's
    /// current, an op-amp's output.
    pub fn state(&self, k: usize, x: &[f64]) -> Option<f64> {
        match self.circuit.elements[k] {
            Element::Capacitor { a, b, .. } => Some(volt(x, a) - volt(x, b)),
            Element::Inductor { .. } => self.branch[k].map(|b| x[b]),
            Element::OpAmp { out, .. } => Some(volt(x, out)),
            _ => None,
        }
    }

    pub fn solution(&self, x: &[f64], m: &Moment, past: &[f64]) -> Solution {
        let volts = (0..self.circuit.nodes).map(|n| volt(x, n)).collect();
        let at = |k: usize| Moment { past: past.get(k).copied().unwrap_or(0.0), ..*m };
        Solution { time: m.time, volts, currents: (0..self.circuit.elements.len()).map(|k| self.response(k, x, &at(k)).i).collect() }
    }

    /// Newton's method from `x`, which ends at the answer. `past` is each element's part of
    /// [`Moment::past`].
    pub fn newton(&mut self, x: &mut [f64], m: &Moment, past: &[f64], aids: Aids) -> Result<(), Error> {
        let nodes = self.circuit.nodes - 1;
        let mut worst = 0;
        for attempt in 0..TRIES {
            self.fill(x, m, past, aids);
            if let Err(k) = eliminate(&mut self.matrix, &mut self.rhs) {
                return Err(Error::NotSettled { time: None, node: self.place(k) });
            }
            // Late tries go part of the way: a circuit that swings between two wrong answers comes to rest.
            let share = match attempt {
                0..30 => 1.0,
                30..60 => 0.5,
                _ => 0.2,
            };
            let (mut settled, mut most) = (true, 0.0);
            let size = |x: &[f64]| x.iter().fold(0.0_f64, |a, v| a.max(v.abs()));
            let (volts, amps) = (size(&x[..nodes]), size(&x[nodes..]));
            for (k, (x, d)) in x.iter_mut().zip(&self.rhs).enumerate() {
                if !d.is_finite() {
                    return Err(Error::NotSettled { time: None, node: worst });
                }
                *x += share * d;
                let tolerance = if k < nodes { 1e-7 + 1e-9 * x.abs() + 1e-12 * volts } else { 1e-6 + 1e-7 * amps };
                let off = d.abs() / tolerance;
                settled &= off <= 1.0;
                if off > most && k < nodes {
                    (most, worst) = (off, k + 1);
                }
            }
            if settled && attempt > 0 {
                return match x[..nodes].iter().position(|v| v.abs() > NO_PATH) {
                    Some(n) => Err(Error::NoPath { node: n + 1 }),
                    None => Ok(()),
                };
            }
        }
        Err(Error::NotSettled { time: None, node: worst })
    }

    /// The slopes at `x`, and what is left of each equation there with its sign turned: their solution
    /// is the step to take.
    fn fill(&mut self, x: &[f64], m: &Moment, past: &[f64], aids: Aids) {
        let n = self.size;
        self.matrix.fill(0.0);
        self.rhs.fill(0.0);
        for k in 0..self.circuit.elements.len() {
            let r = self.response(k, x, &Moment { past: past.get(k).copied().unwrap_or(0.0), ..*m });
            let (nodes, count) = self.circuit.elements[k].nodes();
            let mut column = |row: usize, slopes: &[f64; 6]| {
                for (node, d) in nodes.iter().zip(slopes).take(count) {
                    if *node > 0 {
                        self.matrix[row * n + node - 1] += d;
                    }
                }
                if let Some(b) = self.branch[k] {
                    self.matrix[row * n + b] += slopes[BRANCH];
                }
            };
            for (t, node) in nodes.iter().enumerate().take(count) {
                if *node > 0 {
                    column(node - 1, &r.di[t]);
                    self.rhs[node - 1] -= r.i[t];
                }
            }
            if let Some(b) = self.branch[k] {
                column(b, &r.df);
                self.rhs[b] -= r.f;
            }
        }
        for k in 0..self.circuit.nodes - 1 {
            self.matrix[k * n + k] += aids.leak;
            self.rhs[k] -= aids.leak * x[k];
            if let Some((g, held)) = aids.hold {
                self.matrix[k * n + k] += g;
                self.rhs[k] -= g * (x[k] - held[k]);
            }
        }
        for node in &self.loose[usize::from(m.rate > 0.0)] {
            let k = node - 1;
            self.matrix[k * n + k] += 1.0;
            self.rhs[k] -= x[k];
        }
    }

    /// The operating point at the start of the sources' waves.
    pub fn rest(&mut self) -> Result<Vec<f64>, Error> {
        let still = Moment { time: 0.0, scale: 1.0, rate: 0.0, past: 0.0 };
        let mut x = self.zero();
        let first = match self.newton(&mut x, &still, &[], Aids::default()) {
            Ok(()) => return Ok(x),
            Err(e @ Error::NoPath { .. }) => return Err(e),
            Err(e) => e,
        };
        for guess in [self.less_and_less_leak(), self.sources_up(), self.start_up()].into_iter().flatten() {
            x = guess;
            match self.newton(&mut x, &still, &[], Aids::default()) {
                Ok(()) => return Ok(x),
                Err(e @ Error::NoPath { .. }) => return Err(e),
                Err(_) => {}
            }
        }
        Err(first)
    }

    fn less_and_less_leak(&mut self) -> Option<Vec<f64>> {
        let still = Moment { time: 0.0, scale: 1.0, rate: 0.0, past: 0.0 };
        let mut x = self.zero();
        for k in 1..=11 {
            self.newton(&mut x, &still, &[], Aids { leak: 10f64.powi(-k), hold: None }).ok()?;
        }
        Some(x)
    }

    fn sources_up(&mut self) -> Option<Vec<f64>> {
        let mut x = self.zero();
        let (mut done, mut step) = (0.0, 0.1);
        for _ in 0..200 {
            let scale: f64 = f64::min(done + step, 1.0);
            let mut next = x.clone();
            if self.newton(&mut next, &Moment { time: 0.0, scale, rate: 0.0, past: 0.0 }, &[], Aids::default()).is_ok() {
                (x, done, step) = (next, scale, step * 1.5);
                if done >= 1.0 {
                    return Some(x);
                }
            } else {
                step /= 4.0;
                if step < 1e-5 {
                    return None;
                }
            }
        }
        None
    }

    /// Switch it on from nothing, with a picofarad at every node, and wait until it rests.
    fn start_up(&mut self) -> Option<Vec<f64>> {
        let mut x = self.zero();
        let mut h = 1e-10;
        for _ in 0..400 {
            let past: Vec<f64> = (0..self.circuit.elements.len()).map(|k| -self.state(k, &x).unwrap_or(0.0) / h).collect();
            let mut next = x.clone();
            let m = Moment { time: 0.0, scale: 1.0, rate: 1.0 / h, past: 0.0 };
            if self.newton(&mut next, &m, &past, Aids { leak: LEAK, hold: Some((1e-12 / h, &x)) }).is_ok() {
                x = next;
                h *= 1.6;
                if h > 1e6 {
                    return Some(x);
                }
            } else {
                h /= 5.0;
                if h < 1e-18 {
                    return None;
                }
            }
        }
        Some(x)
    }
}

fn volt(x: &[f64], node: Node) -> f64 {
    if node == 0 { 0.0 } else { x[node - 1] }
}

/// Solve `a · x = b` in place (`b` becomes `x`) by elimination with row scaling and pivoting; the
/// place of the unknown that nothing decides when there is no single answer.
fn eliminate(a: &mut [f64], b: &mut [f64]) -> Result<(), usize> {
    let n = b.len();
    for (k, (row, b)) in a.chunks_exact_mut(n).zip(b.iter_mut()).enumerate() {
        let most = row.iter().fold(0.0_f64, |m, v| m.max(v.abs()));
        if !(most > 0.0 && most.is_finite()) {
            return Err(k);
        }
        for v in row.iter_mut() {
            *v /= most;
        }
        *b /= most;
    }
    for c in 0..n {
        let Some(p) = (c..n).max_by(|i, j| a[i * n + c].abs().total_cmp(&a[j * n + c].abs())) else { return Err(c) };
        let pivot = a[p * n + c];
        if !(pivot.abs() > 1e-200) {
            return Err(c);
        }
        if p != c {
            for k in c..n {
                a.swap(p * n + k, c * n + k);
            }
            b.swap(p, c);
        }
        let (above, below) = a.split_at_mut((c + 1) * n);
        let top = &above[c * n..];
        for (r, row) in below.chunks_exact_mut(n).enumerate() {
            let f = row[c] / pivot;
            if f != 0.0 {
                for (v, t) in row[c..].iter_mut().zip(&top[c..]) {
                    *v -= f * t;
                }
                b[c + 1 + r] -= f * b[c];
            }
        }
    }
    for c in (0..n).rev() {
        let sum: f64 = (c + 1..n).map(|k| a[c * n + k] * b[k]).sum();
        b[c] = (b[c] - sum) / a[c * n + c];
    }
    Ok(())
}

/// The circuit at rest: capacitors carry no current, inductors have no voltage, and every source stands
/// at the start of its wave.
pub fn operating_point(circuit: &Circuit) -> Result<Solution, Error> {
    let mut s = System::new(circuit)?;
    let x = s.rest()?;
    Ok(s.solution(&x, &Moment { time: 0.0, scale: 1.0, rate: 0.0, past: 0.0 }, &[]))
}
