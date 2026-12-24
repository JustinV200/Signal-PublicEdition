"""SessionStore: persists agent records to `.state/agents.json` (and reads the old format).

Writes are atomic (temp file + replace), so a crash mid-write never leaves a
half-written file. A file that can't be read is moved aside, not overwritten,
so the owner can inspect it; single bad records are skipped with a warning.
The daemon saves right after loading, so a file holding anything load leaves out
(a bad record, an unknown key) is first copied beside it. Anyone who only reads
loads with is_read_only, which writes nothing.
Only the newest MAX_STORED_SESSIONS records (plus any older live ones) are
written, as compact JSON, so the file stays small however long the daemon runs.
Main and the owner's named managers are never dropped. Beside the records are the maps
of saved/, such as what is remembered about each conversation (room marks).
The old `sessions.json` format (version 1, a "sessions" list) still loads, its records
as managers; migrate.py moves such a file to `agents.json` once.
"""

import json
import logging
import os
import time
from collections.abc import Iterable
from pathlib import Path

from claude_sessions.daemon.room_mark import Conversation
from claude_sessions.daemon.session.private.store import PrivateStore
from claude_sessions.daemon.session.record import (
    AgentRole,
    SessionRecord,
    SessionState,
    unknown_keys,
)
from claude_sessions.daemon.session.saved import (
    FIRST_PROMPTS_KEY,
    MODEL_WHY_KEY,
    NAMED_KEY,
    NEEDS_OWNER_KEY,
    WORK_KEY,
    Conversations,
    NeedsOwnerCap,
    first_prompts_map,
    load_first_prompts,
    load_model_why,
    load_named,
    load_needs_owner,
    load_work,
    model_why_map,
    named_map,
    needs_owner_key,
    needs_owner_map,
    newest_copy,
    replace_file,
    work_map,
    write_copy,
)

logger = logging.getLogger(__name__)

FILE_VERSION = 2
# Version 1 (sessions.json) kept its records under "sessions"; version 2 uses "agents".
RECORDS_KEY = "agents"
LEGACY_RECORDS_KEY = "sessions"
# The top-level keys this version writes or reads.
CONVERSATIONS_KEY = "conversations"
KNOWN_KEYS = frozenset(
    {
        "version",
        RECORDS_KEY,
        LEGACY_RECORDS_KEY,
        CONVERSATIONS_KEY,
        NEEDS_OWNER_KEY,
        MODEL_WHY_KEY,
        WORK_KEY,
        FIRST_PROMPTS_KEY,
        NAMED_KEY,
    }
)
ENCODING = "utf-8"
CORRUPT_SUFFIX = ".corrupt"
TEMP_SUFFIX = ".tmp"
# Older finished records are dropped on save; their transcripts stay in ~/.claude/projects.
MAX_STORED_SESSIONS = 100
# Finished room agents past the newest this many are dropped (live ones always stay).
MAX_STORED_ROOM_AGENTS = 64
# The same cap for finished room requests (one agent per request, so they pile up).
MAX_STORED_ROOM_REQUESTS = 64
# The same cap for finished helpers.
MAX_STORED_HELPERS = 32
_FINISHED_STATES = frozenset({SessionState.STOPPED, SessionState.ERROR})
# Roles kept past MAX_STORED_SESSIONS (room roles have their own caps above).
_ALWAYS_KEPT_ROLES = (AgentRole.MAIN, AgentRole.ROOM_AGENT, AgentRole.ROOM_REQUEST)


