"""Argument specs shared by several ops (the session id and the prompt).

Op modules import these at discovery time, after ipc.protocol has loaded, so
importing the protocol's caps here makes no import cycle.
"""

import re

from claude_sessions.ipc.ops.spec import ArgSpec
from claude_sessions.ipc.protocol import MAX_PROMPT_CHARS, ProtocolError

# Managed ids ("s-1a2b3c4d") and Claude session UUIDs both fit this shape.
ID_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")
ID_MAX_CHARS = 64


def check_session_id(value: str) -> None:
    """Refuse anything that isn't a managed id or Claude session UUID.

    Raises:
        ProtocolError: value doesn't match ID_PATTERN.
    """
    if not ID_PATTERN.fullmatch(value):
        raise ProtocolError(f"{value!r} isn't a session id")


def session_id_arg(name: str) -> ArgSpec:
    """A required session-id argument called name."""
    return ArgSpec(name, str, max_chars=ID_MAX_CHARS, check=check_session_id)


ID = session_id_arg("id")
PROMPT = ArgSpec("prompt", str, max_chars=MAX_PROMPT_CHARS)
