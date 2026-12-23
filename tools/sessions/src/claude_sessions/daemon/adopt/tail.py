"""Reads a live session's replies from its transcript, as the session writes them.

Only the process that opened a session (VS Code, a terminal) sees its token
stream. Everyone else reads the transcript, which gets each content block
whole once it is finished, so an adopted live session's replies arrive one
block at a time (plan D11). Entries map to the same agent events an SDK
manager's do: text blocks become AssistantText, tool calls ToolUse. Subagent
(sidechain) entries, user turns and bookkeeping entries are skipped.
"""

import json
import logging
from pathlib import Path
from typing import Any

from claude_sessions.agents import AgentEvent, AssistantText, ToolUse

logger = logging.getLogger(__name__)

NEWLINE = b"\n"
ASSISTANT_TYPE = "assistant"


def find_transcript(projects_dir: Path, session_id: str) -> Path | None:
    """The transcript of a Claude session, or None before it has one.

    Globbed rather than built from the cwd, since VS Code and the CLI name the
    same folder's project with a different drive-letter case (C-- and c--).

    Args:
        projects_dir: The transcripts folder (repos.default_projects_dir()).
        session_id: The Claude session id.

    Returns:
        The newest matching `<project>/<session_id>.jsonl`, or None.
    """
    matches = list(projects_dir.glob(f"*/{session_id}.jsonl"))
    return max(matches, key=lambda path: path.stat().st_mtime, default=None)


class TranscriptTail:
    """Yields the entries appended to one transcript since the last read."""

    def __init__(self, path: Path, is_from_end: bool) -> None:
        """Start at the end of what is there (only new replies), or at the start.

        Args:
            path: The transcript.
            is_from_end: Skip what the file holds now (the history before adoption).
        """
        self.path = path
        self._offset = path.stat().st_size if is_from_end else 0

    def read_new(self) -> list[dict[str, Any]]:
        """Every complete line added since the last read, parsed.

        A line still being written (no newline yet) is left for the next read.
        Lines that aren't JSON objects are skipped.

        Raises:
            OSError: The transcript can't be read.
        """
        # TODO: a huge line still being written (a big tool result) is re-read whole
        # every poll until its newline lands; keep the partial bytes instead if that
        # shows up in profiles. A transcript that shrinks (rewritten in place) leaves
        # the offset past its end, so nothing new is read: reset to 0 when the size
        # drops below the offset, once Claude Code is seen doing that.
        with self.path.open("rb") as stream:
            stream.seek(self._offset)
            data = stream.read()
        complete = data[: data.rfind(NEWLINE) + 1]
        self._offset += len(complete)
        entries = []
        for line in complete.splitlines():
            try:
                entry = json.loads(line)
            except ValueError:
                logger.debug("Skipping a transcript line that isn't JSON in %s", self.path.name)
                continue
            if isinstance(entry, dict):
                entries.append(entry)
        return entries


def entry_events(entry: dict[str, Any]) -> list[AgentEvent]:
    """The agent events one transcript entry shows ([] for anything but main's replies).

    Args:
        entry: One parsed transcript line.
    """
    if entry.get("type") != ASSISTANT_TYPE or entry.get("isSidechain"):
        return []
    message = entry.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, list):
        return []
    message_id = message.get("id") if isinstance(message.get("id"), str) else None
    events: list[AgentEvent] = []
    for block in content:
        if not isinstance(block, dict):
            continue
        if block.get("type") == "text" and isinstance(block.get("text"), str):
            if block["text"].strip():
                events.append(AssistantText(block["text"], message_id))
        elif block.get("type") == "tool_use" and isinstance(block.get("input"), dict):
            events.append(
                ToolUse(str(block.get("id", "")), str(block.get("name", "")), block["input"])
            )
    return events
