"""SessionRecord: everything the daemon remembers about one agent (a managed session), and its JSON.

Records outlive the daemon (see store.py), so a session can be found and
resumed after a restart by its managed id or its Claude session id. Each
record is one agent in spec 9's `agents.json`: main, a manager, or an adopted
session. Fields added after the old `sessions.json` format have defaults, so
an old record reads back as a manager.
"""

import logging
from dataclasses import asdict, dataclass, field, fields
from enum import StrEnum
from typing import Any

from claude_sessions.daemon.room_mark import UNKNOWN_ROOM, RoomMark, stronger
from claude_sessions.daemon.session.private.job import PrivateJob
from claude_sessions.daemon.session.record_checks import check_types, drop_bad_cli_total
from claude_sessions.daemon.session.work import Work
from claude_sessions.ipc import MAX_STATUS_TEXTS

logger = logging.getLogger(__name__)

# A long final report is kept whole up to this size; status is for reading
# what Claude said, and the full transcript stays in ~/.claude/projects.
MAX_TEXT_CHARS = 8000
TRUNCATED_MARK = "\n[… truncated]"
# Fields kept in memory only: a new key in a record would make an older daemon drop the agent.
# store.py saves them in maps beside the records.
NOT_SAVED = (
    "room_mark",
    "owner_request",
    "needs_owner_at",
    "model_why",
    "work",
    "private",
    "first_prompts",
    "is_sending_first",
    "named",
)


class AgentRole(StrEnum):
    """What an agent is for (spec 7.1-7.3)."""

    MAIN = "main"  # The one orchestrator; at most one exists.
    MANAGER = "manager"  # Runs one job; main creates it.
    ADOPTED = "adopted"  # A Claude session started elsewhere, taken over as a manager.
    ROOM_AGENT = "room_agent"  # One room's agent (daemon.rooms); hidden from the tree.
    ROOM_REQUEST = "room_request"  # One member's request run here (daemon.rooms); under main.
    HELPER = "helper"  # A builder or reviewer Signal runs for a manager (daemon.helpers).


class SessionState(StrEnum):
    """Where a managed session is in its life."""

    IDLE = "idle"  # Live, waiting for the next prompt.
    WORKING = "working"  # Live, starting up or running a turn.
    AWAITING_PERMISSION = "awaiting_permission"  # Live, a tool call waits for the owner.
    ASKING = "asking"  # Live, an AskUserQuestion waits for the owner's answer.
    STOPPED = "stopped"  # No CLI process; can be resumed.
    ERROR = "error"  # The last turn failed, or the CLI died (then not live).


