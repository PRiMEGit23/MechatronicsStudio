# Release log

## 0.1.0-beta.3 (2026-12-28)

**Published on 2026-12-28** as a GitHub pre-release: <https://github.com/PRiMEGit23/MechatronicsStudio/releases/tag/0.1.0-beta.3>. The owner installed it on the build PC and tested it by hand. The scripted clean-machine test in Windows Sandbox has not been run for this version; beta.2 passed it, and the installer script has not changed since.

SHA-256 of `Mechatronics-Studio-Setup-0.1.0-beta.3.exe` (356,908,112 bytes): `07c1939ac71e5e5ed7d6689603394190f8b6d15f08a5dc614a70c8272223975c`

- **Fixed: the AI team stayed on "thinking" for ever.** A symbol such as an arrow or Ω in its text could not be sent to the app on Windows.
- **AI team tested on a real model** (Qwen3.6-35B-A3B in LM Studio) with 52 questions that have known answers, `mechatronics/app/tests/team_eval.py`. The full round passed 47 of 51 and `long-chat` passed on its own; the real faults were fixed. The final code was tried on the 6 most important cases: 5 passed, and the sixth was a good answer that the check refused.
- Still slow on that model: advice from two departments can take 9 minutes, a design review 6 to 7. Side remarks can be wrong.
- All Python tests pass. The Rust code changed only in its version number; its tests were not run again.

## 0.1.0-beta.2 (2026-12-28)

**Published on 2026-12-28** as a GitHub pre-release: <https://github.com/PRiMEGit23/MechatronicsStudio/releases/tag/0.1.0-beta.2>. It passed every step of the clean-machine test in Windows Sandbox, including two new checks of the engineering engine.

SHA-256 of `Mechatronics-Studio-Setup-0.1.0-beta.2.exe` (356,933,590 bytes): `0fd1a4185cad393bdfa2d761b64836d626d51fd80b74ff52f7ed383635e3969a`

- **Fixed: the engine did not start with the app.** In 0.1.0-beta.1 its start file imported a module that had moved, so every start showed "The engineering engine stopped (exit code: 1)", and the panels only worked once the AI team's chat had started an engine. No test started the engine the way the app does; two do now.
- **Fixed: two engines at once.** With the first bug gone, the app and the chat each started an engine and both stayed, so a request could be carried out twice. The new check found it in the first Sandbox run. Only one can run now.
- All 56 Python tests pass. The Rust code changed only in its version number; its tests were not run again.

# 0.1.0-beta.1

Work towards the first public pre-release (Windows).

## Final report (2026-12-27)

**All ten tasks are done and the installer is published.** It passed every step of the clean-machine test on a fresh Windows 11 in Windows Sandbox. The source repository is public, and the installer was published on 2026-12-27 as a GitHub pre-release: <https://github.com/PRiMEGit23/MechatronicsStudio/releases/tag/0.1.0-beta.1>.

SHA-256 of `Mechatronics-Studio-Setup-0.1.0-beta.1.exe`: `9e296344babefc50608fbc6a40e25dc7b262aa05ce27f2dcba5417a17e67ceec`

### Done

- Tasks 1 to 10. Nothing is blocked.
- Tests: no new failures. The interface tests have 20 known failures that upstream has on Windows too (`docs/mechatronics/ui-egui-test-failures.txt`). All 54 Python tests pass.

### Decisions (1 to 4 are settled)

1. **Public address: decided.** On 2026-12-26 the owner had `PRiMEGit23/MechatronicsStudio` made public. The project, issues and releases links in the app open without signing in (a new issue needs a GitHub account). The releases page has the installer since 2026-12-27.
2. **Git history: public as it is.** It holds the old product name and upstream's brand art. A scan of the fork's commits for known key formats found none. Nothing was rewritten.
3. **Names: decided.** PRiMEGit23 replaces upstream's names in `DISCLAIMER.md` and the docs. The signing, updates and privacy pages now describe this version; sponsor and Discord links are gone. Upstream's copyright and licence notices stay.
4. **LM Studio registration: decided.** Setup keeps adding the AI team to LM Studio's list automatically. A backup is kept, other entries are left alone, and uninstalling removes it. The release notes tell users.
5. **Your own PC.** The private 1.0.0 installed here still has the old program names and a higher version number. Setup does not compare versions, uses the same folder and would leave the old programs in it. Uninstall 1.0.0 first, then install the beta. Only this PC is affected: 1.0.0 was never public.
6. **Requirements.** 8 GB memory and 3 GB disk in the release notes are estimates, not measured limits.

### Not checked

- Settings › Privacy has not been looked at on screen. The first-start window has: it reads well.
- Not every department has been opened by hand (PCB, Studio, Systems and Prep most of all).
- The Sandbox test uses a stand-in for LM Studio, and Windows 11 only. The checks passed with the real one on this PC on 2026-12-22, with an earlier build.
- Translations of the new texts in five languages need a native speaker.
- NEEDS REVIEW items from `NIGHT_LOG.md`: the bundled `mcp` package is fixed; 15 old sample designs and the `sc_` plugin shader names are kept and listed in the release notes.
- `cargo xtask lists` still fails, and macOS packaging has no icon; neither affects the Windows installer.

