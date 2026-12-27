# The Mechatronics engine (behind the Engineering and Project workspaces), without a window.
# Started by Mechatronics Studio; exits at once if an engine is already running.
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from team_agent.bridge import engine_running, main  # noqa: E402
from mstudio_team.config import load_config  # noqa: E402
from pathlib import Path  # noqa: E402

if not engine_running(Path(os.path.expanduser(load_config().get("bridge", "~/mstudio-team/bridge")))):
    # the app passes --no-app-refresh: this engine then ends when the app does, even after a crash
    own = ["--parent", str(os.getppid())] if "--no-app-refresh" in sys.argv else []
    main(sys.argv[1:] + own)
