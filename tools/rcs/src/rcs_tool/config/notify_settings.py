"""NotifySettings: rcs.toml [notify], the limits on `rcs notify` texts (DESIGN.md 10 and 11.1)."""

from dataclasses import dataclass

from rcs_tool.config.values import read_number

DEFAULT_MAX_PER_HOUR = 10
DEFAULT_MERGE_WINDOW_S = 60.0
DEFAULT_MAX_CHARS = 500
DEFAULT_MAX_URGENT_PER_HOUR = 20
# (low, high) bounds. max_chars stays within a brief detail (600) and one owner-channel text.
PER_HOUR_RANGE = (1.0, 600.0)
MERGE_WINDOW_RANGE_S = (1.0, 3600.0)
MAX_CHARS_RANGE = (50.0, 600.0)
NOTIFY_KEYS = frozenset({"max_per_hour", "merge_window_s", "max_chars", "max_urgent_per_hour"})


@dataclass(frozen=True)
class NotifySettings:
    """Limits on notify texts to the owner channel.

    Attributes:
        max_per_hour: Non-urgent texts (each merged text counts once) an hour.
        merge_window_s: Non-urgent texts within this many seconds merge into one.
        max_chars: The most characters of one notify text, after cleaning.
        max_urgent_per_hour: Urgent texts an hour, a cap of their own.
    """

    max_per_hour: int = DEFAULT_MAX_PER_HOUR
    merge_window_s: float = DEFAULT_MERGE_WINDOW_S
    max_chars: int = DEFAULT_MAX_CHARS
    max_urgent_per_hour: int = DEFAULT_MAX_URGENT_PER_HOUR


def parse_notify(table: dict) -> NotifySettings:
    """The [notify] table (unknown keys already refused) as NotifySettings.

    Raises:
        ConfigError: A value is out of range or not a number.
    """
    return NotifySettings(
        max_per_hour=int(read_number(table, "max_per_hour", DEFAULT_MAX_PER_HOUR, PER_HOUR_RANGE)),
        merge_window_s=read_number(
            table, "merge_window_s", DEFAULT_MERGE_WINDOW_S, MERGE_WINDOW_RANGE_S
        ),
        max_chars=int(read_number(table, "max_chars", DEFAULT_MAX_CHARS, MAX_CHARS_RANGE)),
        max_urgent_per_hour=int(
            read_number(table, "max_urgent_per_hour", DEFAULT_MAX_URGENT_PER_HOUR, PER_HOUR_RANGE)
        ),
    )
