//! What touches what on the board: exact shapes of pads, tracks and vias, the copper that joins each
//! net, ends that lead nowhere, the run of tracks between two pads, and how routed copper follows a
//! change of the schematic (a renamed net, another package). Part of `mech_ecad_model.rs`, no UI.
use std::collections::{BTreeMap, BTreeSet, HashMap};

use super::{Board, BoardPad, Design, Dsu, Netlist, P, Part, Track, Via, dist, pt_seg, seg_seg};

/// Copper as a point, a line or a box, with its rim `r` around it.
#[derive(Clone, Debug, PartialEq)]
pub struct Shape {
    pts: Vec<P>,
    r: f64,
}

impl Shape {
    pub fn line(a: P, b: P, width: f64) -> Shape {
        Shape { pts: vec![a, b], r: width / 2.0 }
    }
    pub fn disc(at: P, size: f64) -> Shape {
        Shape { pts: vec![at], r: size / 2.0 }
    }
    pub fn pad(p: &BoardPad) -> Shape {
        let (x, y) = (p.size[0] / 2.0, p.size[1] / 2.0);
        let at = |dx: f64, dy: f64| [p.at[0] + dx, p.at[1] + dy];
        if !p.round {
            return Shape { pts: vec![at(-x, -y), at(x, -y), at(x, y), at(-x, y)], r: 0.0 };
        }
        // A round pad that is longer than wide is a line with a rim, as its Gerber aperture is.
        let r = x.min(y);
        Shape { pts: vec![at(r - x, r - y), at(x - r, y - r)], r }
    }
    fn edges(&self) -> Vec<(P, P)> {
        match self.pts.as_slice() {
            [] => Vec::new(),
            [a] => vec![(*a, *a)],
            [a, b] => vec![(*a, *b)],
            v => v.iter().copied().zip(v.iter().copied().cycle().skip(1)).collect(),
        }
    }
    /// Whether a point is inside the box of its points (a line has no inside).
    fn holds(&self, q: P) -> bool {
        self.pts.len() > 2 && self.edges().iter().all(|(a, b)| (b[0] - a[0]) * (q[1] - a[1]) - (b[1] - a[1]) * (q[0] - a[0]) >= 0.0)
    }
    /// The gap to another shape; zero or less when they touch.
    pub fn gap(&self, o: &Shape) -> f64 {
        let inside = o.pts.first().is_some_and(|q| self.holds(*q)) || self.pts.first().is_some_and(|q| o.holds(*q));
        let theirs = o.edges();
        let apart = if inside {
            0.0
        } else {
            self.edges().iter().flat_map(|(a, b)| theirs.iter().map(move |(c, d)| seg_seg(*a, *b, *c, *d))).fold(f64::INFINITY, f64::min)
        };
        apart - self.r - o.r
    }
    /// Its bounding box.
    fn bounds(&self) -> (P, P) {
        self.pts.iter().fold(([f64::INFINITY; 2], [f64::NEG_INFINITY; 2]), |(lo, hi), p| {
            ([lo[0].min(p[0] - self.r), lo[1].min(p[1] - self.r)], [hi[0].max(p[0] + self.r), hi[1].max(p[1] + self.r)])
        })
    }
    /// How far it stays inside the board; below zero it hangs over the edge.
    fn inside_board(&self, outline: &[P]) -> f64 {
        let out = |q: &P| {
            outline.iter().zip(outline.iter().cycle().skip(1)).any(|(a, b)| (b[0] - a[0]) * (q[1] - a[1]) - (b[1] - a[1]) * (q[0] - a[0]) < -1e-9)
        };
        let rim = outline.iter().zip(outline.iter().cycle().skip(1));
        let near = |q: &P| rim.clone().map(|(a, b)| pt_seg(*q, *a, *b)).fold(f64::INFINITY, f64::min);
        // The outline is convex, so the point farthest out is one of the shape's own.
        self.pts.iter().map(|q| if out(q) { -near(q) } else { near(q) }).fold(f64::INFINITY, f64::min) - self.r
    }
}