class SessionStore:
    """Loads and saves all agent records as one JSON file."""

    def __init__(self, path: Path, private_path: Path | None = None) -> None:
        """Use the file at path; its folder is created on the first save.

        Args:
            path: Normally config.agents_file(settings.state_dir).
            private_path: Private agents' own file; without it none is read or written.
        """
        self._path = path
        self._private = None if private_path is None else PrivateStore(private_path)
        # Each private agent's data folder is under here (daemon.private).
        self.private_root = None if private_path is None else private_path.parent / "private"
        self._conversations = Conversations()
        self._needs_owner_cap = NeedsOwnerCap()

    @property
    def folder(self) -> Path:
        """The state folder the file is in."""
        return self._path.parent

    def past(self, claude_session_id: str) -> Conversation | None:
        """What Signal remembers about a conversation, or None."""
        return self._conversations.get(claude_session_id)

    def load(self, *, is_read_only: bool = False) -> list[SessionRecord]:
        """Read every record, with its room mark and needs_owner flag.

        When a record is skipped or a key ignored, the file is first copied to
        agents.json.before-<epoch s>[-<n>], so the next save loses nothing. No copy
        is made when the newest one already holds the same bytes.

        Args:
            is_read_only: For a caller that won't save (`sessions land`): nothing is
                copied or moved aside.

        Returns:
            The records, or [] when the file doesn't exist yet or can't be read
            (the error is logged, and the file moved aside unless is_read_only).
        """
        private = [] if self._private is None else self._private.load(is_read_only=is_read_only)
        return self._load_public(is_read_only) + private

    def _load_public(self, is_read_only: bool) -> list[SessionRecord]:
        """load()'s half for agents.json."""
        # Replaced, never added to: what was remembered before is what the file says.
        self._conversations = Conversations()
        try:
            content = self._path.read_bytes()
        except FileNotFoundError:
            return []
        try:
            data = json.loads(content.decode(ENCODING))
            entries = _entries(data)
        except (json.JSONDecodeError, ValueError) as error:
            if is_read_only:
                logger.error("Can't read %s (%s)", self._path, error)
            else:
                self._move_aside(error)
            return []
        records = [record for entry in entries if (record := _record_or_none(entry)) is not None]
        now = time.time()
        self._conversations = Conversations.restore(records, data, CONVERSATIONS_KEY, now)
        load_needs_owner(records, data, now)
        load_model_why(records, data)
        load_work(records, data)
        load_first_prompts(records, data)
        load_named(records, data)
        is_partial = len(records) < len(entries) or _has_unknown_keys(data, entries)
        if is_partial and not is_read_only:
            self._copy_aside(content)
        return records

    def save(self, records: Iterable[SessionRecord]) -> None:
        """Replace the file with these records.

        Args:
            records: Every record the daemon knows; finished ones past the
                newest MAX_STORED_SESSIONS are left out.

        Raises:
            OSError: A file couldn't be written. A failed private file doesn't stop
                agents.json from being written.
        """
        records = list(records)
        private = [record for record in records if record.is_private]
        public = [record for record in records if not record.is_private]
        # First, so a new job's prompt is on disk before anything else can fail.
        try:
            if self._private is not None:
                self._private.save(private)
            elif private:
                logger.error("%d private agents weren't saved: no file for them", len(private))
        finally:
            # A failure above is raised once the ordinary records are on disk.
            self._save_public(public)

    def _save_public(self, public: list[SessionRecord]) -> None:
        """save()'s half for agents.json."""
        newest_first = sorted(public, key=lambda record: record.updated_at, reverse=True)
        # Every record, also those the caps drop: a mark outlives its record.
        self._conversations.note(newest_first)
        flagged = self._needs_owner_cap.protected(newest_first)
        # Room agents and requests keep their room_origin tag, but finished ones have own caps.
        old_room_agents = _old_finished(newest_first, AgentRole.ROOM_AGENT, MAX_STORED_ROOM_AGENTS)
        old_room_agents |= _old_finished(
            newest_first, AgentRole.ROOM_REQUEST, MAX_STORED_ROOM_REQUESTS
        )
        old_room_agents |= _old_finished(newest_first, AgentRole.HELPER, MAX_STORED_HELPERS)
        # Helpers have their own cap, so a busy manager's can't push managers out.
        others = [record for record in newest_first if record.role is not AgentRole.HELPER]
        ranks = {id(record): index for index, record in enumerate(others)}
        kept = [
            record
            for record in newest_first
            if id(record) not in old_room_agents
            and (
                ranks.get(id(record), 0) < MAX_STORED_SESSIONS
                or id(record) in flagged
                or record.first_prompts  # A job nobody has started yet.
                or record.named
                or record.state not in _FINISHED_STATES
                or record.role in _ALWAYS_KEPT_ROLES
            )
        ]
        self._needs_owner_cap.report(newest_first, kept)
        self._conversations.prune(kept)
        payload = {
            "version": FILE_VERSION,
            RECORDS_KEY: [record.to_json() for record in kept],
            CONVERSATIONS_KEY: self._conversations.to_json(),
            NEEDS_OWNER_KEY: needs_owner_map(kept),
            MODEL_WHY_KEY: model_why_map(kept),
        }
        # These only when there is one, so an older daemon sees no unknown key until then.
        optional = {
            WORK_KEY: work_map(kept),
            FIRST_PROMPTS_KEY: first_prompts_map(kept),
            NAMED_KEY: named_map(kept),
        }
        payload |= {key: saved for key, saved in optional.items() if saved}
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = self._path.with_name(self._path.name + TEMP_SUFFIX)
        # ASCII only: a lone surrogate in any agent's text can't be encoded as UTF-8,
        # and would stop every later save.
        text = json.dumps(payload, separators=(",", ":"), ensure_ascii=True)
        temp_path.write_text(text, encoding=ENCODING)
        replace_file(temp_path, self._path)

    def _copy_aside(self, content: bytes) -> None:
        """Keep the file as it was read; a failed copy is logged and loading goes on."""
        try:
            newest = newest_copy(self._path)
            if newest is not None and newest.read_bytes() == content:
                logger.warning("Not all of %s was loaded; %s already holds it", self._path, newest)
                return
        except OSError:
            # Not knowing is no reason to skip the copy.
            logger.exception("Couldn't check the earlier copies of %s", self._path)
        try:
            copy = write_copy(self._path, content)
        except OSError:
            logger.exception(
                "Couldn't copy %s; the next save will lose the data left out of it", self._path
            )
            return
        logger.warning("Not all of %s was loaded; copied it to %s", self._path, copy)

    def _move_aside(self, error: Exception) -> None:
        """Keep an unreadable file for inspection instead of silently overwriting it."""
        aside = self._path.with_name(f"{self._path.name}{CORRUPT_SUFFIX}-{int(time.time())}")
        logger.error(
            "Can't read %s (%s); moved it to %s and starting empty", self._path, error, aside
        )
        os.replace(self._path, aside)


