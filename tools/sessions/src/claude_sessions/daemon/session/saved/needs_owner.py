"""The "needs_owner" map of agents.json, and the cap that keeps flagged records longer.

A manager that says it needs the owner keeps saying so over restarts and past the
ordinary record cap.
"""

import logging
import re

from claude_sessions.daemon.session.record import SessionRecord, SessionState

logger = logging.getLogger(__name__)

NEEDS_OWNER_KEY = "needs_owner"
# Flagged finished records kept whatever the ordinary cap says: the newest this many.
MAX_STORED_NEEDS_OWNER = 100
_FINISHED_STATES = frozenset({SessionState.STOPPED, SessionState.ERROR})


def needs_owner_key(data: dict, suffix: str = "") -> str | None:
    """The key of data that holds the flag, under its name now or its earlier name.

    Reads the key's earlier name: `needs_<word>` before it was `needs_owner`. It is
    matched by shape, and only when the name now is absent.

    Args:
        data: The decoded object to look in.
        suffix: What follows the name, e.g. "_at" for a record's field.

    Returns:
        The key to read, or None when there is neither.
    """
    if NEEDS_OWNER_KEY + suffix in data:
        return NEEDS_OWNER_KEY + suffix
    shape = re.compile(f"needs_[a-z]+{suffix}")
    return next((key for key in data if shape.fullmatch(key)), None)


def needs_owner_map(records: list[SessionRecord]) -> dict[str, float]:
    """The map to save: agent id to when it was raised."""
    return {r.id: r.needs_owner_at for r in records if r.needs_owner_at is not None}


def load_needs_owner(records: list[SessionRecord], data: dict, now: float) -> None:
    """Put the saved flags back on their records.

    A map that isn't an object counts as empty. A time that isn't a number from 0 to
    now becomes now, so the flag is kept.

    Args:
        records: The loaded records; changed in place.
        data: The whole decoded file.
        now: The current time (epoch s).
    """
    saved = data.get(needs_owner_key(data))
    if not isinstance(saved, dict):
        return
    for record in records:
        if record.id not in saved:
            continue
        value = saved[record.id]
        # A range test, not math.isfinite, which raises on a huge integer.
        is_time = isinstance(value, int | float) and not isinstance(value, bool)
        record.needs_owner_at = value if is_time and 0 <= value <= now else now


class NeedsOwnerCap:
    """Which flagged records the ordinary cap leaves alone, and a warning for those lost."""

    def __init__(self) -> None:
        self._logged: set[str] = set()

    def protected(self, newest_first: list[SessionRecord]) -> set[int]:
        """The ids (id()) of the newest MAX_STORED_NEEDS_OWNER flagged records."""
        flagged = [r for r in newest_first if r.needs_owner_at is not None]
        return {id(r) for r in flagged[:MAX_STORED_NEEDS_OWNER] if r.state in _FINISHED_STATES}

    def report(self, newest_first: list[SessionRecord], kept: list[SessionRecord]) -> None:
        """Log, once per id, each flagged record the save drops."""
        kept_ids = {id(r) for r in kept}
        for record in newest_first:
            is_lost = record.needs_owner_at is not None and id(record) not in kept_ids
            if is_lost and record.id not in self._logged:
                self._logged.add(record.id)
                logger.warning(
                    "Agent %s said it needs the owner, but is too old to keep; dropping it",
                    record.id,
                )