## Log

| # | Task | Status | Notes |
|---|---|---|---|
| 1 | Licences | Done | Our licence: MIT OR Apache-2.0 (`LICENSE`), as decided. `THIRD_PARTY_LICENSES.md` lists upstream, vendored egui/winit, fonts, icons and the bundled Python; `THIRD-PARTY-LICENSES.txt` (every Rust crate, generated by `cargo xtask licences`) and `mechatronics/PYTHON-LICENSES.txt` (every Python package) hold the full texts. Shown in Help › About › Third-party licences. No model weights are bundled. |
| 2 | AI team: beta label and estimates | Done | "AI team (beta)" in the chat and the prompt bar, "AI suggestions — verify calculations before manufacturing." under both input boxes. An answer with numbers but no tool run and no source is marked "estimate", in the app and in LM Studio's chat. |
| 3 | Privacy | Done | Statement on the first-start window and in Settings › Privacy. See "What can still use the network" below. |
| 4 | Feedback | Done | 👍/👎 on each answer; 👎 saves to `%APPDATA%\MechatronicsStudio\feedback\feedback-YYYY-MM.jsonl` on this computer only. Settings › Privacy › Export feedback writes one file. |
| 5 | First-start setup | Done | Checks LM Studio, the loaded model, tool calling, the team server and the bridge; each is OK or "To fix" with a hint. Help › Set up the AI team… opens it again. |
| 6 | Version | Done | 0.1.0-beta.1 in the programs, installer, About and Windows file details (the command-line programs had no file details before). Plugins compare against a separate interface number (0.59.0). The updater is off (`UPDATER_OFF`): it contacts nothing. |
| 7 | Installer | Done | `Mechatronics-Studio-Setup-0.1.0-beta.1.exe`, 340 MB, 1.8 GB installed. Unpacked and compared: all 9,427 files identical; versions right in all programs; the engine's six modules load with the bundled Python; no AI model weights; the old name appears only in copyright notices. Install folder, Start menu, desktop icon, file types, `mstudio://` and uninstall passed in task 8. Not code-signed: **SmartScreen will warn**, and the release notes say so. |
| 8 | Clean-machine test | Done | 2026-12-27, Windows Sandbox (Windows 11, no network), third run: every step passed. Installs in 50 s without administrator rights; an old `.sc` and a new `.mstudio` design open, save and reopen; the team's checks work with a stand-in for LM Studio; uninstalling removes every app file, shortcut and registry entry and keeps designs. The first run failed on mistakes in the test itself; the second found the three bugs below. |
| 9 | Release folder | Done | `dist/0.1.0-beta.1/`: installer, release notes, `SHA256SUMS.txt`, licences. Git ignores the folder. Published on 2026-12-27: [0.1.0-beta.1](https://github.com/PRiMEGit23/MechatronicsStudio/releases/tag/0.1.0-beta.1). |
| 10 | Final report | Done | At the top. |

## What can still use the network

Nothing at start-up or in the background. Only after the user's own choice:

- An AI model or agent the user sets up. The default is LM Studio on this computer, `http://localhost:1234`.
- Installing a plugin or generator from a web address.
- Sending a print to Printables EasyPrint.
- Building firmware: PlatformIO downloads board packages by itself.
- Links that open in the web browser: LM Studio's download page, the project page, reporting an issue.
- Sockets on 127.0.0.1 between the app, its engine and AI agents on the same computer.

Removed or turned off: usage statistics, the update check, the plugin workshop, the upstream help site, and the donation and chat links. Crash reports are local files; nothing uploads them.

Setup also adds the AI team to LM Studio's own list (`~/.lmstudio/mcp.json`, a backup is kept). Uninstalling removes that entry.

## Found and fixed on the way

- Uninstalling left 20 Python files behind: the 32-bit setup could not see the app's 64-bit helper, so it did not stop it.
- A Python helper kept running after the app closed. It now ends with the app.
- The setup window's hint for "MCP bridge" named the wrong step. It is optional and off until the user turns on Settings › Assistant › Let AI agents connect.
- A crafted `mstudio://` link could pass extra options to the app. It is now taken as a link only.
- The uninstaller deleted its whole folder, designs saved there included. It now removes only its own files.
- Setup could stop unrelated Python programs. It now stops only programs running from its own folder.
- `mstudio --help` and `--version` moved old settings to the new name. They now change nothing.

## Real settings on the build PC were moved, then copied back

On 2026-12-25 at 20:25, reading the options of the unpacked 1.0.0 build (`mstudio.exe --help`) ran its first-start move on the owner's real profile. That was not intended. `%APPDATA%\SolidCraft`, `%LOCALAPPDATA%\SolidCraft`, `~\sc-eng-team` and `~\.sc-eng-team` are now under their new names. The move checks every copy before it deletes the original, and it reported no problem. The app installed on that PC is still the old-name build, so on 2026-12-26, with the owner's OK, all four folders were copied back to their old names as well (933 files, compared and identical); the new-name folders stay. The first start of the new version moves the old ones again, keeping the newer copy of each file.
