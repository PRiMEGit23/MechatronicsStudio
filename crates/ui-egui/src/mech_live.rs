//! The Live panel: the boards placed in the design, powered and running, with their LEDs lit as on
//! the real boards.
//!
//! Each board from the parts library carries its indicator LEDs as bodies named "LED <label>" and,
//! in the library's `indicators.json`, what lights each one (power, a firmware pin, serial traffic,
//! SBC activity and heartbeat, Ethernet, charging, GPS fix, a relay's input …). Powering the design
//! lights them; a controller or SBC runs its program (an Arduino sketch, a MicroPython or
//! CircuitPython script, or a Raspberry Pi Python program, in `workbench.live`) at real speed, and
//! its pins light its LEDs and, through the connections drawn here, the modules wired to them (a
//! relay's IN1 LED follows the Arduino pin wired to it). Lit LEDs are shown by a transient colour on
//! their bodies ([`State::colour`]): the design and its undo history are never touched.
use std::collections::{BTreeMap, HashMap, VecDeque};
use std::path::PathBuf;

use serde_json::{Value, json};

use crate::SolveApp;
use crate::ui_kit;

// ------------------------------------------------------------------------------------------ state

#[derive(Default)]
pub struct State {
    /// Lit LED bodies and their colours; [`look_generation`] changes whenever this does.
    looks: HashMap<String, [u8; 3]>,
    generation: u64,
    catalog: Option<HashMap<String, Value>>,
    boards: Vec<Board>,
    scanned: bool,
    powered: bool,
    started: Option<web_time::Instant>,
    network: bool,
    gps_fix: bool,
    charger: bool,
    battery: f32,
    last_frame: Option<web_time::Instant>,
    links: Vec<Link>,
    picked: Option<usize>,
    link_a: (usize, usize),
    link_b: (usize, usize),
    input_pin: usize,
    send_text: String,
    status: (String, bool),
    loaded_for: Option<String>,
}

struct Board {
    component: String,
    info: Value,
    leds: Vec<Led>,
    program: String,
    proc: Option<Proc>,
    /// Firmware pins by key: 0/1 digital, 0..1 PWM.
    pins: HashMap<String, f32>,
    rgb: HashMap<String, [u8; 3]>,
    matrix: Option<Vec<Vec<u8>>>,
    /// The levels on this board's own pins by label, from the connections.
    inputs: HashMap<String, f32>,
    /// What this board was last told about its input pins (key -> level), to send only changes.
    told: HashMap<String, i32>,
    sensor: bool,
    tx_until: Option<web_time::Instant>,
    rx_until: Option<web_time::Instant>,
    serial: VecDeque<String>,
    servo: BTreeMap<String, i64>,
    error: String,
    running: bool,
}

struct Led {
    body: String,
    lit: [u8; 3],
    drive: Drive,
}

#[derive(Clone)]
enum Drive {
    Power,
    Pin(String, bool),
    Rgb(String),
    Rgb3([String; 3], bool),
    Tx,
    Rx,
    Act,
    Heartbeat,
    EthLink,
    EthAct,
    Charge,
    Full,
    Level(u8),
    Pps,
    Netlight,
    Blink(u32, u32),
    Input(String, bool),
    Sensor,
    Matrix(usize, usize),
}

#[derive(Clone, serde::Serialize, serde::Deserialize)]
struct Link {
    a: String,
    pin_a: String,
    b: String,
    pin_b: String,
}

impl State {
    /// The colour a body is lit in right now, if the Live simulation lights it.
    pub fn colour(&self, body: &str) -> Option<[u8; 3]> {
        if self.looks.is_empty() { None } else { self.looks.get(body).copied() }
    }
    pub fn look_generation(&self) -> u64 {
        self.generation
    }
}

/// Mixes a lit body's colour into its appearance key, so the viewport resolves it again.
pub(crate) fn mix_key(app: &SolveApp, body: &str, key: u64) -> u64 {
    match app.mechatronics.ui.live.colour(body) {
        Some([r, g, b]) => key ^ (0x9e37_79b9_7f4a_7c15u64.wrapping_mul(1 + ((r as u64) << 16 | (g as u64) << 8 | b as u64))),
        None => key,
    }
}

fn st(app: &mut SolveApp) -> &mut State {
    &mut app.mechatronics.ui.live
}

fn run(app: &mut SolveApp, command: &str, params: Value) -> Result<Value, String> {
    crate::control::execute(app, command, params)
}

fn say(app: &mut SolveApp, text: impl Into<String>, bad: bool) {
    st(app).status = (text.into(), bad);
}

fn hex(s: &str) -> [u8; 3] {
    let s = s.trim_start_matches('#');
    let v = u32::from_str_radix(s, 16).unwrap_or(0xffffff);
    [(v >> 16) as u8, (v >> 8) as u8, v as u8]
}

fn parse_drive(s: &str) -> Option<Drive> {
    let (kind, rest) = s.split_once(':').unwrap_or((s, ""));
    let low = rest.ends_with('!');
    let rest = rest.trim_end_matches('!');
    Some(match kind {
        "power" => Drive::Power,
        "pin" => Drive::Pin(rest.to_owned(), low),
        "rgb" => Drive::Rgb(rest.to_owned()),
        "rgb3" => {
            let p: Vec<&str> = rest.split(',').collect();
            if p.len() != 3 {
                return None;
            }
            Drive::Rgb3([p[0].to_owned(), p[1].to_owned(), p[2].to_owned()], low)
        }
        "tx" => Drive::Tx,
        "rx" => Drive::Rx,
        "act" => Drive::Act,
        "heartbeat" => Drive::Heartbeat,
        "eth_link" => Drive::EthLink,
        "eth_act" => Drive::EthAct,
        "charge" => Drive::Charge,
        "full" => Drive::Full,
        "level" => Drive::Level(rest.parse().ok()?),
        "pps" => Drive::Pps,
        "netlight" => Drive::Netlight,
        "blink" => {
            let (a, b) = rest.split_once(':')?;
            Drive::Blink(a.parse().ok()?, b.parse().ok()?)
        }
        "input" => Drive::Input(rest.to_owned(), low),
        "sensor" => Drive::Sensor,
        "matrix" => {
            let (r, c) = rest.split_once(':')?;
            Drive::Matrix(r.parse().ok()?, c.parse().ok()?)
        }
        _ => return None,
    })
}

