# Skills for working on Mechatronics Studio

Skills for contributors and their coding assistants: claiming work, writing and watching a pull request, and the rules for each area of the code. Each folder is one skill in the [Agent Skills](https://agentskills.io) format. `AGENTS.md` routes to them.

Coding assistants that read project skills from `.agents/skills/` find them here. `.claude/skills` is a symlink to this folder. On Windows, enable symlinks (Developer Mode, then `git config core.symlinks true`) or point the tool at this folder.

These are not built into the app. The skills for agents that model through Mechatronics Studio's MCP server are in [`skills/`](../../skills/README.md).

| Skill | Loads when the agent |
|---|---|
| [`mstudio-contributing`](mstudio-contributing/SKILL.md) | helps someone set up a fork, choose and claim an issue, and submit a contribution for review; the rules every PR follows |
| [`mstudio-file-pr`](mstudio-file-pr/SKILL.md) | opens or updates a pull request: the title, the body, the template lines the checks read, screenshots for UI changes |
| [`mstudio-babysit-pr`](mstudio-babysit-pr/SKILL.md) | has pushed a pull request: the local check, waiting for CI and the review bot, reading results, fixing real findings |
| [`mstudio-full-stop`](mstudio-full-stop/SKILL.md) | is asked to take a change all the way to a pull request ready for review, with nobody watching; never merges |
| [`mstudio-takeover`](mstudio-takeover/SKILL.md) | finishes someone else's pull request or stalled claim and keeps their credit |
| [`mstudio-modernize`](mstudio-modernize/SKILL.md) | brings an old pull request up to date and decides whether to keep, rework or close it |
| [`mstudio-ground-rules`](mstudio-ground-rules/SKILL.md) | adds a dependency, asset or wording: independence, licences, attribution, the product name |
| [`mstudio-crash-safety`](mstudio-crash-safety/SKILL.md) | writes non-test Rust, handles hostile input or investigates a crash report |
| [`mstudio-commands`](mstudio-commands/SKILL.md) | adds a command or decides which crate code belongs in |
| [`mstudio-layers`](mstudio-layers/SKILL.md) | decides whether code goes in Mechatronics Studio or solidcore (kernel, ops), or works on kernel or geometry code |
| [`mstudio-ui`](mstudio-ui/SKILL.md) | adds a dialog, panel, camera input, icon or colour |
| [`mstudio-shared-controls`](mstudio-shared-controls/SKILL.md) | changes selection, picking, keys or a tool's start and finish, or wants a new option: shared controls, and options in the tool's panel |
| [`mstudio-ui-text`](mstudio-ui-text/SKILL.md) | adds a label, message or translation |
| [`mstudio-file-formats`](mstudio-file-formats/SKILL.md) | changes what a design saves, or touches import and export |
| [`mstudio-preferences`](mstudio-preferences/SKILL.md) | adds a setting or changes a default |
| [`mstudio-kernel-rules`](mstudio-kernel-rules/SKILL.md) | changes geometry, solidcore or a test expectation: one implementation, no fix flags, no new refusals of valid input, test changes with a derivation |
| [`mstudio-repro-first`](mstudio-repro-first/SKILL.md) | fixes a bug seen only on some machines (an OS, graphics driver, display scaling, the updater): evidence from a released build, a fix scoped to that condition |
| [`mstudio-tests`](mstudio-tests/SKILL.md) | places or runs tests |
| [`mstudio-performance`](mstudio-performance/SKILL.md) | works on slow code, the window thread or the wasm build |
| [`mstudio-packaging`](mstudio-packaging/SKILL.md) | prepares a release or changes packages |
| [`mstudio-agent-tools`](mstudio-agent-tools/SKILL.md) | runs the app, drives the control channel or changes MCP tools |

`mstudio-file-pr`, `mstudio-babysit-pr` (with its `pr-wait` watcher), `mstudio-full-stop`, `mstudio-takeover` and `mstudio-modernize` are adapted from [tstack](https://github.com/t3dotgg/tstack) by Theo Browne, MIT licence ([LICENSE-tstack](LICENSE-tstack)).
