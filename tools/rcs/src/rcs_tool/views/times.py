"""time_text: a gmcli millisecond timestamp as local ISO 8601, the form `before` takes back."""

from datetime import datetime


def time_text(timestamp_ms: int) -> str:
    """Local time with milliseconds and offset, e.g. 2026-11-13T09:15:02.123-05:00; "" for unset."""
    if timestamp_ms <= 0:
        return ""
    return datetime.fromtimestamp(timestamp_ms / 1000).astimezone().isoformat("T", "milliseconds")
