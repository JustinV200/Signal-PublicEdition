"""Keeps chat.md and agent.md in each room folder current: a local cache, never synced.

Part of chat/. The files are rebuilt from the accepted items and never read back. The agent
thread ended by a Clear is kept as `log/archive/agent-<clear hash>.md`, and only grows: the
messages it holds are recorded in the `.json` beside it (this one file is read back), so an item
we later lose the fields of stays in it. The files scanner already skips these names and `log/`,
and nothing here follows a link: a planted symlink is replaced by a regular file (os.replace),
and a linked or missing folder is left alone.
"""

import json
import logging
import os
from collections.abc import Callable, Sequence
from dataclasses import asdict
from pathlib import Path

from signal_rooms.chat.agent import parse_agent
from signal_rooms.chat.render import render_agent, render_chat
from signal_rooms.chat.room_chat import RoomChat
from signal_rooms.chat.thread import (
    AGENT_THREAD,
    CHAT_THREAD,
    Message,
    Thread,
    sort_key,
)
from signal_rooms.checks import is_hex
from signal_rooms.files import is_link_or_reparse
from signal_rooms.owner_only import read_text, retry_missing, write_text_atomic
from signal_rooms.store import RoomEntry
from signal_rooms.sync import ClearMark

log = logging.getLogger(__name__)
Renderer = Callable[[str, Thread, str], str]
# (thread, file name, renderer)
_FILES: tuple[tuple[str, str, Renderer], ...] = (
    (CHAT_THREAD, "chat.md", render_chat),
    (AGENT_THREAD, "agent.md", render_agent),
)
ARCHIVE_DIRS = ("log", "archive")
CLEAR_HASH_CHARS = 12


def _kept_message(data: object) -> Message:
    """One message of an archive's record.

    Raises:
        ValueError: It isn't one.
    """
    try:
        message = Message(**{**data, "mentions": tuple(data["mentions"])})
    except (TypeError, KeyError) as error:
        raise ValueError(f"not an archived message: {error!r}") from error
    numbers = (message.aseq, message.ts, message.order_ts, message.order_n)
    words = (message.kind, *message.mentions)
    optional_keys = (message.ask, message.asker, message.runner, message.request)
    if not (
        all(type(n) is int for n in numbers)
        and all(type(w) is str for w in words)
        and (message.placed_ts is None or type(message.placed_ts) is int)
        and is_hex(message.hash)
        and is_hex(message.author)
        and all(key is None or is_hex(key) for key in optional_keys)
        and (message.text is None or type(message.text) is str)
    ):
        raise ValueError("not an archived message: wrong types")
    if message.extra is not None:
        item = {"kind": message.kind, **message.extra}
        if message.kind == "question":
            item["ask"] = message.ask
        if parse_agent(item) is None:
            raise ValueError("not an archived message: bad extra")
    # A lone surrogate loads but can't be written back: UnicodeEncodeError is a ValueError.
    (message.text or "").encode("utf-8")
    return message


def _read_kept(path: Path) -> list[Message]:
    """The messages an archive already holds (none yet, or a planted link: empty).

    Raises:
        OSError: The record couldn't be read.
        ValueError: It is damaged.
    """
    try:
        if is_link_or_reparse(retry_missing(lambda: os.lstat(path))):
            return []
    except FileNotFoundError:
        return []
    data = json.loads(read_text(path))
    if not isinstance(data, list):
        raise ValueError("not a list of messages")
    return [_kept_message(item) for item in data]


