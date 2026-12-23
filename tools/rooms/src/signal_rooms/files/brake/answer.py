"""A person's yes to the held deletes.

Part of files/brake. Only the console's route calls it. The count and digest must name the list
as shown; it is then posted in short turns, so a long list doesn't stall the scanner, and each
file is checked again right before its delete is signed.
"""

import logging
import os
import time
from typing import TYPE_CHECKING

from signal_rooms.files.brake.judge import HeldDelete
from signal_rooms.files.brake.passes import item_of
from signal_rooms.files.version import FILE_VERSION

if TYPE_CHECKING:
    from signal_rooms.files.room_sync import FileSync, RoomContent
    from signal_rooms.files.walk import FolderScan

log = logging.getLogger(__name__)
TURN_S = 1.0  # the longest the room's lock is held in one go
TOTAL_S = 6.0  # one yes stops here (callers give up at 10 s); the rest stays held
YIELD_S = 0.05  # between turns, so a waiting scan gets the lock
LIST_CHANGED = "The list changed; look again."
CANT_POST = "You can't change this room's files right now."


class HeldError(Exception):
    """The held deletes weren't sent; str() says why."""


class _Yes:
    """One yes being posted: what is left of the list, and what happened so far."""

    def __init__(self, sync: "FileSync", content: "RoomContent", items: tuple) -> None:
        self.sync, self.content = sync, content
        self.todo: list[HeldDelete] = list(items)
        self.started = sync.brake.clock()
        self.sent = 0
        self.refused = False  # a delete we tried to post was turned down

    def turn(self) -> bool:
        """Post for up to TURN_S under the caller's lock; False when nothing more can be done."""
        sync, clock = self.sync, self.sync.brake.clock
        end = min(clock() + TURN_S, self.started + TOTAL_S)
        if not self.content.can_post(sync.room_id, FILE_VERSION):
            self.refused = True
            return False
        scan = sync.look()
        if scan is None:
            return False
        manifest = sync.manifest(self.content)
        posted: set[str] = set()
        try:
            self._post(scan, manifest, end, posted)
        finally:  # a disk error part way still counts what went out
            sync.brake.posted(posted)
            sync.state.brake = sync.brake.memo
            self.sent += len(posted)
        sync.state.save()
        return bool(self.todo) and clock() < self.started + TOTAL_S

    def _post(self, scan: "FolderScan", manifest: dict, end: float, posted: set[str]) -> None:
        """Post the items still true until the turn ends, adding their keys to `posted`."""
        sync, clock = self.sync, self.sync.brake.clock
        while self.todo:
            item = self.todo.pop(0)
            record = sync.state.get(item.key)
            still = (
                record is not None
                and sync.brake.is_held(item.key)
                and not scan.hides(item.key)
                and item.key not in scan.files  # back, perhaps spelled in another case
                and not os.path.isfile(sync.folder / record.path)
                and item_of(manifest, item.key, record) == item.version
            )
            if still and sync.post_delete(item.key, self.content, manifest.get(item.key)):
                posted.add(item.key)
            elif still:
                self.refused = True
            if clock() >= end:
                break


def send_held(sync: "FileSync", content: "RoomContent", count: int, digest: str) -> int:
    """Post the held deletes if they are the `count` files named by `digest`; returns how many
    were posted. Fewer than `count` means the rest changed, or time ran out and they stay held.

    Raises:
        HeldError: nothing was posted: the list isn't that one, or we may not post.
    """
    with sync.lock:
        shown = sync.brake.held
        if not shown.items or (len(shown.items), shown.digest) != (count, digest):
            raise HeldError(LIST_CHANGED)
        yes = _Yes(sync, content, shown.items)
    try:
        more = True
        while more:
            with sync.lock:
                more = yes.turn()
            if more:
                time.sleep(YIELD_S)
    except OSError as error:
        if not yes.sent:
            raise
        log.warning("files: the yes stopped part way: %s", error)  # say what did go out
    if not yes.sent:
        raise HeldError(CANT_POST if yes.refused else LIST_CHANGED)
    return yes.sent
