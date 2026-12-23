"""ShareService: an agent asks to share, the owner looks and answers, the setting is chosen.

Part of code/share. One lock per room, so shares run one at a time and a sweep never removes a
copy still being made. Every call on the shares sweeps first; setting touches none, so it takes
no lock.
"""

import base64
import logging
import os
import sqlite3
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace

from signal_rooms.choices import agreed, change_choices
from signal_rooms.code.share.freeze import freeze
from signal_rooms.code.share.model import MAX_PENDING, Share, ShareError, Source
from signal_rooms.code.share.place import (
    NEEDS_FULL_TRUST,
    SHARING_OFF,
    place,
    read_setting,
)
from signal_rooms.code.share.source import check_git, check_rules, load_repos, locate
from signal_rooms.code.share.store import PendingStore, check_storable
from signal_rooms.daemon.context import DaemonContext
from signal_rooms.events import EventError, Found
from signal_rooms.files import FILE_VERSION
from signal_rooms.store import update_room_settings

log = logging.getLogger(__name__)

_MAX_STEM_CHARS = 200
_ID_IN_NAME_CHARS = 8


class ShareService:
    """The `share` component. Callers check that the room exists."""

    def __init__(self, context: DaemonContext) -> None:
        self._context = context
        self._locks: dict[str, threading.Lock] = {}
        self._guard = threading.Lock()

    @contextmanager
    def _room(self, room: str) -> Iterator[PendingStore]:
        with self._guard:
            lock = self._locks.setdefault(room, threading.Lock())
        with lock:
            store = PendingStore(self._context.state_dir, room)
            store.sweep(time.time())
            yield store

    def sweep(self, room: str) -> None:
        """Remove leftovers and expired shares."""
        with self._room(room):
            pass

    def share(self, room: str, path: str, agent: str) -> dict:
        """Judge and freeze the file, then place it (`on`) or wait for the owner (`ask`).

        Raises:
            ShareError: refused.
        """
        with self._room(room) as store:
            content = self._context.component("room_content")
            if not content.can_post(room, FILE_VERSION):
                raise ShareError(content.held_words(room) or NEEDS_FULL_TRUST)
            setting = read_setting(self._context, room)
            if setting == "off":
                raise ShareError(SHARING_OFF)
            source = self._judge(room, path)
            if setting != "on" and len(store.list()) >= MAX_PENDING:
                raise ShareError("Too many shares are waiting for an answer.")
            share_id, folder = store.new_folder()
            keep = False
            try:
                size, sha256 = freeze(source, folder)
                if self._judge(room, path) != source:
                    raise ShareError("That file moved while it was being read. Share it again.")
                share = Share(
                    share_id,
                    _room_name(source, share_id),
                    source.rel,
                    source.repo_id,
                    source.branch,
                    agent,
                    size,
                    sha256,
                    int(time.time()),
                )
                check_storable(share)
                if setting != "on":
                    store.save(share)
                    keep = True
                    self._announce(room, share)
                    return {"state": "waiting", "id": share_id, "why": "setting"}
                rel, version = place(
                    self._context, room, share, store.data(share_id), sha256, approved=False
                )
                return {"state": "shared", "path": rel, "version": version}
            finally:
                if not keep:
                    store.drop(share_id)

    def pending(self, room: str) -> dict:
        """The shares waiting for the owner."""
        with self._room(room) as store:
            keys = ("id", "name", "source", "repo", "branch", "agent", "size", "asked_at")
            return {
                "pending": [
                    {**{k: getattr(share, k) for k in keys}, "why": "setting"}
                    for share in store.list()
                ]
            }

    def content(self, room: str, share_id: str, offset: int, length: int) -> dict:
        """A chunk of a waiting share's frozen copy, with the hash taken while freezing."""
        with self._room(room) as store:
            share, chunk = store.read(share_id, offset, length)
            return {
                "offset": offset,
                "size": share.size,
                "data": base64.b64encode(chunk).decode("ascii"),
                "sha256": share.sha256,
            }

    def answer(self, room: str, share_id: str, allow: bool, sha256: str | None) -> dict:
        """The owner's answer. A yes counts only for the hash it names; a failure keeps the entry.

        Raises:
            ShareError: no such share, a wrong hash, or the gate refuses.
        """
        with self._room(room) as store:
            share = store.get(share_id)
            if not allow:
                store.drop(share_id)
                return {"state": "refused"}
            if sha256 != share.sha256:
                raise ShareError("That isn't the file you looked at. Look again.")
            rel, version = place(
                self._context, room, share, store.data(share_id), sha256, approved=True
            )
            store.drop(share_id)
            return {"state": "shared", "path": rel, "version": version}

    def setting(self, room: str, value: str | None = None) -> dict:
        """Read the room's file_sharing choice, after saving `value` when given.

        It takes no share lock, so `off` or `ask` reaches a share already running: the settings
        file locks each save itself, and the gate reads it fresh.

        Raises:
            ChoiceRefused: we aren't in the room (turning it off needs no membership).
            StoreError, OSError: the settings can't be saved.
        """

        def choose(settings):
            return replace(settings, file_sharing=value)

        if value == "off":
            update_room_settings(self._context.state_dir, room, choose)
        elif value is not None:
            with agreed(self._context.components.get("sync"), room) as agreement:
                change_choices(self._context.state_dir, room, agreement, choose)
        return {"file_sharing": read_setting(self._context, room)}

    def _judge(self, room: str, path: str) -> Source:
        """Every check on the source, with the rules read fresh."""
        repos = load_repos(self._context, room)
        source = locate(path, repos, self._context.state_dir)
        check_rules(repos, source.repo_id, source.branch, source.rel)
        check_git(source.top, source.rel)
        return source

    def _announce(self, room: str, share: Share) -> None:
        """Tell the event feed a share waits; the share stands either way."""
        events = self._context.components.get("events")
        if events is None:
            log.info("share: %s waits, and there is no event feed", share.id)
            return
        data = {"id": share.id, "name": share.name, "size": share.size, "agent": share.agent}
        found = Found(f"share:{share.id}", "share_waiting", events.own_key, share.asked_at, data)
        try:
            events.add(room, [found])
        except (EventError, sqlite3.Error, OSError) as error:
            log.warning("share: can't add the event: %s", error)


def _room_name(source: Source, share_id: str) -> str:
    """`<stem>-<8 hex><ext>`: the random part means no search for a free name."""
    stem, ext = os.path.splitext(source.rel.rsplit("/", 1)[-1])
    return f"{stem[:_MAX_STEM_CHARS]}-{share_id[:_ID_IN_NAME_CHARS]}{ext}"
