"""The team itself, with no UI or transport code: who is in it (roster), how work is routed
(runtime, team), its prompts (the agent briefs in app/agents) and its project memory (blackboard)."""
from .blackboard import Blackboard
from .roster import AgentDef, Roster
from .runtime import Cancelled, CadBridge, TeamRuntime
from .team import DEPARTMENTS, Team

__all__ = ["AgentDef", "Blackboard", "CadBridge", "Cancelled", "DEPARTMENTS", "Roster", "Team", "TeamRuntime"]
