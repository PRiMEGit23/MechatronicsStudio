"""mstudio_team: the Mechatronics Studio engineering team (mechanical, electronics, communication).

One core, two ways in:
  core/        the team itself: roster, routing, prompts, project memory (no UI, no transport)
  llm.py       the one model connection (LM Studio by default; team.toml)
  mcp_server   the team as MCP tools, for LM Studio's own chat
  team_agent/  (next to this package) the Mechatronics Studio chat panel's ACP agent
"""
import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent.parent      # mechatronics/app: also holds workbench/ and agents/
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

__version__ = "0.2.0"