/// A piece of copper for the clearance check.
pub struct Piece {
    pub shape: Shape,
    /// Layers it is on: 1 top, 2 bottom, 3 both.
    pub layers: u8,
    pub net: String,
    pub what: String,
    /// Its place among the pads, for one that is a pad.
    pad: Option<usize>,
}

pub fn on_layer(pad: &BoardPad, layer: u8) -> bool {
    pad.drill > 0.0 || pad.top == (layer == 0)
}

fn track_shape(t: &Track) -> Shape {
    Shape::line(t.a, t.b, t.width)
}

/// Where a pour of a net has copper: a map of the board in small squares, each with its piece's number.
struct Pour {
    layer: u8,
    step: f64,
    wide: usize,
    piece: Vec<u32>,
}

impl Pour {
    const NONE: u32 = u32::MAX;
    fn at(&self, p: P) -> Option<u32> {
        let (x, y) = ((p[0] / self.step).floor(), (p[1] / self.step).floor());
        if x < 0.0 || y < 0.0 || x as usize >= self.wide {
            return None;
        }
        self.piece.get(y as usize * self.wide + x as usize).copied().filter(|k| *k != Self::NONE)
    }
    /// The pieces a shape of the same net stands on.
    fn under(&self, s: &Shape) -> BTreeSet<u32> {
        let (lo, hi) = s.bounds();
        let mut out = BTreeSet::new();
        let count = |a: f64, b: f64| ((b - a) / self.step).ceil().clamp(1.0, 4000.0) as usize;
        for j in 0..=count(lo[1], hi[1]) {
            for i in 0..=count(lo[0], hi[0]) {
                let q = [(lo[0] + i as f64 * self.step).min(hi[0]), (lo[1] + j as f64 * self.step).min(hi[1])];
                if s.gap(&Shape::disc(q, 0.0)) <= 0.0 {
                    out.extend(self.at(q));
                }
            }
        }
        out
    }
}

impl Board {
    /// The outline drawn in by `by` on every side.
    pub fn inset(&self, by: f64) -> Vec<P> {
        let small = Board {
            width: (self.width - 2.0 * by).max(0.0),
            height: (self.height - 2.0 * by).max(0.0),
            corner: (self.corner - by).max(0.0),
            thickness: self.thickness,
            pours: Vec::new(),
        };
        small.outline().iter().map(|p| [p[0] + by, p[1] + by]).collect()
    }
}

impl Design {
    /// All the copper on the board: the pads first, then tracks and vias.
    pub fn copper(&self, pads: &[BoardPad]) -> Vec<Piece> {
        let mut out: Vec<Piece> = pads
            .iter()
            .enumerate()
            .map(|(i, p)| Piece {
                shape: Shape::pad(p),
                layers: if p.drill > 0.0 { 3 } else { 2 - u8::from(p.top) },
                net: p.net.clone(),
                what: format!("{} pad {}", self.parts.get(p.part).map_or("", |x| &x.refdes), p.num),
                pad: Some(i),
            })
            .collect();
        let named = |what: &str, net: &str| format!("{what} {}", if net.is_empty() { "(no net)" } else { net });
        out.extend(self.tracks.iter().map(|t| Piece {
            shape: track_shape(t),
            layers: 1 << t.layer.min(1),
            net: t.net.clone(),
            what: named("track", &t.net),
            pad: None,
        }));
        out.extend(self.vias.iter().map(|v| Piece {
            shape: Shape::disc(v.at, v.size),
            layers: 3,
            net: v.net.clone(),
            what: named("via", &v.net),
            pad: None,
        }));
        out
    }

