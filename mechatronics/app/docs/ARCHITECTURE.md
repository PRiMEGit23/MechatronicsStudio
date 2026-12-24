# Architecture

```
 Mechatronics Studio desktop app
 ┌───────────────────────────────────────────────────────────────┐
 │ Assistant panel (ACP client) ── chat, tool cards, plan,       │
 │        │  stdin/stdout JSON-RPC       permission prompts       │
 │        ▼                                                       │
 │  bin/mstudio-agent  (team_agent.acp_server)                      │
 │        │ session/new hands over ─────▶ mstudio-app MCP ─────┼──▶ live design
 └────────┼───────────────────────────────────────────────────────┘
          ▼
   TeamRuntime (team_agent/runtime.py)
     Chief Engineer loop ── delegate_to_lead ──▶ Lead loop ── delegate_to_member ──▶ Specialist loop
          │                                         └─ consult_lead ─▶ other Lead (read-only answer)
          │ every loop = LLM (OpenAI-compatible) + its tool groups
          ▼
   Tools
     cad_*      → Mechatronics Studio MCP (McpClient)                      [Mechatronics Studio approves edits/files]
     workbench  → gmsh+CalculiX · OpenFOAM · ngspice · kicad-cli · PlatformIO · URDF/colcon · calc · materials
                                                                   [panel Allow/Always/Deny when approvals=ask]
     team       → blackboard (spec gate, decisions, issues), project files
          ▼
   ~/mstudio-team/projects/<project>/   (single source of truth for the team and for you)
```

**Phase 0 gate in code.** `delegate_to_lead` and `delegate_to_member` refuse to run until
`.team/state.json` says `spec_locked`. `lock_spec` only succeeds when the user's latest message
actually confirms (LOCK / confirm / approve / go ahead). Re-writing a locked spec bumps the version
and re-opens the gate.

**Stage gates and independent review.** `lock_spec` is SRR. The Chief's `design_review(gate)` runs
the Design Review Board, a separate agent with read and calculation tools but no authorship. It
must call `record_review` with severities, and any critical finding forces `fail`. `set_stage`
refuses Stage 2/4/5/6 without PDR, Stage 7 without CDR and COMPLETE without PRR. Results go to
REVIEWS.md.

**Engineering records.** Requirements (IDs, targets, verification methods), trace links,
DFMEA, risks and trade studies are kept as JSON in `.team/` and re-rendered to Markdown on every
change. `design_package` compiles everything into one HTML file.

**Context control.** Each specialist starts with a fresh context: its prompt, the org chart or its
boss, the blackboard summary, the spec, the shared rules and the task. Tool outputs are clipped
(`max_tool_chars`), reports are clipped (`max_report_chars`), and the Chief's history is compacted
after each turn. That keeps a 64k context sufficient on a 16 GB GPU.

**Robust tool calling.** Native OpenAI `tool_calls` are used. When a local model writes
`<tool_call>{…}</tool_call>` as text instead, it is parsed. `<think>` blocks and `reasoning_content`
become thought chunks in the panel.

**Cancellation.** The panel's Stop sends `session/cancel`. The runtime checks it before every model
call and tool call, ends the turn with `stopReason: cancelled`, and design changes already made stay
undoable in Mechatronics Studio.

**Using it outside the panel.** Set `"mstudio_fallback": {"command": "mstudio-cli", "args":
["mcp"]}` and run any ACP client (Zed, for example) against `bin/mstudio-agent`. Or use only the
workbench from Claude Code/OpenCode: `python -m workbench.mcp_server --project <folder>`.