class ChatCache:
    """Writes a room's chat.md and agent.md when their messages change."""

    def __init__(self) -> None:
        # Last written signature per (room, thread); a failed write is retried next tick.
        self._written: dict[tuple[str, str], tuple] = {}
        self._warned: set[tuple] = set()

    # shortcut: re-reads the accepted items and rebuilds the full file on any change; at ~50k
    # messages switch to appending and a signature from sync's item heads.
    def refresh(self, entry: RoomEntry, chat: RoomChat) -> None:
        """Rewrite each file whose room name or messages changed since the last write."""
        folder = Path(entry.folder)
        agent, stretches = chat.agent_stretches(entry.room_id)
        threads = {CHAT_THREAD: chat.thread(entry.room_id, CHAT_THREAD), AGENT_THREAD: agent}
        for which, name, render in _FILES:
            thread = threads[which]
            signature = (entry.name, tuple((m.hash, m.placed_ts) for m in thread.messages))
            key = (entry.room_id, which)
            if self._written.get(key) == signature:
                continue
            # An empty thread creates no file, but an existing file is rewritten, never deleted
            # (members keep local copies).
            if not thread.messages and not (folder / name).exists():
                self._written[key] = signature
                continue
            text = render(entry.name, thread, chat.own_key)
            if self._write(folder, name, text, entry.room_id):
                self._written[key] = signature
        self._archive(entry, chat.own_key, stretches)

    def _archive(
        self,
        entry: RoomEntry,
        own_key: str,
        stretches: Sequence[tuple[ClearMark, tuple[Message, ...]]],
    ) -> None:
        """Bring the archive of each cleared stretch up to date (a late item joins it)."""
        for mark, messages in stretches:
            signature = (entry.name, tuple((m.hash, m.placed_ts) for m in messages))
            key = (entry.room_id, mark.hash)
            if self._written.get(key) == signature:
                continue
            stem = f"agent-{mark.hash[:CLEAR_HASH_CHARS]}"
            if self._extend_archive(entry, own_key, stem, messages):
                self._written[key] = signature

    def _extend_archive(
        self, entry: RoomEntry, own_key: str, stem: str, messages: tuple[Message, ...]
    ) -> bool:
        """Add `messages` to the archive `stem`, dropping nothing it holds; False to retry."""
        folder = Path(entry.folder)
        try:
            kept = _read_kept(folder.joinpath(*ARCHIVE_DIRS, f"{stem}.json"))
        except (OSError, ValueError, RecursionError) as error:
            # Left as it is: writing what we can read now could lose what it holds.
            self._warn((entry.room_id, stem, str(error)), f"can't read {stem}.json: {error}")
            return False
        everything = {m.hash: m for m in (*kept, *messages)}
        if not everything:
            return True
        # Current messages are already settled and override the kept ones: don't settle again.
        merged = tuple(sorted(everything.values(), key=sort_key))
        # The record goes first, so the .md never holds more than it does. Unchanged, it is
        # left alone: a locked .md is retried every tick.
        if merged != tuple(kept):
            record = json.dumps([asdict(m) for m in merged])
            if not self._write(folder, f"{stem}.json", record, entry.room_id, ARCHIVE_DIRS):
                return False
        text = render_agent(entry.name, Thread(merged, 0), own_key)
        return self._write(folder, f"{stem}.md", text, entry.room_id, ARCHIVE_DIRS)

    def _write(
        self, folder: Path, name: str, text: str, room_id: str, below: tuple[str, ...] = ()
    ) -> bool:
        """Write one file atomically into `folder`/`below` (made if missing); False (and a
        warning) when a folder on the way isn't safe to write into."""
        try:
            for part in ("", *below):
                folder = folder / part
                if part:
                    folder.mkdir(exist_ok=True)
                if not os.path.isdir(folder) or is_link_or_reparse(os.lstat(folder)):
                    self._warn((room_id, name, "folder"), f"{folder} isn't a plain folder")
                    return False
            write_text_atomic(folder / name, text, owner_only=False)
        except OSError as error:
            # Keyed on errno: the message names a new temp file every time.
            self._warn((room_id, name, error.errno), f"can't write {name}: {error}")
            return False
        return True

    def _warn(self, key: tuple, message: str) -> None:
        """Log once per distinct problem, so a stuck folder doesn't flood the log every tick."""
        if key not in self._warned:
            self._warned.add(key)
            log.warning("chat: %s", message)
