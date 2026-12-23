"""Which tool calls and prompts load room text: whoever makes one is marked (spec 807).

The rooms MCP tools that hand over members' messages or answers, and skills imported from a
room. When the console installs such a skill it writes MARKER, holding the room id,
into the skill's folder. A room skill can't bring or fake it: no name in one may
start with a dot. These functions say which room a tool call or a prompt would
load text from.
"""

import os
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from claude_sessions.daemon.room_mark.mark import UNKNOWN_ROOM, clean_room

MARKER = ".signal-room"
# The rooms tools that give back other members' messages or answers. room_list, intent_start
# and wip_peers give only names, file paths and task lines, and don't mark (README.md).
_READING_TOOLS = frozenset({"mcp__rooms__room_read", "mcp__rooms__ask_member_agent"})
# A room id is 64 characters; a longer marker is damaged anyway.
_MARKER_READ_BYTES = 100


def skills_dir() -> Path:
    """$CLAUDE_CONFIG_DIR/skills, or ~/.claude/skills, as repos/claude_projects.py does."""
    config_dir = os.environ.get("CLAUDE_CONFIG_DIR")
    return (Path(config_dir) if config_dir else Path.home() / ".claude") / "skills"


def room_of_skill(name: str) -> str | None:
    """The room the installed skill called name came from.

    Returns:
        The room id, "unknown" for a marker that can't be read or isn't a room id,
        or None when the name isn't a plain folder name or has no marker.
    """
    if not name or name.startswith(".") or any(mark in name for mark in "/\\:\0"):
        return None
    return _room_of_folder(skills_dir() / name)


def room_of_call(tool: str, tool_input: Mapping[str, Any], cwd: str | None = None) -> str | None:
    """The room a tool call loads text from: a rooms tool that reads it, a Skill call, or a
    Read of a file in a folder with a marker (wherever it is: a copied folder brings its
    marker along).

    Args:
        tool: The tool's name. tool_input: Its input.
        cwd: Where the agent runs, for a Read of a relative path.
    """
    if tool in _READING_TOOLS:
        room = tool_input.get("room")
        return (clean_room(room) if isinstance(room, str) else None) or UNKNOWN_ROOM
    if tool == "Skill":
        name = tool_input.get("skill")
        return room_of_skill(name.removeprefix("/")) if isinstance(name, str) else None
    if tool == "Read":
        return _room_above(tool_input.get("file_path"), cwd)
    return None


def room_of_prompt(prompt: str) -> str | None:
    """The room of the skill a prompt starts with (`/name`, which the CLI expands itself)."""
    if not prompt.startswith("/"):
        return None
    words = prompt[1:].split(maxsplit=1)
    return room_of_skill(words[0]) if words else None


def _room_above(file_path: object, cwd: str | None) -> str | None:
    """The room of the outermost marked folder above file_path, else None.

    The outermost, so a marker a stranger nested inside the skill can't choose the
    room that is shown."""
    if not isinstance(file_path, str):
        return None
    path = _as_opened(file_path, cwd)
    # Two leading slashes is a network path: looking at it could block the daemon.
    if path.replace("\\", "/").startswith("//") or not os.path.isabs(path):
        return None
    try:
        folders = Path(path).resolve().parents
    except (OSError, ValueError, RuntimeError):
        return None  # Not a path that can be read at all.
    # parents runs from the nearest folder outwards.
    rooms = (_room_of_folder(folder) for folder in reversed(folders))
    return next((room for room in rooms if room is not None), None)


def _as_opened(file_path: str, cwd: str | None) -> str:
    """The path the Read tool opens for `file_path`, which also takes `~`, a path relative
    to where the agent runs, `/c/...` and the `\\\\?\\` prefix."""
    path = file_path.replace("\\", "/")
    if path.startswith("//?/"):
        path = path.removeprefix("//?/")
        if path.upper().startswith("UNC/"):
            return "//" + path[4:]
    if path == "~" or path.startswith("~/"):
        path = os.path.expanduser(path)
    if os.name == "nt" and (drive := re.match(r"/([A-Za-z])/", path)):
        path = f"{drive[1]}:/{path[3:]}"
    if cwd and not path.startswith("/") and not os.path.isabs(path):
        path = os.path.join(cwd, path)
    return path


def _room_of_folder(folder: Path) -> str | None:
    """The room in this folder's marker, "unknown" for a damaged one, None without one."""
    marker = folder / MARKER
    if not os.path.lexists(marker):
        return None
    try:
        with marker.open("rb") as file:
            text = file.read(_MARKER_READ_BYTES).decode("ascii").strip()
    except (OSError, UnicodeDecodeError):
        return UNKNOWN_ROOM
    return clean_room(text) or UNKNOWN_ROOM
