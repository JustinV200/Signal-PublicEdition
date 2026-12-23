"""room_answer: whether a Claude session answered a room, so it is never opened again.

Part of claude_sessions.repos. A room run's transcript holds other members' text, and resumed
as an ordinary agent it would run with the owner's tools. It is known by its first prompt,
which the daemon writes and starts with fixed words (roles.ROOM_PROMPT_STARTS): that stays
in the transcript whatever happens to the run's records or this tool's state, and is the
same for every room role, wherever the run's folder was.
"""

import json
import logging
from enum import Enum
from pathlib import Path
from typing import Any

from claude_sessions.repos.claude_projects import default_projects_dir
from claude_sessions.roles import ROOM_PROMPT_STARTS

logger = logging.getLogger(__name__)


class RoomAnswer(Enum):
    """What a session's transcript says about whether it answered a room."""

    ROOM = "room"
    NOT_ROOM = "not_room"
    CANT_TELL = "cant_tell"  # Unreadable, damaged, or no prompt to judge by.


def transcripts_by_id(projects_dir: Path | None = None) -> dict[str, list[Path]]:
    """Every transcript by session id, for asking about many sessions: one walk, not one each."""
    found: dict[str, list[Path]] = {}
    for path in (projects_dir or default_projects_dir()).glob("*/*.jsonl"):
        found.setdefault(path.stem, []).append(path)
    return found


def room_answer(
    session_id: str,
    projects_dir: Path | None = None,
    index: dict[str, list[Path]] | None = None,
) -> RoomAnswer:
    """Whether the session answered a room.

    Args:
        session_id: A Claude session id (callers have checked its shape).
        projects_dir: Claude Code's projects folder; default the CLI's own.
        index: transcripts_by_id's result, used instead of looking the session up.

    Returns:
        NOT_ROOM for a session with no transcript: there is nothing of a room's to open.
    """
    if index is None:
        projects = projects_dir or default_projects_dir()
        paths = list(projects.glob(f"*/{session_id}.jsonl"))
    else:
        paths = index.get(session_id, [])
    answers = {_transcript_answer(path) for path in paths}
    for answer in (RoomAnswer.ROOM, RoomAnswer.CANT_TELL):
        if answer in answers:
            return answer
    return RoomAnswer.NOT_ROOM


def _transcript_answer(path: Path) -> RoomAnswer:
    """What the transcript's first readable prompt says.

    A line that can't be read is skipped, as the CLI does. It may have been the first prompt,
    so after one only a room's words still decide.
    """
    is_damaged = False
    try:
        with path.open(encoding="utf-8", errors="replace") as lines:
            for line in lines:
                try:
                    entry = json.loads(line)
                except (ValueError, RecursionError):
                    is_damaged = True
                    continue
                if texts := prompt_texts(entry):
                    if any(text.lstrip().startswith(ROOM_PROMPT_STARTS) for text in texts):
                        return RoomAnswer.ROOM
                    return RoomAnswer.CANT_TELL if is_damaged else RoomAnswer.NOT_ROOM
    except OSError as error:
        logger.warning("Can't tell whether %s answered a room: %s", path.name, error)
    return RoomAnswer.CANT_TELL


def prompt_texts(entry: Any) -> list[str]:
    """The texts of a transcript line that is a prompt; [] for any other line."""
    if not isinstance(entry, dict) or entry.get("type") != "user" or entry.get("isMeta"):
        return []
    message = entry.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if isinstance(content, str):
        return [content]
    return [
        block["text"]
        for block in (content if isinstance(content, list) else [])
        if isinstance(block, dict) and block.get("type") == "text"
    ]
