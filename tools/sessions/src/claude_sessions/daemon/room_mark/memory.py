"""ConversationMemory: what Signal remembers about each conversation (Claude session id).

It is saved in agents.json beside the records, so a mark outlives the record it
was set on: a removed manager that is reopened is still marked.
"""

import logging
from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Any

from claude_sessions.daemon.room_mark.mark import UNREADABLE, RoomMark, stronger

logger = logging.getLogger(__name__)

# Past this many conversations the oldest are forgotten, unmarked ones first.
MAX_ENTRIES = 2000


@dataclass(frozen=True)
class Conversation:
    """One remembered conversation.

    Attributes:
        mark: Its mark, or None for one of ours that is unmarked.
        owner_request: The owner_start request that made it, or None.
        seen: Last save with a record on it (epoch s).
    """

    mark: RoomMark | None = None
    owner_request: str | None = None
    seen: float = 0.0


class ConversationMemory:
    """Conversations by Claude session id."""

    def __init__(self, entries: Mapping[str, Conversation] | None = None) -> None:
        """Args: entries: The conversations to start with."""
        self._entries = dict(entries or {})

    @classmethod
    def from_json(cls, data: object, now: float) -> "ConversationMemory":
        """Rebuild from to_json() output. A bad entry becomes an UNREADABLE one.

        Args:
            data: The decoded "conversations" object; anything else gives an empty memory.
            now: The current time (epoch s).
        """
        if not isinstance(data, dict):
            return cls()
        return cls({key: _conversation(entry, now) for key, entry in data.items()})

    def to_json(self) -> dict[str, Any]:
        """The memory as JSON-ready data, by Claude session id."""
        return {
            key: {
                "mark": None if entry.mark is None else entry.mark.to_json(),
                "owner_request": entry.owner_request,
                "seen": entry.seen,
            }
            for key, entry in self._entries.items()
        }

    def get(self, claude_session_id: str) -> Conversation | None:
        """What is remembered about this conversation, or None."""
        return self._entries.get(claude_session_id)

    def note(
        self,
        claude_session_id: str,
        mark: RoomMark | None,
        owner_request: str | None,
        now: float,
    ) -> None:
        """Remember a conversation, never lowering its mark or forgetting its request."""
        old = self._entries.get(claude_session_id, Conversation())
        self._entries[claude_session_id] = replace(
            old,
            mark=stronger(old.mark, mark),
            owner_request=owner_request or old.owner_request,
            seen=now,
        )

    def prune(self, keep: set[str]) -> None:
        """Above MAX_ENTRIES, forget the oldest: unmarked first, then unknown_history, then
        spreading marks. A forgotten one comes back as unknown_history, still refused the
        desktop.

        Args:
            keep: Ids never dropped (the records being saved).
        """
        excess = len(self._entries) - MAX_ENTRIES
        if excess <= 0:
            return
        droppable = sorted(
            (key for key in self._entries if key not in keep),
            key=lambda key: (_rank(self._entries[key].mark), self._entries[key].seen),
        )
        for key in droppable[:excess]:
            del self._entries[key]


def _rank(mark: RoomMark | None) -> int:
    """The order prune() drops entries in."""
    if mark is None:
        return 0
    return 2 if mark.does_spread else 1


def _conversation(entry: object, now: float) -> Conversation:
    """One saved entry; a bad one is remembered as unreadable rather than forgotten."""
    try:
        if not isinstance(entry, dict):
            raise ValueError("an entry must be an object")
        raw, request, seen = entry["mark"], entry.get("owner_request"), entry.get("seen", 0.0)
        mark = None if raw is None else RoomMark.from_json(raw, now)
    except (KeyError, ValueError) as error:
        logger.warning("A saved conversation mark can't be read: %s", error)
        return Conversation(mark=UNREADABLE)
    if not (isinstance(seen, int | float) and not isinstance(seen, bool) and 0 <= seen <= now):
        seen = now
    return Conversation(mark, request if isinstance(request, str) else None, seen)
