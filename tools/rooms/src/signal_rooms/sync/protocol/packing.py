"""Fit a list of records into one reply frame.

Part of sync/protocol. A reply may hold at most 256 records and must stay under the 1 MiB frame
cap, so the server packs records in order until the count or the byte budget runs out.
"""

import json
import logging
from collections.abc import Iterable
from typing import Any

from signal_rooms.wire import MAX_FRAME_BYTES

logger = logging.getLogger(__name__)

MAX_ITEMS_PER_REPLY = 256
REPLY_BUDGET_BYTES = 960 * 1024  # leaves room for the frame envelope under MAX_FRAME_BYTES
_ENVELOPE_SLACK = 4096


def encoded_size(value: Any) -> int:
    """The bytes `value` takes as compact UTF-8 JSON."""
    return len(json.dumps(value, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))


def pack(values: Iterable[dict], max_count: int, budget: int) -> list[dict]:
    """The leading values that fit `max_count` and `budget` bytes, in order.

    The first value is kept even past the budget if it alone fits a frame; a value that can't
    fit a frame at all is skipped with a warning.
    """
    packed: list[dict] = []
    used = 0
    for value in values:
        size = encoded_size(value) + 1  # the comma between values
        if size > MAX_FRAME_BYTES - _ENVELOPE_SLACK:
            logger.warning("sync: skipping a %d-byte record that can't fit a frame", size)
            continue
        if len(packed) >= max_count or (packed and used + size > budget):
            break
        packed.append(value)
        used += size
    return packed