    /// Copper of different nets that touches or comes too near, and copper too near the board's edge.
    pub fn check_copper(&self, pads: &[BoardPad], out: &mut Vec<(String, P)>) {
        let cu = self.copper(pads);
        let rule = self.rules.clearance;
        let boxes: Vec<(P, P)> = cu.iter().map(|c| c.shape.bounds()).collect();
        for (i, (a, ba)) in cu.iter().zip(&boxes).enumerate() {
            for (b, bb) in cu.iter().zip(&boxes).skip(i + 1) {
                let far = (0..2).any(|k| ba.0[k] - bb.1[k] > rule || bb.0[k] - ba.1[k] > rule);
                if far || a.layers & b.layers == 0 || (a.net == b.net && !a.net.is_empty()) {
                    continue;
                }
                // Pads that share a number are one terminal.
                if let (Some(x), Some(y)) = (a.pad.and_then(|k| pads.get(k)), b.pad.and_then(|k| pads.get(k)))
                    && x.part == y.part
                    && x.num == y.num
                {
                    continue;
                }
                let gap = a.shape.gap(&b.shape);
                if gap + 1e-6 >= rule {
                    continue;
                }
                let mid = |k: usize| (ba.0[k].max(bb.0[k]) + ba.1[k].min(bb.1[k])) / 2.0;
                let text = if gap <= 1e-6 && !a.net.is_empty() && !b.net.is_empty() {
                    format!("short: {} and {} touch ({} and {})", a.what, b.what, a.net, b.net)
                } else {
                    format!("{} and {} are {:.2} mm apart (rule {rule:.2})", a.what, b.what, gap.max(0.0))
                };
                out.push((text, [mid(0), mid(1)]));
            }
        }
        let outline = self.board.outline();
        for (c, b) in cu.iter().zip(&boxes) {
            let edge = c.shape.inside_board(&outline);
            if edge + 1e-6 < self.rules.edge {
                let at = [(b.0[0] + b.1[0]) / 2.0, (b.0[1] + b.1[1]) / 2.0];
                let text = if edge < 0.0 {
                    format!("{} hangs over the board edge", c.what)
                } else {
                    format!("{} is {edge:.2} mm from the board edge (rule {:.2})", c.what, self.rules.edge)
                };
                out.push((text, at));
            }
        }
    }

    /// Copper islands of one net: pad index → island. Pads are joined by tracks, vias and pours;
    /// `cut` works out which parts of a pour hang together, else a pour is taken as one piece.
    pub fn islands(&self, pads: &[BoardPad], net: &str, cut: bool) -> HashMap<usize, usize> {
        let mine: Vec<usize> = (0..pads.len()).filter(|i| pads.get(*i).is_some_and(|p| p.net == net)).collect();
        // Everything of the net: its middle line (what must reach the other copper), its whole shape, its layers.
        let mut cu: Vec<(Shape, Shape, u8)> = Vec::new();
        for p in mine.iter().filter_map(|i| pads.get(*i)) {
            let s = Shape::pad(p);
            cu.push((s.clone(), s, if p.drill > 0.0 { 3 } else { 2 - u8::from(p.top) }));
        }
        for t in self.tracks.iter().filter(|t| t.net == net) {
            cu.push((Shape::line(t.a, t.b, 0.0), track_shape(t), 1 << t.layer.min(1)));
        }
        for v in self.vias.iter().filter(|v| v.net == net) {
            cu.push((Shape::disc(v.at, 0.0), Shape::disc(v.at, v.size), 3));
        }
        let mut d = Dsu::new(cu.len());
        for i in 0..cu.len() {
            for j in i + 1..cu.len() {
                let (a, b) = (&cu[i], &cu[j]);
                if a.2 & b.2 != 0 && (a.0.gap(&b.1) <= 1e-6 || b.0.gap(&a.1) <= 1e-6) {
                    d.union(i, j);
                }
            }
        }
        for (_, layer) in self.board.pours.iter().filter(|(n, _)| n == net) {
            let on = |k: &usize| cu.get(*k).is_some_and(|c| c.2 & (1 << (*layer).min(1)) != 0);
            let mut first: HashMap<u32, usize> = HashMap::new();
            let pour = cut.then(|| self.pour(pads, net, *layer));
            for k in (0..cu.len()).filter(on) {
                for piece in pour.as_ref().map_or_else(|| BTreeSet::from([0]), |m| m.under(&cu[k].1)) {
                    let other = *first.entry(piece).or_insert(k);
                    d.union(k, other);
                }
            }
        }
        mine.iter().enumerate().map(|(k, i)| (*i, d.find(k))).collect()
    }