@dataclass
class SessionRecord:
    """One managed session's metadata. Mutable: the session updates it as it runs.

    Attributes:
        id: The daemon's id for the session, e.g. "s-1a2b3c4d".
        repo_name: The repo folder's name, e.g. "OtherRepo".
        repo_path: Absolute path the session runs in.
        claude_session_id: The Claude Code session UUID (transcript name; used to resume).
        model: The requested model, or None for the settings' default.
        permission_mode: "default", "acceptEdits" or "plan".
        state: Current state.
        created_at: Creation time, seconds since the epoch.
        updated_at: Last change, seconds since the epoch.
        cost_usd: Total cost reported by the CLI across this record's runs.
        cli_total_usd: The CLI's running total for claude_session_id as last counted,
            where a resume starts from (see cost.py); None: unknown.
        last_texts: The newest assistant texts, oldest first, at most MAX_STATUS_TEXTS.
        error: The last failure, when state is ERROR.
        role: Main, manager or adopted.
        name: A short label for the tree; "" shows the repo name instead.
        parent: The id of the agent that created this one (main, for its managers), or None.
        worktree: The git worktree the agent works in, or None.
        branch: The branch it works on, or None.
        ctx_pct: Context window use in percent, or None until known.
        current_task: What it is doing now, in a line, or None.
        compaction_count: How many times its context was compacted.
        last_handoff: Path of its latest handoff doc, or None.
        progress_pct: How far along its job is, 0-100, as it reported (report_progress), or None.
        next_step: Its next step in one line, as it reported, or None.
        scratch: Whether it is a scratch manager: never commits or lands, worktree thrown away.
        last_interaction_at: When the owner or main last messaged or opened it (epoch s), or None.
        pinned_at: When the owner pinned it (epoch s); None: not pinned.
        message_seq: Visible chat messages so far (the newest one's id); never reused.
        last_message_at: When the newest visible message came (epoch s); None: none yet.
        last_read_message_id: The message_seq the owner last saw.
        room_origin: The room (64 hex) this agent first served; sticky (spec decision 84):
            set once by the daemon, never cleared or changed, not updatable through ops.
        room_policy: A room agent's or request's {"mode", "picks", "folder", "full_auto"},
            else None.
        room_mark: The room mark (daemon.room_mark), or None. Only ever raised (add_mark).
        owner_request: The owner_start request that made it, or None.
        needs_owner_at: When it last said it needs the owner (epoch s); None: it doesn't.
        model_why: Why it runs on this model, in a sentence, or None.
        work: The job it was started for (work.py).
        private: Set for a private job (daemon.private), never cleared; else None.
        first_prompts, is_sending_first: See daemon.session.saved.first_prompts.
        named: The id of the owner's setup it was made from (claude_sessions.named), or None.
    """

    id: str
    repo_name: str
    repo_path: str
    claude_session_id: str
    model: str | None
    permission_mode: str
    state: SessionState
    created_at: float
    updated_at: float
    cost_usd: float = 0.0
    cli_total_usd: float | None = None
    last_texts: list[str] = field(default_factory=list)
    error: str | None = None
    role: AgentRole = AgentRole.MANAGER
    name: str = ""
    parent: str | None = None
    worktree: str | None = None
    branch: str | None = None
    ctx_pct: float | None = None
    current_task: str | None = None
    compaction_count: int = 0
    last_handoff: str | None = None
    progress_pct: int | None = None
    next_step: str | None = None
    scratch: bool = False
    last_interaction_at: float | None = None  # Last message/open by the owner or main (epoch s).
    pinned_at: float | None = None  # When it was pinned (epoch s); None: not pinned.
    message_seq: int = 0  # Visible chat messages so far (the newest one's id).
    last_message_at: float | None = None  # When the newest visible message came (epoch s).
    last_read_message_id: int = 0  # The message_seq the owner last saw.
    room_origin: str | None = None  # Sticky room-origin tag (decision 84).
    room_policy: dict[str, Any] | None = None  # A room agent's mode, picks and folder.
    room_mark: RoomMark | None = None  # Not saved in the record (NOT_SAVED).
    owner_request: str | None = None  # Not saved in the record.
    needs_owner_at: float | None = None  # Not saved in the record.
    model_why: str | None = None  # Not saved in the record.
    work: Work = field(default_factory=Work)  # Not saved in the record.
    private: PrivateJob | None = None  # Saved only in private-agents.json.
    first_prompts: list[str] = field(default_factory=list)  # Not saved in the record.
    is_sending_first: bool = False  # Not saved in the record.
    named: str | None = None  # Not saved in the record.

    @property
    def is_private(self) -> bool:
        """Whether nothing it was given or wrote may leave this PC."""
        return self.private is not None

    def add_mark(self, mark: RoomMark | None) -> bool:
        """Raise the room mark to `mark` (never lower it).

        A spreading mark also sets room_origin, so a daemon from before marks keeps it.

        Returns:
            True when anything changed.
        """
        before = (self.room_mark, self.room_origin)
        self.room_mark = stronger(self.room_mark, mark)
        if self.room_mark is not None and self.room_mark.does_spread and self.room_origin is None:
            self.room_origin = self.room_mark.room or UNKNOWN_ROOM
        return before != (self.room_mark, self.room_origin)

    def note_message(self, now: float) -> None:
        """Count one visible chat message: message_seq += 1, last_message_at = now."""
        self.message_seq += 1
        self.last_message_at = now

    @property
    def unread(self) -> int:
        """Visible messages the owner has not seen yet."""
        return max(0, self.message_seq - self.last_read_message_id)

    def add_text(self, text: str) -> None:
        """Keep one assistant text, capped in size, dropping the oldest beyond MAX_STATUS_TEXTS.

        Args:
            text: The text block Claude wrote.
        """
        if len(text) > MAX_TEXT_CHARS:
            text = text[:MAX_TEXT_CHARS] + TRUNCATED_MARK
        self.last_texts.append(text)
        del self.last_texts[:-MAX_STATUS_TEXTS]

    def to_json(self) -> dict[str, Any]:
        """The record as JSON-ready data."""
        data = asdict(self)
        for name in NOT_SAVED:
            del data[name]
        data["state"] = self.state.value
        data["role"] = self.role.value
        return data

    @classmethod
    def from_json(cls, data: Any) -> "SessionRecord":
        """Rebuild a record from to_json() output read back from disk.

        Keys that aren't fields (a later version's) are left out, with a warning.

        Args:
            data: One decoded JSON object.

        Returns:
            The record.

        Raises:
            ValueError: A field is missing or has the wrong type.
        """
        if not isinstance(data, dict):
            raise ValueError("a session record must be a JSON object")
        unknown = unknown_keys(data)
        if unknown:
            # One new key from a later version must not cost the whole agent.
            logger.warning(
                "Ignoring unknown keys in session record %r: %s",
                data.get("id"),
                ", ".join(sorted(unknown)),
            )
            data = {key: value for key, value in data.items() if key not in unknown}
        try:
            # An old sessions.json record has no role: it was a manager.
            role = AgentRole(data.get("role", AgentRole.MANAGER))
            record = cls(**{**data, "state": SessionState(data["state"]), "role": role})
        except (KeyError, TypeError) as error:
            raise ValueError(f"malformed session record: {error}") from error
        check_types(record)
        drop_bad_cli_total(record)
        return record


def unknown_keys(data: dict[str, Any]) -> set[str]:
    """The keys of a saved record that aren't fields of SessionRecord.

    Args:
        data: One decoded record object.

    Returns:
        The names from_json() leaves out; empty for a record this version wrote.
    """
    saved = {known.name for known in fields(SessionRecord)} - set(NOT_SAVED)
    return set(data) - saved
