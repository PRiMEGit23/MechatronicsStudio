# Mechatronics Studio

Mechatronics Studio is a CAD program for mechatronics, built on open-source Rust CAD code
(MIT OR Apache-2.0; credits in `THIRD_PARTY_LICENSES.md`). It has its own look (the Graphite workshop theme: charcoal and amber, the
Archivo typeface, its own icons) and a department rail down the left edge: Design, Parts,
Fasteners, Wiring, Circuits, Firmware, Simulate, Live, Motion, Make, Calculate and Project, then the AI team and
Settings. Besides part, assembly and drawing modelling, it has:

- **Parts library**: about 2,900 parametric parts, shipped as STEP files with pictures in the
  Parts Library: controller boards, about 100 single-board computers (Raspberry Pi 2 to 5, Zero and
  Compute Modules with their IO boards; Orange Pi 3B to 6 Plus, Zero 3, Zero 2W, RV2; Radxa ROCK 3C to
  5T, ZERO 3W/3E, X4, Dragon Q6A; Banana Pi; Libre Computer; ODROID N2+, C4, M1S, M2, H4, XU4; Khadas;
  ASUS Tinker; BeagleBone, BeaglePlay, BeagleY-AI, BeagleV; Jetson Nano, Xavier NX, Orin Nano, AGX
  Orin; Pine64; StarFive, Milk-V, Sipeed, Luckfox; LattePanda, UP; Arduino UNO Q; Particle Tachyon;
  Coral; NanoPi …), sensors, cameras, LiDARs, displays,
  drivers, power, connectors, switches, relays; springs, magnets, aluminium extrusion and its brackets;
  machine elements (about 800): bevel, worm and internal gears, V-belt and round-belt pulleys, DIN 6885
  keys, D-shafts, cam followers, grooved bearings and V-slot wheels, drawer slides; needle, one-way,
  tapered, angular contact and spherical plain bearings, bronze and polymer bushings, turntables, ball
  transfer units; rod ends, DIN 71802 angle joints, DIN 71752 clevises, DIN 808 universal joints, gas
  springs, shock absorbers, rotary dampers; DIN 6336 star knobs, ball knobs, clamping levers, pull
  handles, DIN 950 handwheels, toggle clamps, draw latches, magnetic catches, cam locks, piano,
  friction and lift-off hinges; ball spring plungers, indexing plungers, ball lock pins, locating pins;
  extension, torsion, DIN 2093 disc, wave and constant-force springs; ISO 3601 and AS568 O-rings
  (with groove sizes), DIN 3760 shaft seals, grommets, anti-vibration mounts, levelling feet; cable
  chains, tie mounts, P-clips; aluminium, steel and carbon fibre tube, rod, angle and flat stock; hose
  barbs and clamps, pumps, solenoid and check valves, pneumatic silencers and flow controls;
  turnbuckles, rope clips and sheaves; gears, racks, GT2 and HTD
  pulleys and belts, couplings, collars, lead and ball screws, linear rails and carriages, shaft
  supports, pillow blocks, bearings, sprockets; wheels (omni, mecanum), casters, servo hardware,
  grippers, pneumatic cylinders, valves and fittings, linear actuators, solenoids, brushless
  motors, planetary gearboxes, encoders, slip rings. KiCad 3D models are added when KiCad is installed.
- **Fasteners**: a section of its own, apart from the parts library, 64 families from their
  ISO/DIN tables. The kernel's standard parts (ISO 4762, 7380, 10642, 4014/4017 screws and bolts,
  ISO 4032 nuts, ISO 7089/7092 and DIN 127 washers, ISO 4026/4027/4028 set screws, ISO 7379
  shoulder screws, ISO 8734 dowels, inch and GOST series) go in seated in the picked holes with a
  joint, their length from the hole stack, threads cosmetic or modelled, with a property class.
  About 890 more are modelled and shipped as STEP: lock nuts (nyloc DIN 985 / ISO 7040), flange,
  thin, wing, square, acorn, coupling and thumb nuts, T-nuts for 2020/3030/4040 extrusion, large,
  serrated, wedge-lock and nylon washers, heat-set brass inserts, rivet nuts, wire thread inserts,
  brass and nylon standoffs, spring and cotter pins, circlips (DIN 471/472), E-clips, blind
  rivets, pan and Torx screws, self-tapping and plastics screws, thumb screws, eye bolts and
  threaded rod. Each size shows its holes (ISO 273 clearance, tap drill, insert hole and depth,
  rivet-nut hole, circlip groove, pin fits, 8.8 torque), cuts them, and counts the design's
  fasteners. The AI team uses fasteners_search, fasteners_info and fasteners_get.