    /// A pour as it comes out of the fabrication files: the board inside its edge, less the clearance
    /// around other nets' copper, split into the pieces that hang together.
    fn pour(&self, pads: &[BoardPad], net: &str, layer: u8) -> Pour {
        let (w, h) = (self.board.width.clamp(1.0, 2000.0), self.board.height.clamp(1.0, 2000.0));
        let step = (w * h / 1.5e6).sqrt().max(0.1);
        let (wide, high) = ((w / step).ceil() as usize, (h / step).ceil() as usize);
        let mut m = Pour { layer, step, wide, piece: vec![0; wide * high] };
        let middle = |i: usize, j: usize| Shape::disc([(i as f64 + 0.5) * step, (j as f64 + 0.5) * step], 0.0);
        let rim = self.board.inset(self.pour_inset());
        let r = self.board.corner + self.pour_inset() + step;
        for j in 0..high {
            for i in 0..wide {
                let (x, y) = ((i as f64 + 0.5) * step, (j as f64 + 0.5) * step);
                let side = x.min(w - x).min(y).min(h - y);
                let corner = x.min(w - x) < r && y.min(h - y) < r;
                if side < self.pour_inset() || (corner && middle(i, j).inside_board(&rim) < 0.0) {
                    m.piece[j * wide + i] = Pour::NONE;
                }
            }
        }
        for c in self.copper(pads).iter().filter(|c| c.net != net && c.layers & (1 << m.layer.min(1)) != 0) {
            let (lo, hi) = c.shape.bounds();
            let cell = |v: f64, n: usize| ((v / step).floor().max(0.0) as usize).min(n);
            let gap = self.rules.clearance;
            for j in cell(lo[1] - gap, high)..(cell(hi[1] + gap, high) + 1).min(high) {
                for i in cell(lo[0] - gap, wide)..(cell(hi[0] + gap, wide) + 1).min(wide) {
                    if c.shape.gap(&middle(i, j)) < gap {
                        m.piece[j * wide + i] = Pour::NONE;
                    }
                }
            }
        }
        let mut next = 1;
        let mut todo = Vec::new();
        for k in 0..m.piece.len() {
            if m.piece[k] != 0 {
                continue;
            }
            m.piece[k] = next;
            todo.push(k);
            while let Some(c) = todo.pop() {
                let (i, j) = (c % wide, c / wide);
                let around = [(i > 0).then(|| c - 1), (i + 1 < wide).then(|| c + 1), (j > 0).then(|| c - wide), (j + 1 < high).then(|| c + wide)];
                for n in around.into_iter().flatten() {
                    if m.piece[n] == 0 {
                        m.piece[n] = next;
                        todo.push(n);
                    }
                }
            }
            next += 1;
        }
        m
    }

    /// How far a pour stays from the board's edge.
    pub fn pour_inset(&self) -> f64 {
        self.rules.edge + 0.2
    }

    fn poured(&self, net: &str, layer: u8) -> bool {
        self.board.pours.iter().any(|(n, l)| n == net && *l == layer)
    }

    /// Whether a track's end at `p` reaches a pad, a via, another track or a pour of its net.
    fn anchored(&self, pads: &[BoardPad], of: usize, p: P) -> bool {
        let Some(t) = self.tracks.get(of) else { return false };
        let end = Shape::disc(p, 0.0);
        pads.iter().any(|q| q.net == t.net && on_layer(q, t.layer) && Shape::pad(q).gap(&end) <= 1e-6)
            || self.vias.iter().any(|v| v.net == t.net && dist(v.at, p) <= v.size / 2.0)
            || self.tracks.iter().enumerate().any(|(k, u)| k != of && u.net == t.net && u.layer == t.layer && track_shape(u).gap(&end) <= 1e-6)
            || self.poured(&t.net, t.layer)
    }

