"""Which intents are active: not ended by their author and not idle for 2 hours."""

import logging
from collections.abc import Callable, Iterable

from signal_rooms.code.intents.fields import parse_intent
from signal_rooms.code.intents.model import Intent, IntentEnd, IntentError, IntentRecord

logger = logging.getLogger(__name__)

IDLE_LIMIT_S = 2 * 3600
SKEW_S = 300  # how far ahead of our clock a peer's start may be


def parse_all(records: Iterable[IntentRecord]) -> list[Intent | IntentEnd]:
    """Parse every record; refused ones are skipped with a warning naming the hash."""
    parsed: list[Intent | IntentEnd] = []
    for record in records:
        try:
            parsed.append(parse_intent(record))
        except IntentError as error:
            logger.warning("skipping intent item %s: %s", record.hash, error)
    return parsed


def _is_fresh(start: Intent, now: int, last_activity: Callable[[str, str], int | None]) -> bool:
    """True when `start` isn't from the future and isn't idle. ts and peer activity are peer-set,
    so a future ts is refused and future activity is ignored (else it would never go idle)."""
    if start.ts > now + SKEW_S:
        return False
    if now - start.ts < IDLE_LIMIT_S:
        return True  # looking the activity up can take a git call
    seen = last_activity(start.author, start.repo) or 0
    if seen > now + SKEW_S:
        seen = 0  # a future-dated activity is peer-set nonsense: ignore it
    return now - max(start.ts, seen) < IDLE_LIMIT_S


def active_intents(
    records: Iterable[IntentRecord],
    now: int,
    last_activity: Callable[[str, str], int | None],
) -> list[Intent]:
    """The starts still active at `now` (seconds), oldest first by (ts, hash).

    A start ends on an `end` item by the same author, or when `now` is 2 h past the later of
    its ts and `last_activity(author, repo)`.

    `last_activity` is the caller's per-mode choice (spec 7.9a). Full trust: that member's latest
    WIP snapshot time for the repo (own snapshots for self, received bundles for peers). Secure:
    own last local commit or agent activity for self; for peers their latest room item ts.
    Return None for "nothing known". The author's own daemon also posts an `end` when its task
    ends or its own idle passes 2 h.

    Args:
        records: accepted intent items from every member.
        now: current time, seconds.
        last_activity: (author, repo) -> latest activity time, or None.
    """
    return live_starts(parse_all(records), now, last_activity)


def live_starts(
    parsed: Iterable[Intent | IntentEnd],
    now: int,
    last_activity: Callable[[str, str], int | None],
) -> list[Intent]:
    """`active_intents` for items that are already parsed. Paths and task aren't looked at."""
    parsed = list(parsed)
    starts = {item.hash: item for item in parsed if isinstance(item, Intent)}
    # Only the start's own author can end it; anyone else's end is ignored.
    ended = {
        item.start
        for item in parsed
        if isinstance(item, IntentEnd)
        and item.start in starts
        and starts[item.start].author == item.author
    }
    live = [
        start
        for start in starts.values()
        if start.hash not in ended and _is_fresh(start, now, last_activity)
    ]
    return sorted(live, key=lambda start: (start.ts, start.hash))
