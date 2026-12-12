# The engineering team as an ACP agent, for Mechatronics Studio's Assistant panel.
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from team_agent.acp_server import main  # noqa: E402

main()