// ------------------------------------------------------------------------------------------ processes

#[cfg(not(target_arch = "wasm32"))]
struct Proc {
    child: std::process::Child,
    stdin: Option<std::process::ChildStdin>,
    rx: std::sync::mpsc::Receiver<Value>,
}

#[cfg(target_arch = "wasm32")]
struct Proc;

#[cfg(not(target_arch = "wasm32"))]
impl Proc {
    fn start(program: &std::path::Path, info: &Value, tag: usize) -> Result<Proc, String> {
        use std::io::BufRead;
        let bundle = crate::mechatronics::bundle_dir().ok_or("the engineering engine is not installed")?;
        let py = crate::mechatronics::python(&bundle, false);
        let board_file = std::env::temp_dir().join(format!("mech-live-board-{tag}.json"));
        std::fs::write(&board_file, info.to_string()).map_err(|e| e.to_string())?;
        let mut cmd = std::process::Command::new(&py);
        cmd.arg("-m").arg("workbench.live").arg(program).arg("--board").arg(&board_file).current_dir(bundle.join("app"));
        cmd.stdin(std::process::Stdio::piped()).stdout(std::process::Stdio::piped()).stderr(std::process::Stdio::null());
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            cmd.creation_flags(0x0800_0000);
        }
        let mut child = cmd.spawn().map_err(|e| format!("{}: {e}", py.display()))?;
        let out = child.stdout.take().ok_or("no output from the runtime")?;
        let stdin = child.stdin.take();
        let (tx, rx) = std::sync::mpsc::channel();
        std::thread::Builder::new()
            .name("live-board".into())
            .spawn(move || {
                for line in std::io::BufReader::new(out).lines() {
                    let Ok(line) = line else { break };
                    if let Ok(v) = serde_json::from_str::<Value>(&line)
                        && tx.send(v).is_err()
                    {
                        break;
                    }
                }
            })
            .map_err(|e| e.to_string())?;
        Ok(Proc { child, stdin, rx })
    }
    fn send(&mut self, v: Value) {
        use std::io::Write;
        if let Some(s) = self.stdin.as_mut() {
            let _ = writeln!(s, "{v}");
            let _ = s.flush();
        }
    }
    fn poll(&mut self) -> Vec<Value> {
        let mut out = Vec::new();
        while let Ok(v) = self.rx.try_recv() {
            out.push(v);
            if out.len() > 4000 {
                break;
            }
        }
        out
    }
    fn stop(mut self) {
        self.send(json!({"stop": true}));
    }
}

#[cfg(not(target_arch = "wasm32"))]
impl Drop for Proc {
    fn drop(&mut self) {
        let _ = self.child.kill();
        let _ = self.child.wait();
    }
}

#[cfg(target_arch = "wasm32")]
impl Proc {
    fn start(_: &std::path::Path, _: &Value, _: usize) -> Result<Proc, String> {
        Err("programs run in the desktop app".into())
    }
    fn send(&mut self, _: Value) {}
    fn poll(&mut self) -> Vec<Value> {
        Vec::new()
    }
    fn stop(self) {}
}

// ------------------------------------------------------------------------------------------ the design's boards

fn catalog_path() -> Option<PathBuf> {
    if let Some(d) = crate::mechatronics::parts_folder() {
        let f = d.join("indicators.json");
        if f.is_file() {
            return Some(f);
        }
    }
    let home = std::env::var_os(if cfg!(windows) { "USERPROFILE" } else { "HOME" })?;
    let f = PathBuf::from(home).join("mstudio-team").join("library").join("indicators.json");
    f.is_file().then_some(f)
}

fn strip_copy(name: &str) -> &str {
    // "Arduino Uno R3 (2)" or "LED L (3)" -> without the copy number
    if let Some(i) = name.rfind(" (")
        && name.ends_with(')')
        && name[i + 2..name.len() - 1].chars().all(|c| c.is_ascii_digit())
    {
        return &name[..i];
    }
    name
}

fn scan(app: &mut SolveApp) {
    let s = st(app);
    for b in s.boards.drain(..) {
        if let Some(p) = b.proc {
            p.stop();
        }
    }
    s.scanned = true;
    if s.catalog.is_none() {
        s.catalog =
            catalog_path().and_then(|f| std::fs::read_to_string(f).ok()).and_then(|t| serde_json::from_str::<HashMap<String, Value>>(&t).ok());
    }
    if st(app).catalog.is_none() {
        return say(app, "The boards' indicator data is not installed (the parts library's indicators.json).", true);
    }
    let list = match run(app, "component.list", json!({"compact": true, "bodies": true})) {
        Ok(v) => v,
        Err(e) => return say(app, format!("Could not read the design: {e}"), true),
    };
    let saved = load_saved(app);
    let s = st(app);
    let Some(cat) = s.catalog.as_ref() else { return };
    let mut boards = Vec::new();
    for c in list["components"].as_array().into_iter().flatten() {
        let name = c["name"].as_str().unwrap_or("");
        let base = strip_copy(name);
        let Some(info) = cat.get(name).or_else(|| cat.get(base)) else { continue };
        let bodies: Vec<String> = c["bodies"].as_array().into_iter().flatten().filter_map(|b| b.as_str().map(str::to_owned)).collect();
        let mut leds = Vec::new();
        for l in info["leds"].as_array().into_iter().flatten() {
            let want = l["body"].as_str().unwrap_or("");
            let Some(drive) = l["drive"].as_str().and_then(parse_drive) else { continue };
            if let Some(body) = bodies.iter().find(|b| strip_copy(b) == want) {
                leds.push(Led { body: body.clone(), lit: hex(l["lit"].as_str().unwrap_or("#ffffff")), drive });
            }
        }
        let program = saved.get("programs").and_then(|p| p.get(name)).and_then(Value::as_str).unwrap_or("").to_owned();
        boards.push(Board {
            component: name.to_owned(),
            info: info.clone(),
            leds,
            program,
            proc: None,
            pins: HashMap::new(),
            rgb: HashMap::new(),
            matrix: None,
            inputs: HashMap::new(),
            told: HashMap::new(),
            sensor: false,
            tx_until: None,
            rx_until: None,
            serial: VecDeque::new(),
            servo: BTreeMap::new(),
            error: String::new(),
            running: false,
        });
    }
    s.links = saved.get("links").and_then(|l| serde_json::from_value::<Vec<Link>>(l.clone()).ok()).unwrap_or_default();
    let n = boards.len();
    let leds: usize = boards.iter().map(|b| b.leds.len()).sum();
    s.boards = boards;
    s.picked = if n > 0 { Some(s.picked.unwrap_or(0).min(n - 1)) } else { None };
    if n == 0 {
        say(app, "No boards from the parts library in this design. Insert boards from Parts, then Rescan.", false);
    } else {
        say(app, format!("{n} board{} with {leds} indicator LEDs.", if n == 1 { "" } else { "s" }), false);
    }
}

