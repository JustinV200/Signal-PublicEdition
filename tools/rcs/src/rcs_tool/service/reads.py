"""ReadService: the read operations behind both the MCP tools and the CLI mirror.

Inputs are checked here, at the boundary, and user text always goes after `--`
on gmcli's command line. Before pairing, and when gmcli says the pairing
expired or the phone is offline, a read returns a plain status result instead
of failing, so an agent can tell the owner what to do. The owner channel (the owner's
commands to the agent) is hidden: left out of lists and search, and read by id
it's "not found", the same as an id that doesn't exist (DESIGN.md 9.1).
"""

import json
from collections.abc import Callable
from datetime import datetime, timedelta

from signal_jsonstate import StateFileError

from rcs_tool.config import StatePaths
from rcs_tool.engine import (
    MESSAGES,
    Engine,
    EngineError,
    EngineErrorKind,
    check_conversation_id,
    parse_conversation,
    parse_conversations,
    parse_messages,
    parse_search_hits,
)
from rcs_tool.owner import load_channel_id
from rcs_tool.views import conversations_text, read_text, search_text

DEFAULT_CONVERSATIONS = 20
DEFAULT_MESSAGES = 30
DEFAULT_MATCHES = 20
CONVERSATION_LIMITS = (1, 100)
MESSAGE_LIMITS = (1, 200)
MATCH_LIMITS = (1, 50)
MAX_QUERY_CHARS = 500
BEFORE_EXAMPLE = "2026-11-13T09:15:02.123-05:00"
# Enough to name the conversations behind any search's matches.
NAME_LOOKUP_LIMIT = 500
_PLAIN_KINDS = frozenset(
    {EngineErrorKind.NOT_PAIRED, EngineErrorKind.NEEDS_REPAIR, EngineErrorKind.PHONE_OFFLINE}
)


def plain_status(kind: EngineErrorKind) -> str:
    """A result that says why there's no data, as JSON: {"status": ..., "message": ...}."""
    return json.dumps({"status": kind.value, "message": MESSAGES[kind]})


class ReadService:
    """Lists, reads and searches the local text archive through gmcli."""

    def __init__(self, engine: Engine, paths: StatePaths) -> None:
        """Args: engine: runs gmcli; paths: where the session is (only its presence is checked)."""
        self._engine = engine
        self._paths = paths

    def conversations(self, limit: int = DEFAULT_CONVERSATIONS, unread_only: bool = False) -> str:
        """Recent conversations, framed. Raises ValueError (bad limit) or EngineError."""
        _check_range("limit", limit, CONVERSATION_LIMITS)
        args = ["chats", "list", "--limit", str(limit)]
        if unread_only:
            args.append("--unread-only")
        return self._guarded(lambda: self._conversations(args))

    def read(self, conversation_id: str, limit: int = DEFAULT_MESSAGES, before: str = "") -> str:
        """One conversation's messages, oldest first, framed.

        Args:
            conversation_id: From conversations or search.
            limit: How many of the newest messages (before `before`) to return.
            before: "" for the newest, or a message's `time` to page back past it.

        Raises:
            ValueError: A bad id, limit or time.
            EngineError: gmcli failed (other than the plain-status kinds).
        """
        check_conversation_id(conversation_id)
        _check_range("limit", limit, MESSAGE_LIMITS)
        until = _until(before) if before else ""
        return self._guarded(lambda: self._read(conversation_id, limit, until))

    def search(self, query: str, limit: int = DEFAULT_MATCHES) -> str:
        """Full-text (FTS5) matches across all conversations, newest first, framed.

        Raises:
            ValueError: An empty or too long query, or a bad limit.
            EngineError: gmcli failed (bad FTS5 syntax is BAD_REQUEST).
        """
        if not query.strip() or len(query) > MAX_QUERY_CHARS:
            raise ValueError(f"query must be 1-{MAX_QUERY_CHARS} characters")
        _check_range("limit", limit, MATCH_LIMITS)
        return self._guarded(lambda: self._search(query, limit))

    def _conversations(self, args: list[str]) -> str:
        hidden = self._hidden_id()
        listed = parse_conversations(self._run(args))
        return conversations_text([c for c in listed if c.id != hidden])

    def _read(self, conversation_id: str, limit: int, until: str) -> str:
        if conversation_id == self._hidden_id():
            raise EngineError(EngineErrorKind.NOT_FOUND)
        shown = self._run(["chats", "show", "--limit", "1", "--", conversation_id])
        if not isinstance(shown, dict):
            raise EngineError(EngineErrorKind.BAD_OUTPUT)
        conversation = parse_conversation(shown.get("conversation"))
        args = ["messages", "list", f"--conv={conversation_id}", "--order", "desc"]
        args += ["--limit", str(limit)]
        if until:
            args.append(f"--until={until}")
        messages = parse_messages(self._run(args))
        return read_text(conversation, messages[::-1])

    def _search(self, query: str, limit: int) -> str:
        found = self._run(["messages", "search", "--limit", str(limit), "--", query])
        listed = self._run(["chats", "list", "--limit", str(NAME_LOOKUP_LIMIT)])
        hits, conversations = parse_search_hits(found), parse_conversations(listed)
        hidden = self._hidden_id()
        shown = [hit for hit in hits if hit.conversation_id != hidden]
        return search_text(shown, {c.id: c.name for c in conversations})

    def _hidden_id(self) -> str | None:
        """The owner channel's id. An unreadable owner.json fails the read (fail closed)."""
        try:
            return load_channel_id(self._paths)
        except StateFileError:
            raise EngineError(EngineErrorKind.FAILED) from None

    def _run(self, args: list[str]) -> object:
        return self._engine.run_json(args)

    def _guarded(self, build: Callable[[], str]) -> str:
        """Run `build`, or say why it can't run: not paired, re-pair needed, phone offline."""
        if not self._paths.session.exists():
            return plain_status(EngineErrorKind.NOT_PAIRED)
        try:
            return build()
        except EngineError as error:
            if error.kind in _PLAIN_KINDS:
                return plain_status(error.kind)
            raise


def _check_range(name: str, value: int, bounds: tuple[int, int]) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or not bounds[0] <= value <= bounds[1]:
        raise ValueError(f"{name} must be {bounds[0]}-{bounds[1]}")


def _until(before: str) -> str:
    """gmcli's inclusive --until for "strictly before `before`": one millisecond earlier."""
    try:
        moment = datetime.fromisoformat(before)
    except ValueError:
        raise ValueError(f"before must be a message's time, e.g. {BEFORE_EXAMPLE}") from None
    if moment.tzinfo is None:
        moment = moment.astimezone()
    return (moment - timedelta(milliseconds=1)).isoformat("T", "milliseconds")
