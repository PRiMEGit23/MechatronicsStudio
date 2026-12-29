# Contributing to Mechatronics Studio

Bug reports and fixes are welcome. This page takes you from a bug to a pull request on Windows.

## Report a bug

[Open an issue](https://github.com/PRiMEGit23/MechatronicsStudio/issues/new?template=bug_report.yml) with:

- app version (Help › About), Windows version and graphics card (GPU)
- steps to reproduce
- expected result and actual result
- logs, and a small sample file that shows the bug

**Remove private data and API keys first.** Issues are public, and logs can name your files and folders.
Report a security problem privately instead: see [SECURITY.md](SECURITY.md).

## Get the source

Fork the repository on GitHub, then:

```powershell
git clone https://github.com/<your-username>/MechatronicsStudio.git
cd MechatronicsStudio
git checkout -b fix/short-description
```

The main branch is `mechatronics-studio`. The download is about 300 MB, 930 MB on disk.

## Build and run

You need:

| | |
|---|---|
| Windows | 10 or 11, 64-bit |
| Rust | [rustup](https://rustup.rs). It installs the right version (1.99.1, from `rust-toolchain.toml`) at the first build |
| C++ build tools | [Visual Studio Build Tools 2022](https://visualstudio.microsoft.com/visual-cpp-build-tools/) with "Desktop development with C++" |
| Python | 3.12, for the engineering panels, the AI team and their tests |
| Free disk space | 20 GB (the build and the checks below use 18 GB) |

Install the Python packages once:

```powershell
python -m pip install -r mechatronics/bundled-python.txt
```

Build:

```powershell
cargo build --release --locked -p mstudio -p mstudio-cli --bins
```

Run:

```powershell
$env:MECHATRONICS_HOME = "$PWD\mechatronics"
.\target\release\mstudio.exe
```

Without `MECHATRONICS_HOME` only the CAD part starts. The ready-made parts library and the full fasteners
list come with the installer; a source build shows those two without them.

Low on RAM or disk: set `$env:CARGO_BUILD_JOBS = 2` before you build. The first build takes about 25 minutes on
a fast PC with all cores, and can take two hours or more with two jobs.

## Debug

1. **Reproduce the bug on the latest source.** It may be fixed already.
2. **Read the logs.** They are always on:

   | Log | Where |
   |---|---|
   | App | `%LOCALAPPDATA%\MechatronicsStudio\logs\mstudio.log`; the run before is `mstudio.previous.log` |
   | AI team and engineering engine | `agent.log` and `engine.log` in `%USERPROFILE%\.mstudio-team` |
   | MCP connection | `%LOCALAPPDATA%\MechatronicsStudio\logs\mcp-bridge.log` |

   The command line program shows more detail with `--debug`:

   ```powershell
   .\target\release\mstudio-cli.exe run examples/bracket.json --out target/bracket.step --debug
   ```

3. **Get a crash trace.** The app writes one for every crash, in `%LOCALAPPDATA%\MechatronicsStudio\crashes`
   (also in Help › Crash Reports). For a test or the command line program, turn it on and run it again:

   ```powershell
   $env:RUST_BACKTRACE = 1
   ```

4. **Find the area:**

   | Area | Folder |
   |---|---|
   | UI: windows, toolbars, panels | `crates/ui-egui/src` (this project's own panels: `mech_*.rs`) |
   | Commands behind the buttons | `crates/engine/src/cmd` |
   | CAD kernel: solids, fillets, booleans | `solidcore/`, reached through `crates/kernel` |
   | Sketches and constraints | `crates/sketch` |
   | File import and export | `crates/io` |
   | AI team | `mechatronics/app/mstudio_team` (chat panel connection: `mechatronics/app/team_agent`) |
   | MCP | `crates/mcp` (the CAD tools), `mechatronics/app/mstudio_team/mcp_server.py` (the AI team) |
   | Parts, fasteners, calculations, live simulation | `mechatronics/app/workbench` |

5. **AI or MCP problem:** run the check. It says what is wrong and how to fix it:

   ```powershell
   cd mechatronics/app
   python -m mstudio_team doctor
   ```

6. **Write a test that fails because of the bug, then fix it.** Put it next to the tests of the same area.

## Before a pull request

Run these from the repository folder:

```powershell
cargo fmt --all -- --check
cargo clippy --locked -p mstudio -- -D warnings
cargo test --locked -p mstudio-sketch
```

In the last line, name the package you changed (`name` in its `Cargo.toml`). In `mstudio-ui-egui`,
20 tests already fail on Windows; they are listed in
[docs/mechatronics/ui-egui-test-failures.txt](docs/mechatronics/ui-egui-test-failures.txt).

For Python changes:

```powershell
cd mechatronics/app
python -m unittest tests.test_pinouts tests.test_components tests.test_mechanical tests.test_fasteners tests.test_live tests.test_preproc tests.test_team
python tests/test_calcs.py
```

In a Python virtual environment two `test_team` tests fail (`test_starts_and_a_second_one_leaves_it_alone` and
`test_app_and_chat_start_together`), because Python runs there as two processes. Use the normal Python for them.

Then open the pull request against `mechatronics-studio`:

- one fix per pull request
- link the issue
- explain the cause and how you tested it

Rules that always apply: no code, icons or text copied from other products; no GPL, LGPL or AGPL code; and
app code never panics (no `unwrap` or `expect` outside tests). Your contribution is licensed MIT OR
Apache-2.0, like the rest of the project.

Working on the CAD core or its geometry? Read [docs/contributing-cad-core.md](docs/contributing-cad-core.md)
too. Code comments that name a section of `CONTRIBUTING.md` mean that page.