fn design_key(app: &SolveApp) -> String {
    let name: String = app.session.doc.name.chars().map(|c| if c.is_alphanumeric() || c == '-' || c == '_' { c } else { '_' }).collect();
    if name.is_empty() { "design".into() } else { name }
}

fn saved_file(app: &SolveApp) -> PathBuf {
    let home = std::env::var_os(if cfg!(windows) { "USERPROFILE" } else { "HOME" }).map(PathBuf::from).unwrap_or_default();
    home.join("mstudio-team").join("live").join(design_key(app)).join("live.json")
}

fn load_saved(app: &SolveApp) -> Value {
    std::fs::read_to_string(saved_file(app)).ok().and_then(|t| serde_json::from_str(&t).ok()).unwrap_or(json!({}))
}

fn save(app: &mut SolveApp) {
    let f = saved_file(app);
    let s = &app.mechatronics.ui.live;
    let programs: serde_json::Map<String, Value> =
        s.boards.iter().filter(|b| !b.program.is_empty()).map(|b| (b.component.clone(), json!(b.program))).collect();
    let v = json!({"links": s.links, "programs": programs});
    if let Some(d) = f.parent() {
        let _ = std::fs::create_dir_all(d);
    }
    let _ = std::fs::write(f, serde_json::to_string_pretty(&v).unwrap_or_default());
}

// ------------------------------------------------------------------------------------------ running

fn is_controller(b: &Board) -> bool {
    matches!(b.info["kind"].as_str(), Some("mcu") | Some("sbc"))
}

fn demo_program(b: &Board) -> Result<PathBuf, String> {
    let kind = b.info["kind"].as_str().unwrap_or("mcu");
    let rgb = b.leds.iter().find_map(|l| if let Drive::Rgb(k) = &l.drive { Some(k.clone()) } else { None });
    let (file, text) = if kind == "sbc" {
        (
            "demo_pi.py",
            "# Demo: blink GPIO17 (header pin 11) and print, as on a Raspberry Pi\nfrom gpiozero import LED\nfrom time import sleep\n\nled = LED(17)\nn = 0\nwhile True:\n    led.toggle()\n    n += 1\n    print(\"blink\", n)\n    sleep(0.5)\n".to_owned(),
        )
    } else if let Some(pin) = rgb {
        (
            "demo_rgb.ino",
            format!(
                "// Demo: cycle the on-board RGB LED and print over serial\nint n = 0;\nvoid setup() {{ Serial.begin(115200); }}\nvoid loop() {{\n  neopixelWrite({pin}, 40, 0, 0); delay(400);\n  neopixelWrite({pin}, 0, 40, 0); delay(400);\n  neopixelWrite({pin}, 0, 0, 40); delay(400);\n  n++; Serial.print(\"cycle \"); Serial.println(n);\n}}\n"
            ),
        )
    } else {
        (
            "demo_blink.ino",
            "// Demo: Blink the built-in LED and print over serial\nint n = 0;\nvoid setup() {\n  pinMode(LED_BUILTIN, OUTPUT);\n  Serial.begin(9600);\n}\nvoid loop() {\n  digitalWrite(LED_BUILTIN, HIGH);\n  delay(500);\n  digitalWrite(LED_BUILTIN, LOW);\n  delay(500);\n  n++;\n  Serial.print(\"blink \");\n  Serial.println(n);\n}\n".to_owned(),
        )
    };
    let dir = std::env::temp_dir().join("mech-live-demos");
    std::fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
    let f = dir.join(file);
    std::fs::write(&f, text).map_err(|e| e.to_string())?;
    Ok(f)
}

fn start_board(app: &mut SolveApp, i: usize) {
    let s = st(app);
    let Some(b) = s.boards.get_mut(i) else { return };
    if !is_controller(b) {
        return;
    }
    if let Some(p) = b.proc.take() {
        p.stop();
    }
    b.pins.clear();
    b.rgb.clear();
    b.matrix = None;
    b.told.clear();
    b.error.clear();
    let path = if b.program.trim().is_empty() { demo_program(b) } else { Ok(PathBuf::from(b.program.trim())) };
    let path = match path {
        Ok(p) if p.is_file() => p,
        Ok(p) => {
            b.error = format!("{} is not there", p.display());
            return;
        }
        Err(e) => {
            b.error = e;
            return;
        }
    };
    match Proc::start(&path, &b.info, i) {
        Ok(p) => {
            b.proc = Some(p);
            b.running = true;
        }
        Err(e) => b.error = e,
    }
}

