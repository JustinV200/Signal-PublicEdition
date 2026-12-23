"""ReceiptBook: the live marks members sent us, our own marks, and when to store them.

Part of presence/receipts. Live marks are memory only. Our marks are also posted as a signed
`receipt_batch` item, so members who were offline learn them: BATCH_DELAY_S after the first
unsaved mark, and at most once per BATCH_EVERY_S per room, since signed items are kept forever.
"""

import logging
import threading
import time
from collections.abc import Callable, Sequence

from signal_rooms.chat import Message
from signal_rooms.content import ItemError
from signal_rooms.presence.receipts.marks import Mark, batch_fields, further, parse_batch
from signal_rooms.sync import RoomContentApi

log = logging.getLogger(__name__)

BATCH_DELAY_S = 10.0
# shortcut: a rate limit but no total one: an active reader adds 12 signed items an hour per
# room, kept forever. If logs grow too big, lengthen the interval.
BATCH_EVERY_S = 300.0
ITEM_TYPE = "receipt_batch"


def stored_marks(content: RoomContentApi, room_id: str) -> dict[str, list[Mark]]:
    """Author key -> the marks of their latest well-formed batch in the room.

    Takes the room's lock: call it with no presence lock held.
    """
    latest: dict[str, tuple[int, list[Mark]]] = {}
    for record, fields in content.accepted(room_id, ITEM_TYPE):
        marks = parse_batch(fields)
        aseq = record.body["aseq"]
        if marks is not None and aseq > latest.get(record.author, (-1, []))[0]:
            latest[record.author] = (aseq, marks)
    return {author: marks for author, (_, marks) in latest.items()}


class ReceiptBook:
    """Thread-safe; its lock is a leaf."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._lock = threading.Lock()
        # (room, member key, thread) -> the last two marks: frames can arrive out of order
        self._live: dict[tuple[str, str, str], tuple[Mark, ...]] = {}
        self._own: dict[str, dict[str, Mark]] = {}  # room -> thread -> our mark
        self._unsaved: dict[str, float] = {}  # room -> when the first unsaved mark was made
        self._posted: dict[str, float] = {}  # room -> when we last tried to post a batch

    def heard(self, room_id: str, key: str, mark: Mark) -> None:
        """Keep a member's live mark."""
        slot = (room_id, key, mark.thread)
        with self._lock:
            self._live[slot] = (*self._live.get(slot, ())[-1:], mark)

    def live(self, room_id: str, key: str, thread: str) -> tuple[Mark, ...]:
        """The member's live marks in the thread."""
        with self._lock:
            return self._live.get((room_id, key, thread), ())

    def advance(
        self,
        room_id: str,
        messages: Sequence[Message],
        mark: Mark,
        stored: Sequence[Mark],
    ) -> bool:
        """Move our mark to `mark` (a message in `messages`) if that is further on.

        `stored` is our latest batch, which fills the marks we don't remember, so a new batch
        never drops the other thread's. True when the mark moved.
        """
        with self._lock:
            own = self._own.setdefault(room_id, {m.thread: m for m in stored})
            old = own.get(mark.thread)
            at = further(messages, [old]) if old else None
            if at is not None and further(messages, [mark]) <= at:
                return False
            own[mark.thread] = mark
            self._unsaved.setdefault(room_id, self._clock())
            return True

    def due(self, force: bool = False) -> list[str]:
        """Rooms whose batch should be posted now (`force`: every unsaved one)."""
        with self._lock:
            now = self._clock()
            return [
                room
                for room, first in self._unsaved.items()
                if force
                or (
                    now - first >= BATCH_DELAY_S
                    and now - self._posted.get(room, float("-inf")) >= BATCH_EVERY_S
                )
            ]

    def take(self, room_id: str) -> list[Mark]:
        """Our marks to post for the room, now counted as saved ([] if nothing is unsaved)."""
        with self._lock:
            if self._unsaved.pop(room_id, None) is None:
                return []
            self._posted[room_id] = self._clock()
            return list(self._own[room_id].values())

    def failed(self, room_id: str) -> None:
        """Posting failed: the marks are unsaved again (retried after BATCH_EVERY_S)."""
        with self._lock:
            if room_id in self._own:
                self._unsaved.setdefault(room_id, self._clock())

    def forget_own(self) -> None:
        """Drop our marks and anything unsaved (receipts were turned off)."""
        with self._lock:
            self._own.clear()
            self._unsaved.clear()


def post_batch(content: RoomContentApi, book: ReceiptBook, room_id: str) -> None:
    """Post our unsaved marks of one room, if we may post there now.

    Takes the room's lock: call it with no presence lock held.
    """
    if not content.can_post(room_id, ITEM_TYPE):  # a refused post would still burn an aseq
        return
    marks = book.take(room_id)
    if not marks:
        return
    try:
        content.post(room_id, ITEM_TYPE, batch_fields(marks))
    except (ItemError, OSError) as error:
        log.warning("presence: can't post a receipt batch: %s", error)
        book.failed(room_id)
