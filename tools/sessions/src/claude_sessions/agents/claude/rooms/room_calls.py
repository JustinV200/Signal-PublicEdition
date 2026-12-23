"""room_input_refusal: why a room session may not make a call of a tool its mode allows.

Part of the room hook (role_options.py). The tool list says which tools; this says which
inputs: nothing outside the room folder or in its log/, nothing in the background, no
sandbox switched off, and subagents only in their plain form on a model under the ceiling.
"""

from collections.abc import Mapping
from typing import Any

from claude_sessions.models import cap_claude, is_ceiling_readable
from claude_sessions.roles import SUBAGENT_TOOLS, is_inside_folder

# All a room's subagent call may carry. Anything else changes where or how it runs:
# `isolation` alone would put it in the cloud on the owner's account or in another folder.
SUBAGENT_KEYS = frozenset({"description", "prompt", "subagent_type", "model"})

ROOM_BACKGROUND_REFUSED_REASON = "A room's run can't leave anything running in the background."
ROOM_SUBAGENT_REFUSED_REASON = (
    "A room's subagents take only description, prompt, subagent_type and model: leave out "
    "everything else."
)
ROOM_MODEL_REFUSED_REASON = "That model is over this PC's limit: leave model out."
ROOM_SANDBOX_REFUSED_REASON = "A room's commands can't turn the sandbox off."
ROOM_FOLDER_REFUSED_REASON = (
    "Room agents can only use files inside the room folder, and not in its log folder."
)


def room_input_refusal(tool_name: str, tool_input: Any, folder: str) -> str | None:
    """Why a room may not make this call; None when it may."""
    if not isinstance(tool_input, Mapping):
        return ROOM_FOLDER_REFUSED_REASON
    if tool_input.get("run_in_background"):
        return ROOM_BACKGROUND_REFUSED_REASON
    if tool_name in SUBAGENT_TOOLS:
        if not set(tool_input) <= SUBAGENT_KEYS:
            return ROOM_SUBAGENT_REFUSED_REASON
        if "model" in tool_input and not _is_model_allowed(tool_input["model"]):
            return ROOM_MODEL_REFUSED_REASON
    # Refused even when the owner has no sandbox (theirs also forbids it: rooms/).
    if tool_input.get("dangerouslyDisableSandbox"):
        return ROOM_SANDBOX_REFUSED_REASON
    return None if is_inside_folder(tool_name, tool_input, folder) else ROOM_FOLDER_REFUSED_REASON


def _is_model_allowed(model: Any) -> bool:
    """Whether the ceiling is known and would leave this model as asked."""
    if not isinstance(model, str) or not is_ceiling_readable():
        return False
    # A room agent's subagents are always Claude's own, so only the ceiling applies.
    return cap_claude(model).words is None