fn stop_board(app: &mut SolveApp, i: usize) {
    if let Some(b) = st(app).boards.get_mut(i) {
        if let Some(p) = b.proc.take() {
            p.stop();
        }
        b.running = false;
    }
}

fn power(app: &mut SolveApp, on: bool) {
    if on {
        if !st(app).scanned {
            scan(app);
        }
        let s = st(app);
        s.powered = true;
        s.started = Some(web_time::Instant::now());
        if s.battery <= 0.0 {
            s.battery = 35.0;
            s.charger = true;
        }
        let n = s.boards.len();
        for i in 0..n {
            start_board(app, i);
        }
    } else {
        let n = st(app).boards.len();
        for i in 0..n {
            stop_board(app, i);
        }
        let s = st(app);
        s.powered = false;
        s.started = None;
        for b in s.boards.iter_mut() {
            b.pins.clear();
            b.rgb.clear();
            b.matrix = None;
            b.inputs.clear();
        }
    }
    update_looks(app);
}

/// Read every board's events, carry signals along the connections, and light the LEDs.
fn step(app: &mut SolveApp) {
    let now = web_time::Instant::now();
    let s = st(app);
    if let Some(last) = s.last_frame {
        let dt = now.duration_since(last).as_secs_f32();
        if s.charger && s.battery < 100.0 {
            s.battery = (s.battery + dt * 2.0).min(100.0);
        }
    }
    s.last_frame = Some(now);
    for b in s.boards.iter_mut() {
        let Some(p) = b.proc.as_mut() else { continue };
        for ev in p.poll() {
            let pin = ev["pin"].as_str().unwrap_or("").to_owned();
            match ev["ev"].as_str().unwrap_or("") {
                "pin" | "pwm" => {
                    b.pins.insert(pin, ev["v"].as_f64().unwrap_or(0.0) as f32);
                }
                "rgb" => {
                    let v: Vec<u8> = ev["v"].as_array().into_iter().flatten().map(|x| x.as_u64().unwrap_or(0).min(255) as u8).collect();
                    if v.len() == 3 {
                        b.rgb.insert(pin, [v[0], v[1], v[2]]);
                    }
                }
                "strip" => {
                    if let Some(first) = ev["v"].as_array().and_then(|a| a.first()).and_then(Value::as_array) {
                        let v: Vec<u8> = first.iter().map(|x| x.as_u64().unwrap_or(0).min(255) as u8).collect();
                        if v.len() == 3 {
                            b.rgb.insert(pin, [v[0], v[1], v[2]]);
                        }
                    }
                }
                "matrix" => {
                    b.matrix = ev["v"].as_array().map(|rows| {
                        rows.iter().map(|r| r.as_array().into_iter().flatten().map(|x| x.as_u64().unwrap_or(0).min(9) as u8).collect()).collect()
                    });
                }
                "serial" => {
                    b.tx_until = Some(now + std::time::Duration::from_millis(40));
                    let text = ev["text"].as_str().unwrap_or("");
                    let mut cur = b.serial.pop_back().unwrap_or_default();
                    for ch in text.chars() {
                        if ch == '\n' {
                            b.serial.push_back(std::mem::take(&mut cur));
                        } else if ch != '\r' {
                            cur.push(ch);
                        }
                    }
                    b.serial.push_back(cur);
                    while b.serial.len() > 300 {
                        b.serial.pop_front();
                    }
                }
                "servo" => {
                    b.servo.insert(pin, ev["v"].as_i64().unwrap_or(0));
                }
                "error" => {
                    let line = ev["line"].as_i64().unwrap_or(0);
                    let text = ev["text"].as_str().unwrap_or("");
                    b.error = if line > 0 { format!("Line {line}: {text}") } else { text.to_owned() };
                    b.running = false;
                }
                _ => {}
            }
        }
    }
    carry_signals(s);
    update_looks(app);
}

/// The level each board drives on a pin label, if it drives it.
fn driven(b: &Board, label: &str) -> Option<f32> {
    if is_controller(b) {
        let key = b.info["pins"][label].as_str()?;
        return b.pins.get(key).copied();
    }
    // a sensor module's output follows its trigger
    let out_pin = matches!(label, "OUT" | "DO" | "D0" | "SIG" | "S" | "OUTPUT");
    if out_pin {
        let name = b.info["name"].as_str().unwrap_or("");
        let active_high = name.contains("PIR") || name.contains("TTP223");
        return Some(if b.sensor == active_high { 1.0 } else { 0.0 });
    }
    None
}

fn carry_signals(s: &mut State) {
    let index: HashMap<String, usize> = s.boards.iter().enumerate().map(|(i, b)| (b.component.clone(), i)).collect();
    for b in s.boards.iter_mut() {
        b.inputs.clear();
    }
    let links = s.links.clone();
    for l in &links {
        let (Some(&ia), Some(&ib)) = (index.get(&l.a), index.get(&l.b)) else { continue };
        let va = driven(&s.boards[ia], &l.pin_a);
        let vb = driven(&s.boards[ib], &l.pin_b);
        if let Some(v) = va {
            s.boards[ib].inputs.insert(l.pin_b.clone(), v);
        }
        if let Some(v) = vb {
            s.boards[ia].inputs.insert(l.pin_a.clone(), v);
        }
    }
    // tell each running program about the levels on its input pins
    for b in s.boards.iter_mut() {
        if b.proc.is_none() {
            continue;
        }
        let mut sends = Vec::new();
        for (label, v) in &b.inputs {
            let Some(key) = b.info["pins"][label.as_str()].as_str() else { continue };
            if b.pins.contains_key(key) {
                continue; // its own output
            }
            let lvl = if *v >= 0.5 { 1 } else { 0 };
            if b.told.get(key) != Some(&lvl) {
                sends.push((key.to_owned(), lvl));
            }
        }
        for (key, lvl) in sends {
            b.told.insert(key.clone(), lvl);
            if let Some(p) = b.proc.as_mut() {
                p.send(json!({"pin": key, "v": lvl}));
            }
        }
    }
}