- **Live**: power the design and watch its boards work. Every library board carries its indicator
  LEDs as named bodies (869 LEDs on 209 boards) and what lights each one: power LEDs light with power;
  the built-in LED follows its pin; TX/RX flicker with serial traffic; an SBC's activity LED flickers
  as it boots and runs and its heartbeat LED beats; Ethernet jack LEDs show link and traffic; a
  charger's LEDs show charging and full; a GPS module's LED blinks once a second with a fix; a modem's
  network LED blinks; LED matrices (micro:bit, UNO Q, MAX7219) animate. Controllers and SBCs run their
  program at real speed (an Arduino sketch translated to Python; MicroPython, CircuitPython; RPi.GPIO
  and gpiozero on SBCs; a blink demo when none is set), with a serial monitor, inputs set by hand,
  servos' angles, and connections between boards' pins, so a relay's IN LED follows the Arduino pin
  wired to it and a sensor module's output reaches the controller's input. LEDs are lit by a
  transient colour; the design is never changed.
- **Wiring**: wire list, connectors, routing in 3D, coloured wires, electrical checks, cut list,
  BOM and connection diagram.
- **Circuits**: KiCad boards (outline, rules check, Gerbers, fit in the model) and a circuit
  simulator view (RC, RL, RLC, buck converter, 555, divider, LED, PWM on a winding; any SPICE
  netlist through ngspice), plotted in the panel.
- **Simulate**: stress analysis (Gmsh + CalculiX) drawn on the model.
- **Real pinouts in the parts library**: every board and module (232) has its connectors modelled
  where they are, one body per pin named like "J8-3 GPIO2 SDA" (hover a pin in the model to see it),
  and a pin table shown under the Parts panel when the part is picked. Motors, servos, connectors,
  switches, LEDs, ICs and batteries have their leads and wires named (1,219 parts in all). Each
  table says how sure it is: the maker's pinout, or a typical clone whose silkscreen to check. The
  AI team reads them with parts_pinout.
- **PCB design**: a native schematic editor and PCB layout, in the manner of Altium. Parts from a
  library (passives, diodes, transistors, regulators, op-amps, MCUs, connectors) or any KiCad
  footprint; wires with junctions, net labels and power ports, annotate and electrical rule check;
  board outline, placement on both sides, 45° routing with vias, copper pours, ratsnest, design rule
  check; Gerber, drill and pick-and-place outputs. The board goes into the 3D model with its parts,
  takes its size from an enclosure body and is checked for fit. Parts and BOM manager with part
  numbers, supplier codes and prices, costed per batch, with JLCPCB exports and AI sourcing.
  "Simulate" works out the drawn circuit: voltages and currents written on the schematic, a plot over
  time, switches and potentiometers set by hand, and a warning when a part is past its rating. Parts
  without a model are left out and named. Its models are approximate.
- **Studio**: styling and surfacing in the manner of Alias. Class-A curve and surface tools in one
  place (CV, blend and 3D curves, conics; boundary, loft, sweep, patch, blend, extend, match to
  G1/G2/G3, fair, trim, stitch, SubD forms); surface checks (zebra, highlight reflection, curvature
  map, combs, isoparms, draft, seam continuity) and a class-A report of a body; a concept sketch pad
  (pencil, marker, line, ellipse, mirror, perspective guides, the model as an underlay) placed in
  the model as a canvas; design reviews with shots, review pins, turntable, A/B comparison and a
  review sheet.