    /// Copper that no longer belongs to anything: track ends that reach nothing, tracks and vias of a
    /// net the schematic does not have, vias on their own.
    pub fn loose_ends(&self, nl: &Netlist, pads: &[BoardPad]) -> Vec<(String, P)> {
        let mut out = Vec::new();
        for (k, t) in self.tracks.iter().enumerate() {
            let mid = [(t.a[0] + t.b[0]) / 2.0, (t.a[1] + t.b[1]) / 2.0];
            if t.net.is_empty() {
                continue;
            }
            if !nl.nets.contains_key(&t.net) {
                out.push((format!("track on {}: the schematic no longer has that net", t.net), mid));
                continue;
            }
            for p in [t.a, t.b] {
                if !self.anchored(pads, k, p) {
                    out.push((format!("track on {} is disconnected: this end reaches nothing", t.net), p));
                }
            }
        }
        for v in &self.vias {
            let s = Shape::disc(v.at, v.size);
            let tracks = self.tracks.iter().filter(|t| t.net == v.net && track_shape(t).gap(&s) <= 0.0).count();
            let held = pads.iter().any(|p| p.net == v.net && Shape::pad(p).gap(&s) <= 0.0) || self.poured(&v.net, 0) || self.poured(&v.net, 1);
            if !v.net.is_empty() && !nl.nets.contains_key(&v.net) {
                out.push((format!("via on {}: the schematic no longer has that net", v.net), v.at));
            } else if tracks == 0 && !held {
                out.push((format!("via {} is disconnected: nothing reaches it", v.net), v.at));
            } else if tracks == 1 && !held {
                out.push((format!("via {} is disconnected: only one track reaches it", v.net), v.at));
            }
        }
        out
    }

    /// The whole connection a track belongs to, up to the pads or the branches at its ends: its tracks,
    /// its vias and the two ends (each with its layer).
    pub fn connection(&self, pads: &[BoardPad], track: usize) -> (Vec<usize>, Vec<usize>, [(P, u8); 2]) {
        let Some(first) = self.tracks.get(track) else { return (Vec::new(), Vec::new(), [([0.0; 2], 0); 2]) };
        let (mut tracks, mut vias) = (vec![track], Vec::new());
        let mut ends = [(first.a, first.layer), (first.b, first.layer)];
        for end in &mut ends {
            loop {
                let (p, layer) = *end;
                let here = Shape::disc(p, 0.0);
                if pads.iter().any(|q| q.net == first.net && on_layer(q, layer) && Shape::pad(q).gap(&here) <= 1e-6) {
                    break;
                }
                let via = self.vias.iter().position(|v| v.net == first.net && dist(v.at, p) <= v.size / 2.0);
                let next: Vec<usize> = (0..self.tracks.len())
                    .filter(|k| {
                        let u = &self.tracks[*k];
                        !tracks.contains(k) && u.net == first.net && (u.layer == layer || via.is_some()) && track_shape(u).gap(&here) <= 1e-6
                    })
                    .collect();
                let [k] = next.as_slice() else { break };
                let u = &self.tracks[*k];
                let (from, to) = if dist(u.a, p) <= dist(u.b, p) { (u.a, u.b) } else { (u.b, u.a) };
                // Ending on the middle of a track is a branch: that track is another connection.
                if dist(from, p) > u.width.max(0.05) && via.is_none_or(|v| dist(self.vias[v].at, from) > self.vias[v].size / 2.0) {
                    break;
                }
                if let Some(v) = via.filter(|v| !vias.contains(v)) {
                    vias.push(v);
                }
                tracks.push(*k);
                *end = (to, u.layer);
            }
        }
        (tracks, vias, ends)
    }

    /// Take a connection off the board.
    pub fn remove_copper(&mut self, tracks: &[usize], vias: &[usize]) {
        let mut k = 0;
        self.tracks.retain(|_| {
            k += 1;
            !tracks.contains(&(k - 1))
        });
        let mut k = 0;
        self.vias.retain(|_| {
            k += 1;
            !vias.contains(&(k - 1))
        });
    }

    // ---------------------------------------------------------------------------------- the schematic changes

