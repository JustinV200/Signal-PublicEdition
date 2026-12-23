"""Argument specs the room ops share: the room, its mode, picks, folder, run id and request fields.

A helper module beside the groups, so the registry doesn't take it for an op. Every check
raises ProtocolError, so a bad request fails before it is sent.
"""

import re
from dataclasses import replace
from pathlib import Path
from typing import Any

from claude_sessions.ipc.ops.agent_args import path_arg
from claude_sessions.ipc.ops.args import ID_MAX_CHARS, check_session_id
from claude_sessions.ipc.ops.spec import ArgSpec
from claude_sessions.ipc.protocol import ProtocolError
from claude_sessions.roles import MODES, ROOM_ID_PATTERN, check_picks

ROOM_ID_CHARS = 64
# A member's identity key, as the rooms tool writes it: 64 lowercase hex characters.
MEMBER_ID_PATTERN = re.compile(r"[0-9a-f]{64}")
# The cap on one request's text (room_request); the daemon frames it into one prompt.
REQUEST_TEXT_MAX_CHARS = 32_000
# The three ways a request's tools can be limited; exactly one is given.
REQUEST_MODES = ("picks", "full_auto", "read_only")


def check_room(value: str) -> None:
    """Refuse a room id that isn't 64 lowercase hex characters."""
    if not ROOM_ID_PATTERN.fullmatch(value):
        raise ProtocolError("a room id is 64 lowercase hex characters")


def check_mode(value: str) -> None:
    """Refuse a mode that isn't one of the four room modes."""
    if value not in MODES:
        raise ProtocolError(f"mode must be one of {', '.join(MODES)}")


def check_picks_arg(value: Any) -> None:
    """Refuse picks that aren't a short list of tool patterns."""
    try:
        check_picks(value)
    except ValueError as error:
        raise ProtocolError(str(error)) from error


def check_folder(value: str) -> None:
    """Refuse a folder that isn't an absolute path to an existing folder."""
    path = Path(value)
    if not path.is_absolute() or not path.is_dir():
        raise ProtocolError("folder must be an absolute path to an existing folder")


def check_member(value: str) -> None:
    """Refuse a member identity that isn't 64 lowercase hex characters."""
    if not MEMBER_ID_PATTERN.fullmatch(value):
        raise ProtocolError("a member identity is 64 lowercase hex characters")


def request_mode(args: dict[str, Any]) -> str:
    """Which of REQUEST_MODES a room_request asks for, after checking its folder rules.

    A full_auto or read_only given as false counts as absent. Read-only needs a folder (the
    only place its agent reads); the other two never take one (their cwd is a fresh folder
    the daemon makes), so a peer can't aim a picks or full-auto request at B's files.

    Raises:
        ProtocolError: Not exactly one mode, or a folder missing or not allowed for it.
    """
    given = [mode for mode in REQUEST_MODES if args.get(mode) not in (None, False)]
    if len(given) != 1:
        raise ProtocolError(f"give exactly one of {', '.join(REQUEST_MODES)}")
    mode = given[0]
    if (mode == "read_only") != ("folder" in args):
        raise ProtocolError("folder goes with read_only, and only with read_only")
    return mode


ROOM = ArgSpec("room", str, max_chars=ROOM_ID_CHARS, check=check_room)
MODE = ArgSpec("mode", str, is_required=False, max_chars=ID_MAX_CHARS, check=check_mode)
PICKS = ArgSpec("picks", list, is_required=False, check=check_picks_arg)
FROM_MEMBER = ArgSpec("from_member", str, max_chars=ROOM_ID_CHARS, check=check_member)
TEXT = ArgSpec("text", str, max_chars=REQUEST_TEXT_MAX_CHARS)
FULL_AUTO = ArgSpec("full_auto", bool, is_required=False)
READ_ONLY = ArgSpec("read_only", bool, is_required=False)
OPTIONAL_FOLDER = replace(path_arg("folder"), is_required=False, check=check_folder)
AGENT_ID = ArgSpec("agent_id", str, max_chars=ID_MAX_CHARS, check=check_session_id)
TURN_ID = ArgSpec("turn_id", str, max_chars=ID_MAX_CHARS, check=check_session_id)
