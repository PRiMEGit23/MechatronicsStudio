"""Mark answers whose numbers nothing backs up.

An answer with numbers, given without one successful tool call (calculation, library, material or
CAD lookup) and without a link to a source, is the model's own guess: it is marked "estimate".
The Studio chat applies the same rule itself (crates/ui-egui/src/agent_chat/estimate.rs); this one
covers LM Studio's chat and the command line.
"""
from __future__ import annotations

import re

NOTE = "Estimate: no tool or source is behind these numbers. Verify them before manufacturing."

_FENCE = re.compile(r"```.*?(```|\Z)", re.S)
_LIST = re.compile(r"^\s*(?:(?:\d+[.)]|[-*+#>]+)\s+)+", re.M)
# A number standing on its own ("3 mm", "0.5"), not one inside a name ("M3", "ESP32", "v1.2").
_NUMBER = re.compile(r"(?<![A-Za-z0-9_])(?<![A-Za-z0-9_][.,\-])[0-9]")
_LINK = re.compile(r"https?://", re.I)


def has_numbers(text: str) -> bool:
    return bool(_NUMBER.search(_LIST.sub("", _FENCE.sub("", text or ""))))


def is_estimate(text: str, tool_results: int) -> bool:
    return tool_results == 0 and has_numbers(text) and not _LINK.search(text or "")
