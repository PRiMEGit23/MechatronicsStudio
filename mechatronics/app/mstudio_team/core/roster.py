"""Load the team from agents/**/*.md.

Each file: a front-matter block between '---' lines, then the agent's system prompt.

    ---
    id: cae_engineer
    name: CAE Engineer
    department: mechanical          # chief | mechanical | electronics | communication | <your own>
    role: member                    # chief | lead | member | reviewer
    reports_to: mechanical_lead
    summary: FEA/CFD of parts and assemblies; validates stiffness, strength and thermal margins.
    tools: [cad_read, fea, cfd, materials, calc, project]
    max_steps: 20                   # optional
    order: 1                        # optional: display/ordering among peers
    model: ""                       # optional: per-agent model name on the same/another endpoint
    ---
    You are ...

Add a team member by dropping a new .md file in the department folder. No code changes.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class AgentDef:
    id: str
    name: str
    department: str
    role: str
    reports_to: str
    summary: str
    tools: list[str]
    prompt: str
    max_steps: int = 20
    model: str = ""
    path: str = ""
    icon: str = ""
    order: int = 99


def _value(v: str):
    v = v.strip()
    if v.startswith("[") and v.endswith("]"):
        return [x.strip().strip("'\"") for x in v[1:-1].split(",") if x.strip()]
    if v.isdigit():
        return int(v)
    return v.strip("'\"")


def parse(path: Path) -> AgentDef:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        raise ValueError(f"{path}: missing front matter")
    _, fm, body = text.split("---", 2)
    meta = {}
    for line in fm.splitlines():
        line = line.split(" #", 1)[0].rstrip()
        if ":" in line and not line.lstrip().startswith("#"):
            k, v = line.split(":", 1)
            meta[k.strip()] = _value(v)
    for req in ("id", "name", "department", "role"):
        if req not in meta:
            raise ValueError(f"{path}: front matter needs '{req}'")
    return AgentDef(id=meta["id"], name=meta["name"], department=meta["department"], role=meta["role"],
                    reports_to=meta.get("reports_to", ""), summary=meta.get("summary", ""),
                    tools=meta.get("tools", []) or [], prompt=body.strip(),
                    max_steps=int(meta.get("max_steps", 20)), model=meta.get("model", "") or "",
                    path=str(path), icon=meta.get("icon", ""), order=int(meta.get("order", 99)))


class Roster:
    def __init__(self, folder: Path):
        self.folder = folder
        self.agents: dict[str, AgentDef] = {}
        for f in sorted(folder.rglob("*.md")):
            if f.name.lower() == "readme.md":
                continue
            a = parse(f)
            if a.id in self.agents:
                raise ValueError(f"duplicate agent id {a.id} in {f}")
            self.agents[a.id] = a
        chiefs = [a for a in self.agents.values() if a.role == "chief"]
        if len(chiefs) != 1:
            raise ValueError(f"exactly one agent must have role: chief (found {len(chiefs)})")
        self.chief = chiefs[0]

    def leads(self) -> list[AgentDef]:
        return sorted((a for a in self.agents.values() if a.role == "lead"), key=lambda a: (a.order, a.id))

    def members_of(self, lead_id: str) -> list[AgentDef]:
        return sorted((a for a in self.agents.values() if a.reports_to == lead_id), key=lambda a: (a.order, a.id))

    def label(self, a: AgentDef) -> str:
        if a.role == "chief":
            return a.name
        if a.role == "reviewer":
            return a.name
        dept = a.department.capitalize()
        return f"{dept} › {a.name}" if a.role == "member" else f"{dept} Lead"

    def org_chart(self) -> str:
        lines = [f"{self.chief.name} (chief)"]
        for l in self.leads():
            lines.append(f"├─ {l.name} [{l.id}] — {l.summary}")
            for m in self.members_of(l.id):
                lines.append(f"│   ├─ {m.name} [{m.id}] — {m.summary}")
        for rv in self.reviewers():
            lines.append(f"└─ {rv.name} [{rv.id}] (independent) — {rv.summary}")
        return "\n".join(lines)

    def reviewers(self) -> list[AgentDef]:
        return [a for a in self.agents.values() if a.role == "reviewer"]
