"""Cursor paging over a thread, newest page first, walking backwards.

Part of chat/. A cursor names a message's place in the thread order, so it stays valid while new
messages arrive; `next` cursors only walk back, so pollers re-read the newest page.
"""

import re
from bisect import bisect_left
from dataclasses import dataclass

from signal_rooms.chat.text import ChatError
from signal_rooms.chat.thread import Message, Thread, sort_key

MAX_PAGE = 200
DEFAULT_PAGE = 50
# order_ts, order_n, author, aseq. The daemon and console cap a cursor at 100 characters, which
# fits a 10-digit time, a 16-digit aseq and an order_n up to 9,999,999.
_CURSOR = re.compile(r"(\d{1,16})\.(\d{1,16})\.([0-9a-f]{64})\.(\d{1,16})")


def cursor_of(message: Message) -> str:
    """The cursor that pages back from just before `message`."""
    return f"{message.order_ts}.{message.order_n}.{message.author}.{message.aseq}"


@dataclass(frozen=True)
class Page:
    """Up to `limit` messages, oldest first; `next` pages further back, None at the start."""

    messages: tuple[Message, ...]
    next: str | None


def page(thread: Thread, before: str | None, limit: int) -> Page:
    """The `limit` messages just before cursor `before` (the newest ones when it is None).

    Raises:
        ChatError: `before` isn't a cursor, or `limit` is below 1.
    """
    if limit < 1:
        raise ChatError("limit must be at least 1")
    keys = [sort_key(m) for m in thread.messages]
    end = len(keys)
    if before is not None:
        match = _CURSOR.fullmatch(before)
        if match is None:
            raise ChatError("bad cursor")
        end = bisect_left(keys, (int(match[1]), int(match[2]), match[3], int(match[4])))
    start = max(0, end - limit)
    chosen = thread.messages[start:end]
    return Page(chosen, cursor_of(chosen[0]) if start > 0 else None)