    /// Routed copper follows its net when the schematic gives the net another name (a part renamed, a
    /// label added, a pin with another number). `before` is the design before the change.
    pub fn carry_nets(&mut self, before: &Design) {
        if (self.tracks.is_empty() && self.vias.is_empty() && self.board.pours.is_empty())
            || (self.parts == before.parts && self.wires == before.wires && self.labels == before.labels)
        {
            return;
        }
        let (old, new) = (before.netlist(), self.netlist());
        // Which part is which: parts are only added at the end and taken out one at a time.
        let same = |a: &Part, b: &Part| a == b || (a.refdes == b.refdes && a.lib == b.lib && a.at == b.at);
        let level = before.parts.len() == self.parts.len();
        let mut now: Vec<Option<usize>> = Vec::new();
        let mut j = 0;
        for a in &before.parts {
            let hit = if level { Some(j) } else { (j..self.parts.len()).find(|k| self.parts.get(*k).is_some_and(|b| same(a, b))) };
            now.push(hit);
            j = hit.map_or(j, |k| k + 1);
        }
        let mut votes: BTreeMap<&String, BTreeMap<&String, usize>> = BTreeMap::new();
        for ((i, num), net) in &old.of_pin {
            let (Some(a), Some(k)) = (before.parts.get(*i), now.get(*i).copied().flatten()) else { continue };
            let Some(b) = self.parts.get(k) else { continue };
            let num = if a.footprint == b.footprint { num.clone() } else { b.slot(&a.name_of(num), num) };
            if let Some(n) = new.of_pin.get(&(k, num)) {
                *votes.entry(net).or_default().entry(n).or_default() += 1;
            }
        }
        let to: HashMap<String, String> = votes
            .into_iter()
            .filter_map(|(net, v)| {
                let most = v.values().copied().max()?;
                let keeps = v.get(net).is_some_and(|n| *n == most);
                let name = if keeps { net } else { v.iter().find(|(_, n)| **n == most)?.0 };
                (name != net).then(|| (net.clone(), name.clone()))
            })
            .collect();
        let nets = self.tracks.iter_mut().map(|t| &mut t.net).chain(self.vias.iter_mut().map(|v| &mut v.net));
        for net in nets.chain(self.board.pours.iter_mut().map(|p| &mut p.0)) {
            if let Some(n) = to.get(net) {
                net.clone_from(n);
            }
        }
    }