fn pseudo(n: u64) -> u64 {
    let mut x = n.wrapping_mul(0x9E37_79B9_7F4A_7C15);
    x ^= x >> 29;
    x = x.wrapping_mul(0xBF58_476D_1CE4_E5B9);
    x ^ (x >> 32)
}

fn scale(c: [u8; 3], k: f32) -> Option<[u8; 3]> {
    if k <= 0.02 {
        return None;
    }
    // a dim LED still reads as lit: mix towards the unlit tint rather than towards black
    let k = 0.35 + 0.65 * k.min(1.0);
    let base = [232.0, 230.0, 222.0];
    Some([0, 1, 2].map(|i| (base[i] * (1.0 - k) + c[i] as f32 * k).round().clamp(0.0, 255.0) as u8))
}

fn heart(r: usize, c: usize, rows: usize, cols: usize, t: f32) -> bool {
    // a beating heart in the middle of the matrix
    const H: [&str; 5] = ["01010", "11111", "11111", "01110", "00100"];
    let beat = (t * 1.2).fract() < 0.6;
    let (r0, c0) = ((rows.saturating_sub(5)) / 2, (cols.saturating_sub(5)) / 2);
    if r < r0 || c < c0 || r >= r0 + 5 || c >= c0 + 5 {
        return false;
    }
    let on = H[r - r0].as_bytes()[c - c0] == b'1';
    on && (beat || H[r - r0] != "11111" || !(c - c0).is_multiple_of(4))
}

fn update_looks(app: &mut SolveApp) {
    let s = st(app);
    let now = web_time::Instant::now();
    let t = s.started.map(|t0| now.duration_since(t0).as_secs_f32()).unwrap_or(0.0);
    let ms = (t * 1000.0) as u64;
    let mut looks = HashMap::new();
    if s.powered {
        for (bi, b) in s.boards.iter().enumerate() {
            let sbc = b.info["kind"].as_str() == Some("sbc");
            let booted = !sbc || t > 6.0;
            for (li, l) in b.leds.iter().enumerate() {
                let on: Option<[u8; 3]> = match &l.drive {
                    Drive::Power => Some(l.lit),
                    Drive::Pin(k, low) => b.pins.get(k).and_then(|v| scale(l.lit, if *low { 1.0 - v } else { *v })),
                    Drive::Rgb(k) => match (b.rgb.get(k), b.pins.get(k)) {
                        (Some(c), _) if c.iter().any(|x| *x > 0) => {
                            let m = (*c.iter().max().unwrap_or(&1)).max(1) as f32;
                            let full = [c[0] as f32 / m * 255.0, c[1] as f32 / m * 255.0, c[2] as f32 / m * 255.0];
                            scale(full.map(|x| x as u8), m / 255.0 * 3.0)
                        }
                        (None, Some(v)) if *v > 0.5 => Some([255, 255, 255]),
                        _ => None,
                    },
                    Drive::Rgb3(ks, low) => {
                        let ch = |k: &String| b.pins.get(k).map(|v| if *low { 1.0 - v } else { *v }).unwrap_or(0.0);
                        let c = [ch(&ks[0]), ch(&ks[1]), ch(&ks[2])];
                        let m = c.iter().cloned().fold(0.0, f32::max);
                        if m > 0.02 { scale([(c[0] / m * 255.0) as u8, (c[1] / m * 255.0) as u8, (c[2] / m * 255.0) as u8], m) } else { None }
                    }
                    Drive::Tx => b.tx_until.filter(|u| *u > now).map(|_| l.lit),
                    Drive::Rx => b.rx_until.filter(|u| *u > now).map(|_| l.lit),
                    Drive::Act => {
                        // busy while booting, then the odd flicker (more while a program runs)
                        let slot = ms / 60 + bi as u64 * 7 + li as u64;
                        let busy = if t < 6.0 {
                            2
                        } else if b.running {
                            5
                        } else {
                            9
                        };
                        pseudo(slot).is_multiple_of(busy).then_some(l.lit)
                    }
                    Drive::Heartbeat => {
                        let p = (ms + bi as u64 * 137) % 1000;
                        (booted && (p < 70 || (240..310).contains(&p))).then_some(l.lit)
                    }
                    Drive::EthLink => (s.network && booted).then_some(l.lit),
                    Drive::EthAct => (s.network && booted && pseudo(ms / 50 + bi as u64).is_multiple_of(4)).then_some(l.lit),
                    Drive::Charge => (s.charger && s.battery < 100.0).then_some(l.lit),
                    Drive::Full => (s.charger && s.battery >= 100.0).then_some(l.lit),
                    Drive::Level(k) => {
                        let need = *k as f32 * 25.0 - 24.0;
                        let half = (ms / 500).is_multiple_of(2);
                        let blink = s.charger && s.battery < need + 25.0 && s.battery >= need - 1.0 && half;
                        (s.battery >= need && !blink || (s.charger && s.battery >= need - 25.0 && s.battery < need && half)).then_some(l.lit)
                    }
                    Drive::Pps => (s.gps_fix && ms % 1000 < 100).then_some(l.lit),
                    Drive::Netlight => {
                        let period = if s.network { 3000 } else { 864 };
                        (ms % period < 64).then_some(l.lit)
                    }
                    Drive::Blink(on, off) => {
                        let p = ms % (*on as u64 + *off as u64).max(1);
                        (p < *on as u64).then_some(l.lit)
                    }
                    Drive::Input(label, low) => b.inputs.get(label).and_then(|v| scale(l.lit, if *low { 1.0 - v } else { *v })),
                    Drive::Sensor => b.sensor.then_some(l.lit),
                    Drive::Matrix(r, c) => match &b.matrix {
                        Some(m) => m.get(*r).and_then(|row| row.get(*c)).and_then(|v| scale(l.lit, *v as f32 / 9.0)),
                        None => {
                            let rows =
                                b.leds.iter().filter_map(|x| if let Drive::Matrix(r, _) = x.drive { Some(r + 1) } else { None }).max().unwrap_or(5);
                            let cols =
                                b.leds.iter().filter_map(|x| if let Drive::Matrix(_, c) = x.drive { Some(c + 1) } else { None }).max().unwrap_or(5);
                            heart(*r, *c, rows, cols, t).then_some(l.lit)
                        }
                    },
                };
                if let Some(c) = on {
                    looks.insert(l.body.clone(), c);
                }
            }
        }
    }
    if looks != s.looks {
        s.looks = looks;
        s.generation = s.generation.wrapping_add(1);
    }
}

