# The team roster

One Markdown file per agent. The loader (`team_agent/roster.py`) reads every `*.md` here except
this README.

```yaml
---
id: thermal_engineer            # unique, snake_case; used in delegation
name: Thermal Engineer          # shown in the panel's tool cards
department: mechanical          # folder name is just organisation; this field is what counts
role: member                    # chief (exactly one) | lead | member | reviewer
reports_to: mechanical_lead     # members: their lead's id; leads: chief_engineer
order: 6                        # optional: ordering in the org chart
summary: Motor/driver heat, enclosure temperatures, fan and heatsink sizing.   # one line, leads see it
tools: [cad_read, cad_export, cfd, calc, materials, python, project]
max_steps: 15                   # optional loop limit
model: ""                       # optional: a different model on the endpoint (e.g. a smaller one)
---
You are the **Thermal Engineer**. …your instructions…
```

Rules the runtime enforces:
- Only the Chief talks to the user, writes and locks the spec, and delegates to leads.
- Leads delegate only to members whose `reports_to` is them, and may `consult_lead` another lead.
- No lead or member work starts before the spec is LOCKED (Phase 0 gate).
- Members can't delegate. Their final message is their report.

Tool groups: `cad_full` (all Mechatronics Studio tools), `cad_read` (inspect/measure/screenshot/find/skills),
`cad_export`, `project` (read/write files in the project), `calc` (eng_calc library + systems_calc),
`materials`, `library`, `python`, `fea`, `cfd`, `spice`, `kicad`, `firmware`, `ros2`, `quality`
(requirements, traceability, FMEA, risks, trade studies), `cost` (BOM roll-up), `docs` (design
package). Everyone gets the blackboard (`read_spec`, `log_decision`, `raise_issue`).

A `reviewer` (the Design Review Board) is called only through the Chief's `design_review` tool and
records its verdict with `record_review`. Gates: SRR = spec lock; PDR before Stage 2/4/5/6; CDR
before Stage 7; PRR before COMPLETE.

Ideas for more members: Battery Engineer (electronics), Industrial Designer (mechanical),
Pneumatics/Hydraulics Engineer, Compliance Engineer (systems), Cloud/IoT Engineer (communication).