    /// Give a part another package. Its wires, labels and power symbols follow the pins by name, and
    /// routed copper keeps its nets. `extra` are pins the new package adds. Returns what could not follow,
    /// one line each.
    pub fn change_package(&mut self, i: usize, name: &str, extra: &[String]) -> Vec<String> {
        let before = self.clone();
        // A pin's name, which one of that name it is, and where it is.
        let pins = |p: &Part| -> Vec<((String, usize), P)> {
            let mut seen: HashMap<String, usize> = HashMap::new();
            let count = |n: String, seen: &mut HashMap<String, usize>| {
                let k = seen.entry(n.clone()).or_default();
                *k += 1;
                (n, *k)
            };
            p.sch_pins().into_iter().map(|(num, off, _)| (count(p.name_of(&num), &mut seen), p.place(off))).collect()
        };
        let Some(part) = self.parts.get_mut(i) else { return Vec::new() };
        if part.footprint == name {
            return Vec::new();
        }
        let old = pins(part);
        part.set_footprint(name);
        part.pins.extend_from_slice(extra);
        let new: HashMap<(String, usize), P> = pins(part).into_iter().collect();
        let moved: Vec<(P, P)> = old.iter().filter_map(|(k, a)| new.get(k).filter(|b| dist(*a, **b) > 1e-6).map(|b| (*a, *b))).collect();
        let follow = |p: &mut P| {
            if let Some((_, to)) = moved.iter().find(|(from, _)| dist(*from, *p) < 0.01) {
                *p = *to;
            }
        };
        for w in &mut self.wires {
            follow(&mut w.a);
            follow(&mut w.b);
        }
        for l in &mut self.labels {
            follow(&mut l.at);
        }
        for p in self.parts.iter_mut().filter(|p| p.is_power()) {
            follow(&mut p.at);
        }
        self.wires.retain(|w| dist(w.a, w.b) > 1e-6);
        // Did every pin keep its company?
        let company = |d: &Design, nl: &Netlist| -> BTreeMap<(String, usize), BTreeSet<(usize, String)>> {
            let Some(p) = d.parts.get(i) else { return BTreeMap::new() };
            let others = |net: &String| -> BTreeSet<(usize, String)> {
                nl.nets.get(net).into_iter().flatten().filter_map(|(k, num)| d.parts.get(*k).map(|q| (*k, q.name_of(num)))).collect()
            };
            let mut seen: HashMap<String, usize> = HashMap::new();
            p.sch_pins()
                .into_iter()
                .filter_map(|(num, _, _)| {
                    let name = p.name_of(&num);
                    let k = seen.entry(name.clone()).or_default();
                    *k += 1;
                    let net = nl.of_pin.get(&(i, num))?;
                    let mut with = others(net);
                    if let Some(rails) = nl.rails.get(net) {
                        with.extend(rails.iter().map(|r| (usize::MAX, r.clone())));
                    }
                    Some(((name, *k), with))
                })
                .collect()
        };
        let (was, is) = (company(&before, &before.netlist()), company(self, &self.netlist()));
        let refdes = before.parts.get(i).map(|p| p.refdes.clone()).unwrap_or_default();
        let mut out = Vec::new();
        for (k, with) in &was {
            if !new.contains_key(k) {
                out.push(format!("{refdes} has no pin {} in this package; it was connected", k.0));
            } else if is.get(k) != Some(with) {
                out.push(format!("{refdes} pin {}: its connections changed, check its wires", k.0));
            }
        }
        out.extend(is.keys().filter(|k| !was.contains_key(*k)).map(|k| format!("{refdes} pin {} is newly connected, check its wires", k.0)));
        self.carry_nets(&before);
        out
    }

    /// Symbol pins that have no pad in the part's footprint: they would be left off the board.
    pub fn pins_without_pads(&self) -> Vec<String> {
        let mut out = Vec::new();
        for p in self.parts.iter().filter(|p| p.is_real()) {
            let Some(f) = self.fp(&p.footprint) else { continue };
            for (num, _, _) in p.sch_pins() {
                if !f.pads.iter().any(|q| q.num == num) {
                    out.push(format!("{} pin {num} ({}) has no pad in {}", p.refdes, p.name_of(&num), p.footprint));
                }
            }
        }
        out
    }
}

/// The corner of a route from `a` to `b`: 45° first, then straight. None when it is straight already.
pub fn corner(a: P, b: P) -> Option<P> {
    let (dx, dy) = (b[0] - a[0], b[1] - a[1]);
    let d = dx.abs().min(dy.abs());
    if d < 1e-6 || (dx.abs() - dy.abs()).abs() < 1e-6 { None } else { Some([a[0] + d * dx.signum(), a[1] + d * dy.signum()]) }
}

/// The point of a track nearest to `p`: its end when that is near, so that corners meet.
pub fn on_track(t: &Track, p: P) -> P {
    let near = if dist(t.a, p) <= dist(t.b, p) { t.a } else { t.b };
    if dist(near, p) <= t.width.max(0.4) {
        return near;
    }
    let (dx, dy) = (t.b[0] - t.a[0], t.b[1] - t.a[1]);
    let len2 = (dx * dx + dy * dy).max(1e-12);
    let k = (((p[0] - t.a[0]) * dx + (p[1] - t.a[1]) * dy) / len2).clamp(0.0, 1.0);
    [t.a[0] + k * dx, t.a[1] + k * dy]
}

/// Whether a via stands at `p` already.
pub fn via_at(vias: &[Via], p: P) -> bool {
    vias.iter().any(|v| dist(v.at, p) < v.size / 2.0)
}

#[cfg(test)]
#[path = "mech_ecad_copper_tests.rs"]
mod tests;