// ------------------------------------------------------------------------------------------ drawing

fn row(ui: &mut egui::Ui, label: &str, add: impl FnOnce(&mut egui::Ui)) {
    ui.horizontal(|ui| {
        ui.add_sized([110.0, 20.0], egui::Label::new(label).truncate());
        add(ui);
    });
}

fn note(ui: &mut egui::Ui, text: &str) {
    ui_kit::text(ui, text, ui_kit::Text::Note("mech-live-note"));
}

fn heading(ui: &mut egui::Ui, text: &str) {
    ui.add_space(6.0);
    ui_kit::text(ui, text, ui_kit::Text::Heading(text));
}

fn table(ui: &mut egui::Ui, id: &str, headers: &[&str], rows: &[Vec<String>], picked: Option<usize>, empty: &str) -> Option<usize> {
    let cols: Vec<ui_kit::Column> = headers
        .iter()
        .enumerate()
        .map(|(i, h)| if i == headers.len() - 1 { ui_kit::Column::new(h, 1.0).flex() } else { ui_kit::Column::new(h, 0.0) })
        .collect();
    let mut clicked = None;
    ui.push_id(id, |ui| {
        ui_kit::table_custom(ui, id, &cols, empty, |ui, t| {
            t.headers(ui, |_, _| false);
            for (i, r) in rows.iter().enumerate() {
                let mut cell_clicked = false;
                let response = t.row(ui, &i.to_string(), picked == Some(i), |cells| {
                    for c in r {
                        cells.cell(|ui| cell_clicked |= ui_kit::text(ui, c, ui_kit::Text::Cell).clicked());
                    }
                });
                // The cells' text takes the pointer (its tooltip), so a click on the text picks the row too.
                let on_row = ui
                    .input(|input| input.pointer.primary_clicked() && input.pointer.interact_pos().is_some_and(|p| response.rect.contains(p)))
                    && ui.ctx().layer_id_at(ui.input(|input| input.pointer.interact_pos()).unwrap_or_default()) == Some(ui.layer_id());
                if response.clicked() || cell_clicked || on_row {
                    clicked = Some(i);
                }
            }
        });
    });
    clicked
}

fn pin_labels(b: &Board) -> Vec<String> {
    let mut v: Vec<String> = b.info["pins"].as_object().map(|o| o.keys().cloned().collect()).unwrap_or_default();
    // modules with no keyed pins: their LEDs' input labels and the usual output names
    for l in &b.leds {
        if let Drive::Input(lbl, _) = &l.drive
            && !v.contains(lbl)
        {
            v.push(lbl.clone());
        }
    }
    if !is_controller(b) {
        for extra in ["OUT", "DO", "SIG"] {
            if !v.iter().any(|x| x == extra) && b.leds.iter().any(|l| matches!(l.drive, Drive::Sensor)) {
                v.push(extra.to_owned());
            }
        }
    }
    v.sort_by_key(|a| natural(a));
    v
}

fn natural(s: &str) -> (String, u32, String) {
    let pre: String = s.chars().take_while(|c| !c.is_ascii_digit()).collect();
    let num: String = s.chars().skip(pre.len()).take_while(|c| c.is_ascii_digit()).collect();
    (pre, num.parse().unwrap_or(0), s.to_owned())
}

pub fn draw(app: &mut SolveApp, ui: &mut egui::Ui) {
    let key = design_key(app);
    if st(app).loaded_for.as_deref() != Some(key.as_str()) {
        st(app).loaded_for = Some(key);
        if st(app).powered {
            power(app, false);
        }
        scan(app);
    }
    if st(app).powered {
        step(app);
        ui.ctx().request_repaint_after(std::time::Duration::from_millis(30));
    }
    let (msg, bad) = st(app).status.clone();
    if !msg.is_empty() {
        ui_kit::text(ui, &msg, ui_kit::Text::Report("mech-live-status", bad));
    }
    ui.horizontal_wrapped(|ui| {
        let on = st(app).powered;
        if ui_kit::button(ui, if on { "Power off" } else { "Power on" }, ui_kit::Button::Primary).clicked() {
            power(app, !on);
        }
        if ui_kit::button(ui, "Rescan design", ui_kit::Button::Normal).on_hover_text("Find the boards placed in the design again.").clicked() {
            let was = st(app).powered;
            if was {
                power(app, false);
            }
            scan(app);
            if was {
                power(app, true);
            }
        }
    });
    {
        let s = st(app);
        ui.horizontal_wrapped(|ui| {
            ui_kit::checkbox(ui, "Network connected", &mut s.network).on_hover_text("Ethernet link and activity LEDs, a modem's network LED.");
            ui_kit::checkbox(ui, "GPS fix", &mut s.gps_fix).on_hover_text("A GPS module's PPS LED blinks once a second with a fix.");
            ui_kit::checkbox(ui, "Charger plugged in", &mut s.charger);
        });
        row(ui, "Battery", |ui| {
            ui_kit::slider(ui, &mut s.battery, 0.0..=100.0, ui_kit::Slider { format: |v| format!("{v:.0} %"), ..Default::default() });
        });
    }

    // ---- boards
    heading(ui, "Boards in the design");
    let rows: Vec<Vec<String>> = st(app)
        .boards
        .iter()
        .map(|b| {
            let state = if !b.error.is_empty() {
                "error".to_owned()
            } else if b.running {
                "running".to_owned()
            } else if is_controller(b) {
                if b.program.is_empty() { "demo program".into() } else { "program set".into() }
            } else {
                String::new()
            };
            vec![b.component.clone(), b.leds.len().to_string(), state]
        })
        .collect();
    let picked = st(app).picked;
    egui::ScrollArea::vertical().id_salt("mech-live-boards").max_height(170.0).show(ui, |ui| {
        if let Some(i) = table(ui, "mech-live-table", &["Board", "LEDs", "State"], &rows, picked, "No library boards in the design yet.") {
            st(app).picked = Some(i);
        }
    });
    if let Some(i) = st(app).picked.filter(|i| *i < st(app).boards.len()) {
        board_section(app, ui, i);
    }
    links_section(app, ui);
    note(
        ui,
        "Power lights every board's power LED; controllers and SBCs run their program (Arduino .ino, MicroPython or \
         CircuitPython .py, Raspberry Pi .py with RPi.GPIO or gpiozero; a blink demo when none is set) and their pins drive \
         their own LEDs and, through the connections, the modules wired to them. Nothing in the design is changed.",
    );
}