- **Systems**: the CATIA side. Knowledge: parameters and formulas, checks that must hold (over
  parameters, mass and size) with a pass/fail report, reactions (if a condition holds, set a
  parameter), the design table, and templates published with their parameters and inserted sized.
  Tubing: tube and pipe lines through picked points at the spec's bend radius, with the LRA bend
  table, developed length, mass, fluid volume, working pressure and pressure drop. Composites: ply
  stacks with classical laminate theory (stiffness, symmetry, balance, Tsai–Wu first-ply failure),
  applied to a surface as a laminate body, and a ply book. DMU: assembly overview, clash and
  clearance checks, sections, clashes through motion studies, isolate, where-used.
- **Sim prep**: pre-processing in the manner of ANSA. Solid tet, hex-dominant and shell quad
  meshing (Gmsh); quality checks (aspect, angles, skew, warp, Jacobian, tet gamma) with the worst
  elements listed and failed ones shown red in the model; repair by remeshing; bolts (rigid spiders
  and a beam), spot welds and contacts; constraints and load cases on sides, boxes or picked faces;
  CalculiX/Abaqus .inp, Nastran .bdf and LS-DYNA .k decks; solving with CalculiX; morphing the mesh
  with radial basis functions.
- **Motion**: drive the assembly's joints from sliders, a torque check that sweeps every joint under
  gravity and names a motor, and URDF (as a ROS 2 description package), MJCF and SDF export.
- **Make**: printability (bed fit, filament, time, thin walls, overhangs), machining check, fit
  clearances for printed holes, STL/3MF/STEP export.
- **Calculate**: engineering calculations, and mechanism generators that put the part in the
  design: spur gear pairs, GT2 belt drives (with the stock belt length), springs, cams, four-bar
  linkages, rack and pinion.
- **Project**: requirements and traceability, reviews (SRR/PDR/CDR/PRR), FMEA, risks, decisions.
- **AI engineering team** in the Assistant panel and in the prompt bar at the bottom of the design view
  (model picker listing what your model server has loaded, attachments, working mode, voice input on
  Windows, context meter), running on your own model server.
  The team decides how much work a message gets: fast (one question), normal (a calculation or a choice) or deep (a design
  or a review, with a plan and more thinking). Start a message with `fast:`, `normal:` or `deep:` to decide yourself; send
  `/deep` alone to keep that level for the whole chat, and `/auto` to give the choice back.

All of it ships with the app and is set up the first time it starts.

## How it fits together

| Part | Where | What it does |
| --- | --- | --- |
| Engineering and Project workspaces | `mechatronics/app/plugin` (WebAssembly, built by `build.sh`) | the panels and ribbons, sandboxed like any plugin |
| Parts library | `mechatronics/app/workbench/parts` | part families; each part is built as STEP by mstudio-cli the first time it is used, then kept in `%USERPROFILE%\mstudio-team\library` |
| Engine | `mechatronics/app/team_agent/bridge.py` | runs the analysis, KiCad and PlatformIO jobs and fills the panels |
| Engineering team | `mechatronics/app/team_agent`, `agents/` | the Assistant's default agent (ACP) |
| Built-in setup | `crates/ui-egui/src/mechatronics.rs` | installs the workspaces with their folder approved, adds the team, starts and stops the engine, refreshes the panels when a job ends |

The engine and the workspaces exchange files in `%USERPROFILE%\mstudio-team\bridge`. That folder
is the only one the workspaces may read or write.

## Building

Push to `main` or run **Actions → Mechatronics Studio (Windows) → Run workflow**. The installer,
`Mechatronics-Studio-Setup-<version>.exe`, is attached to the run. A `v*` tag also publishes it as
a release. The upstream project's workflows are kept, switched off, in `.github/workflows-upstream`.

## Own name, own data, no calls home

The app's name is Mechatronics Studio in every language and message. Settings live in
`%APPDATA%\MechatronicsStudio`, projects in `%USERPROFILE%\mstudio-team`. It runs locally: no usage
statistics, no crash uploads, no update check. What can go online, and only when you choose it, is
listed in `docs/privacy.md`. Setup adds the engineering team to LM Studio's chat on this computer.
New files are saved as `.mstudio`; designs saved by earlier releases still open.

## Name and icon

The app's name, icon and interface icons are its own, under MIT OR Apache-2.0. The upstream
project's name, logo and app icon are covered by its brand licence, printed in
`THIRD_PARTY_LICENSES.md`; none of them is in the installer. Some of those files are still in the
source tree (`assets/branding`, `assets/icons/app`).
