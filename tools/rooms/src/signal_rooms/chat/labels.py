"""Author labels and times for rendering: short fingerprints and UTC timestamps.

Part of chat/. The room log has no member names, so authors show as the first two fingerprint
groups (`K7Q4-MZ2A`); names are self-chosen and spoofable anyway.
"""

from datetime import UTC, datetime, timedelta

from signal_rooms.identity import fingerprint

_SHORT_CHARS = 9  # two groups of four plus the dash
_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
UNKNOWN_TIME = "time unknown"


def short_fingerprint(author: str) -> str:
    """`K7Q4-MZ2A`: the first two fingerprint groups of an author key (64 hex)."""
    return fingerprint(bytes.fromhex(author))[:_SHORT_CHARS]


def fingerprint_groups(author: str) -> list[str]:
    """The first two groups of the author's fingerprint, as a list."""
    return short_fingerprint(author).split("-")


def when(ts: int) -> str:
    """`2026-12-21 14:02:05 UTC`, or `time unknown` for a ts too large to be a date."""
    try:
        moment = _EPOCH + timedelta(seconds=ts)
        return moment.strftime("%Y-%m-%d %H:%M:%S UTC")
    except (OverflowError, ValueError):
        return UNKNOWN_TIME
