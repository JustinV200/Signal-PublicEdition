"""What a check needs besides the value: the settings, the time now and the time zone."""

from dataclasses import dataclass, field
from datetime import datetime, tzinfo
from pathlib import Path

from signal_scheduler.config import Settings


@dataclass(frozen=True)
class CheckContext:
    """The inputs every validator shares.

    Attributes:
        now: The current time (aware), so a one-off time in the past can be refused.
        settings: The caps and minimums from config.
        tz: The zone wall-clock times are in; None means this PC's local zone.
        config_file: The config holding the allowed commands (a tool_command item must
            name one); None means config.toml, else the shipped example.
        items: The stored items, given when saving (a chain trigger must follow one and
            mustn't loop); None for a preview or a test run, which skip those checks.
        item_id: The id of the item being saved by an edit; None for a new item.
    """

    now: datetime
    settings: Settings = field(default_factory=Settings)
    tz: tzinfo | None = None
    config_file: Path | None = None
    items: tuple[dict, ...] | None = None
    item_id: str | None = None
