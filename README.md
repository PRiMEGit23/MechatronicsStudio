# Mechatronics Studio

[![Download for Windows (.exe)](https://img.shields.io/badge/Download%20for%20Windows%20%28.exe%29-0.1.0--beta.3-2ea44f?style=for-the-badge)](https://github.com/PRiMEGit23/MechatronicsStudio/releases/download/0.1.0-beta.3/Mechatronics-Studio-Setup-0.1.0-beta.3.exe)

**Beta** 0.1.0-beta.3 · 357 MB · Windows 10 and 11, 64-bit ·
[SHA-256](https://github.com/PRiMEGit23/MechatronicsStudio/releases/download/0.1.0-beta.3/SHA256SUMS.txt) ·
[release notes](https://github.com/PRiMEGit23/MechatronicsStudio/releases/tag/0.1.0-beta.3)

Windows SmartScreen warns that the installer is from an unknown publisher, because this beta is not
code-signed. Compare its SHA-256 with the file above, then choose **More info** and **Run anyway**.

**[Contribute / fix a bug](CONTRIBUTING.md)**

A Windows desktop workspace for mechatronics design: parametric 3D CAD, a parts library, fasteners,
wiring, PCB, firmware, simulation and an AI engineering team in one app. The CAD core is written in
Rust; the engineering tools run in a bundled Python 3.12.

## What it does

| Area | What you get |
|---|---|
| Design | Sketches with constraints, a parametric timeline, assemblies with joints, sheet metal, drawings |
| Parts and fasteners | About 2,900 parts with real pinouts and board LEDs; 64 fastener families with holes and torque |
| Electronics | Schematic, PCB, rule checks, Gerbers, wiring harness, circuit simulation |
| Live | Powered boards that run your Arduino, MicroPython or Raspberry Pi program in the model |
| Simulate and prep | Meshing, load cases and stress analysis with Gmsh and CalculiX |
| Studio and Systems | Surfacing and surface checks; rules, design tables, tubing and composites |
| AI team | Mechanical, electronics, communication, systems and review agents on your own model server |

[MECHATRONICS.md](MECHATRONICS.md) describes each area. The CAD core is covered in
[docs/capabilities.md](docs/capabilities.md) and [docs/features.md](docs/features.md).

Files: STEP, IGES, 3MF, STL, OBJ and glTF in and out, and URDF export. Designs are saved as
`.mstudio`; designs from earlier releases still open.

## Build and run (Windows)

```powershell
cargo build --release --locked -p mstudio -p mstudio-cli --bins
```

[CONTRIBUTING.md](CONTRIBUTING.md) lists what you need first and how to start that build with the
engineering panels. The installer script is `packaging/mechatronics/installer.nsi`. More commands are in
[docs/building.md](docs/building.md).

Python tests:

```powershell
cd mechatronics/app; python -m unittest tests.test_pinouts tests.test_components tests.test_mechanical tests.test_fasteners tests.test_live tests.test_preproc tests.test_team
```

## Command line and AI clients

`mstudio-cli` runs the same commands as the app without a window. A script is a JSON list of them
([docs/scripts.md](docs/scripts.md)):

```powershell
target\release\mstudio-cli.exe run examples/bracket.json --out bracket.step
```

`mstudio-mcp` connects Claude Code, LM Studio and other MCP clients to the running app
([docs/mcp.md](docs/mcp.md)). Python scripts can use the typed client in [python/](python/README.md).
Plugins are described in [docs/plugin-runtime.md](docs/plugin-runtime.md).

## Licence

MIT or Apache-2.0, at your choice: [LICENSE-MIT](LICENSE-MIT), [LICENSE-APACHE](LICENSE-APACHE).
The CAD core is built on open-source work by others. Their notices, and the brand licence that
covers some artwork, are in [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md). See also the
[disclaimer](DISCLAIMER.md).