fn board_section(app: &mut SolveApp, ui: &mut egui::Ui, i: usize) {
    let (name, controller, has_sensor, error, running) = {
        let b = &st(app).boards[i];
        (b.component.clone(), is_controller(b), b.leds.iter().any(|l| matches!(l.drive, Drive::Sensor)), b.error.clone(), b.running)
    };
    heading(ui, &name);
    if controller {
        let mut changed = false;
        {
            let b = &mut st(app).boards[i];
            row(ui, "Program", |ui| {
                let (_, response) = ui_kit::text_field_reserving(ui, &mut b.program, "empty: the blink demo", 0.0);
                changed = response.lost_focus();
            });
        }
        if changed {
            save(app);
        }
        ui.horizontal_wrapped(|ui| {
            if ui_kit::button(ui, "Choose file…", ui_kit::Button::Normal).clicked() {
                app.pick_file("Program", &["ino", "cpp", "py"], move |app, path| {
                    if let Some(p) = path
                        && let Some(b) = st(app).boards.get_mut(i)
                    {
                        b.program = p;
                        save(app);
                        if st(app).powered {
                            start_board(app, i);
                        }
                    }
                });
            }
            let label = if running { "Restart" } else { "Run" };
            if ui_kit::button(ui, label, ui_kit::Button::Normal).clicked() {
                if !st(app).powered {
                    power(app, true);
                } else {
                    start_board(app, i);
                }
            }
            if running && ui_kit::button(ui, "Stop", ui_kit::Button::Normal).clicked() {
                stop_board(app, i);
            }
        });
        if !error.is_empty() {
            ui_kit::text(ui, &error, ui_kit::Text::Report("mech-live-error", true));
        }
        // inputs by hand
        let labels = pin_labels(&st(app).boards[i]);
        if !labels.is_empty() {
            let refs: Vec<&str> = labels.iter().map(String::as_str).collect();
            let s = st(app);
            s.input_pin = s.input_pin.min(refs.len() - 1);
            let mut send: Option<Value> = None;
            row(ui, "Set an input", |ui| {
                ui_kit::dropdown(ui, "mech-live-inpin", &mut s.input_pin, &refs);
                let key = s.boards[i].info["pins"][refs[s.input_pin]].as_str().unwrap_or(refs[s.input_pin]).to_owned();
                if ui_kit::button(ui, "Low", ui_kit::Button::Small).clicked() {
                    send = Some(json!({"pin": key, "v": 0}));
                }
                if ui_kit::button(ui, "High", ui_kit::Button::Small).clicked() {
                    send = Some(json!({"pin": key, "v": 1}));
                }
                if ui_kit::button(ui, "Analog ½", ui_kit::Button::Small).clicked() {
                    send = Some(json!({"analog": key, "v": 512}));
                }
            });
            if let Some(v) = send
                && let Some(p) = s.boards[i].proc.as_mut()
            {
                p.send(v);
            }
        }
        // servos
        let servos: Vec<String> = st(app).boards[i].servo.iter().map(|(k, v)| format!("pin {k}: {v}°")).collect();
        if !servos.is_empty() {
            note(ui, &format!("Servos: {}", servos.join(", ")));
        }
        // serial monitor
        heading(ui, "Serial monitor");
        let lines: Vec<String> = st(app).boards[i].serial.iter().cloned().collect();
        egui::Frame::new().fill(ui.visuals().extreme_bg_color).inner_margin(6.0).show(ui, |ui| {
            egui::ScrollArea::vertical().id_salt("mech-live-serial").max_height(140.0).stick_to_bottom(true).show(ui, |ui| {
                ui.set_min_width(ui.available_width());
                if lines.iter().all(|l| l.is_empty()) {
                    ui.weak("(nothing printed yet)");
                }
                for l in lines.iter().rev().take(200).rev() {
                    ui.monospace(l);
                }
            });
        });
        let s = st(app);
        let mut go = false;
        row(ui, "Send", |ui| {
            go = ui_kit::text_field(ui, &mut s.send_text, "").0;
        });
        if go && !s.send_text.is_empty() {
            let text = std::mem::take(&mut s.send_text) + "\n";
            let b = &mut s.boards[i];
            b.rx_until = Some(web_time::Instant::now() + std::time::Duration::from_millis(60));
            if let Some(p) = b.proc.as_mut() {
                p.send(json!({"serial": text}));
            }
        }
    } else if has_sensor {
        let b = &mut st(app).boards[i];
        ui_kit::checkbox(ui, "Triggered (the sensor sees something)", &mut b.sensor);
    }
    let led_names: Vec<String> = st(app).boards[i].leds.iter().take(12).map(|l| l.body.trim_start_matches("LED ").to_owned()).collect();
    if !led_names.is_empty() {
        note(ui, &format!("LEDs: {}{}", led_names.join(", "), if st(app).boards[i].leds.len() > 12 { " …" } else { "" }));
    }
}

