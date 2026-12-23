"""Argument specs the agent ops share (create_manager, ensure_main): where an agent runs and how.

A helper module beside the groups, so the registry doesn't take it for an op.
"""

from claude_sessions.approvals import validate_permission_mode
from claude_sessions.ipc.ops.spec import ArgSpec
from claude_sessions.ipc.protocol import MAX_NAME_CHARS, MAX_PATH_CHARS
from claude_sessions.models import MAX_MODEL_CHARS


def path_arg(name: str, is_required: bool = True) -> ArgSpec:
    """A folder path argument called name (the daemon checks it is inside a repo root)."""
    return ArgSpec(name, str, is_required=is_required, max_chars=MAX_PATH_CHARS)


NAME = ArgSpec("name", str, is_required=False, max_chars=MAX_NAME_CHARS)
MODEL = ArgSpec("model", str, is_required=False, max_chars=MAX_MODEL_CHARS)
# Checked on both ends: bypassPermissions and other prompt-skipping modes are always refused.
PERMISSION_MODE = ArgSpec(
    "permission_mode",
    str,
    is_required=False,
    max_chars=MAX_NAME_CHARS,
    check=validate_permission_mode,
)
