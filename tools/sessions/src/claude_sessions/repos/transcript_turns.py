"""read_conversation_turns: how far one Claude session's conversation got, from its transcript.

Part of claude_sessions.repos. daemon.lifecycle asks it whether an agent's current
conversation has a reply yet, to choose between resuming it and its handoff doc.
"""

import json
import logging
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from claude_sessions.repos.room_sessions import prompt_texts, transcripts_by_id

logger = logging.getLogger(__name__)

# The CLI's own stand-in replies (API errors, "No response requested.") aren't the model's.
_SYNTHETIC_MODEL = "<synthetic>"


@dataclass(frozen=True)
class ConversationTurns:
    """What a transcript says about a conversation.

    Attributes:
        has_reply: The model has answered at least once, even if it was cut off after.
        last_prompt: The newest prompt's text ("" when there is none).
        last_prompt_at: When it was sent, seconds since the epoch, if recorded.
    """

    has_reply: bool
    last_prompt: str
    last_prompt_at: float | None


def read_conversation_turns(session_id: str) -> ConversationTurns | None:
    """Read a session's transcript (the newest one, when several folders hold the id).

    Reads the whole file, so call it off the event loop.

    Args:
        session_id: The Claude session UUID.

    Returns:
        The turns, or None when there is no transcript or it can't be read.
    """
    paths = transcripts_by_id().get(session_id, [])
    if not paths:
        return None
    try:
        return _turns_of(max(paths, key=lambda path: path.stat().st_mtime))
    except OSError as error:
        logger.warning("Can't read the transcript of %s: %s", session_id, error)
        return None


def _turns_of(path: Path) -> ConversationTurns:
    """Scan one transcript; a line that can't be parsed (cut off by a crash) is skipped."""
    has_reply, last_prompt, last_prompt_at = False, "", None
    with path.open(encoding="utf-8", errors="replace") as lines:
        for line in lines:
            try:
                entry = json.loads(line)
            except (ValueError, RecursionError):
                continue
            if not isinstance(entry, dict) or entry.get("isSidechain"):
                continue
            if texts := prompt_texts(entry):
                last_prompt, last_prompt_at = "\n".join(texts), _time_of(entry)
            has_reply = has_reply or _is_model_reply(entry)
    return ConversationTurns(has_reply, last_prompt, last_prompt_at)


def _is_model_reply(entry: dict[str, Any]) -> bool:
    """True for a line of a reply from the model, finished or not."""
    message = entry.get("message")
    if entry.get("type") != "assistant" or entry.get("isApiErrorMessage"):
        return False
    return isinstance(message, dict) and message.get("model") != _SYNTHETIC_MODEL


def _time_of(entry: dict[str, Any]) -> float | None:
    """The line's timestamp as seconds since the epoch, or None when it has none."""
    try:
        return datetime.fromisoformat(entry["timestamp"]).timestamp()
    except (KeyError, TypeError, ValueError):
        return None