fn links_section(app: &mut SolveApp, ui: &mut egui::Ui) {
    heading(ui, "Connections");
    let names: Vec<String> = st(app).boards.iter().map(|b| b.component.clone()).collect();
    if names.len() < 2 {
        note(ui, "Place two or more boards to wire their pins together here (for example an Arduino pin to a relay's IN1).");
        return;
    }
    let rows: Vec<Vec<String>> = st(app).links.iter().map(|l| vec![format!("{} · {}", l.a, l.pin_a), format!("{} · {}", l.b, l.pin_b)]).collect();
    let mut remove = None;
    if let Some(r) = table(ui, "mech-live-links", &["From", "To"], &rows, None, "No connections yet.") {
        remove = Some(r);
    }
    if let Some(r) = remove {
        st(app).links.remove(r);
        save(app);
        say(app, "Connection removed.", false);
    }
    let refs: Vec<&str> = names.iter().map(String::as_str).collect();
    for (side, label) in [(0, "From"), (1, "To")] {
        let s = st(app);
        let sel = if side == 0 { &mut s.link_a } else { &mut s.link_b };
        sel.0 = sel.0.min(refs.len() - 1);
        let pins = pin_labels(&s.boards[sel.0]);
        row(ui, label, |ui| {
            ui_kit::dropdown(ui, &format!("mech-live-lb{side}"), &mut sel.0, &refs);
        });
        if !pins.is_empty() {
            let prefs: Vec<&str> = pins.iter().map(String::as_str).collect();
            sel.1 = sel.1.min(prefs.len() - 1);
            row(ui, "", |ui| {
                ui_kit::dropdown(ui, &format!("mech-live-lp{side}"), &mut sel.1, &prefs);
            });
        }
    }
    ui.horizontal_wrapped(|ui| {
        if ui_kit::button(ui, "Connect", ui_kit::Button::Normal).clicked() {
            let s = st(app);
            let pa = pin_labels(&s.boards[s.link_a.0]);
            let pb = pin_labels(&s.boards[s.link_b.0]);
            if let (Some(a), Some(b)) = (pa.get(s.link_a.1), pb.get(s.link_b.1)) {
                let l =
                    Link { a: s.boards[s.link_a.0].component.clone(), pin_a: a.clone(), b: s.boards[s.link_b.0].component.clone(), pin_b: b.clone() };
                s.links.push(l);
                save(app);
                say(app, "Connected.", false);
            }
        }
        if ui_kit::button(ui, "Connect selected pins", ui_kit::Button::Normal)
            .on_hover_text("Ctrl-click a pin on each board in the model (the pins are named, like J2-1 D7), then connect them.")
            .clicked()
        {
            connect_selected(app);
        }
    });
    note(ui, "Click a connection to remove it. Signals follow the wires both ways: an output pin drives what it is wired to.");
}

/// The bodies that are selected, or that a selected face or edge is on.
fn selected_bodies(app: &mut SolveApp) -> Vec<String> {
    let sel = run(app, "selection.get", json!({})).unwrap_or(Value::Null);
    let items = sel["items"].as_array().into_iter().flatten();
    // A selected body has its own name; a face or an edge names the body it is on.
    items.filter_map(|i| if i["type"].as_str() == Some("body") { &i["name"] } else { &i["body"] }.as_str().map(str::to_owned)).collect()
}

fn connect_selected(app: &mut SolveApp) {
    let bodies = selected_bodies(app);
    if bodies.len() != 2 {
        return say(app, "Select exactly two pins (one on each board).", true);
    }
    let list = run(app, "component.list", json!({"compact": true, "bodies": true})).unwrap_or(Value::Null);
    let mut ends = Vec::new();
    for body in &bodies {
        let comp = list["components"]
            .as_array()
            .into_iter()
            .flatten()
            .find(|c| c["bodies"].as_array().into_iter().flatten().any(|b| b.as_str() == Some(body.as_str())));
        let Some(comp) = comp else { continue };
        let name = comp["name"].as_str().unwrap_or("").to_owned();
        let pin_body = strip_copy(body);
        // "J2-1 D7" -> "D7"; "J8-11 GPIO17" -> "GPIO17"
        let label = pin_body.split_once(' ').map(|(_, l)| l.to_owned()).unwrap_or_else(|| pin_body.to_owned());
        ends.push((name, label));
    }
    if ends.len() != 2 {
        return say(app, "Those are not pins of boards from the library.", true);
    }
    let s = st(app);
    let l = Link { a: ends[0].0.clone(), pin_a: ends[0].1.clone(), b: ends[1].0.clone(), pin_b: ends[1].1.clone() };
    let text = format!("Connected {} · {} to {} · {}.", l.a, l.pin_a, l.b, l.pin_b);
    s.links.push(l);
    save(app);
    say(app, text, false);
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn pins_are_found_from_selected_bodies_and_faces() {
        let mut h = crate::scenario::Harness::new();
        for (name, x) in [("J2-1 D7", 0.0), ("J1-2 IN1", 20.0)] {
            let size = json!({"length": 2.0, "width": 2.0, "height": 8.0, "corner": [x, 0.0, 0.0], "body_name": name, "operation": "new"});
            run(&mut h.app, "solid.box", size).unwrap();
        }
        let pin = |name: &str| json!({"type": "body", "name": name});
        run(&mut h.app, "select.set", json!({"items": [pin("J2-1 D7"), pin("J1-2 IN1")]})).unwrap();
        assert_eq!(selected_bodies(&mut h.app), ["J2-1 D7", "J1-2 IN1"]);
        let face = json!({"type": "face", "body": "J1-2 IN1", "index": 0});
        run(&mut h.app, "select.set", json!({"items": [pin("J2-1 D7"), face]})).unwrap();
        assert_eq!(selected_bodies(&mut h.app), ["J2-1 D7", "J1-2 IN1"]);
    }
}