def _old_finished(newest_first: list[SessionRecord], role: AgentRole, cap: int) -> set[int]:
    """The ids (id()) of finished records of this role past the newest `cap` of that role."""
    of_role = [r for r in newest_first if r.role is role]
    return {id(r) for r in of_role[cap:] if r.state in _FINISHED_STATES}


def _entries(data: object) -> list[object]:
    """The list of record objects in a decoded file, new format or old."""
    if isinstance(data, dict):
        for key in (RECORDS_KEY, LEGACY_RECORDS_KEY):
            if isinstance(data.get(key), list):
                return data[key]
    raise ValueError(f'expected an object with an "{RECORDS_KEY}" list')


def _has_unknown_keys(data: dict[str, object], entries: list[object]) -> bool:
    """Whether the file or one of its records holds a key this version would drop."""
    # The flags' map under its earlier name is read, so it isn't dropped.
    return bool(set(data) - KNOWN_KEYS - {needs_owner_key(data)}) or any(
        isinstance(entry, dict) and unknown_keys(entry) for entry in entries
    )


def _record_or_none(entry: object) -> SessionRecord | None:
    """One record, or None (with a warning) when it is malformed."""
    try:
        return SessionRecord.from_json(entry)
    except ValueError as error:
        logger.warning("Skipping a bad record in the agents file: %s", error)
        return None
