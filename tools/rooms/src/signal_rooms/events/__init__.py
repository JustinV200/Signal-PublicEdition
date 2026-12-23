"""signal_rooms.events: one local, append-only feed of what happened in every room."""

from signal_rooms.events.brief import BriefSender, pick_runner
from signal_rooms.events.collect import Collector
from signal_rooms.events.feed import DEFAULT_PAGE, MAX_PAGE, EventFeed
from signal_rooms.events.model import KINDS, EventError, Found
from signal_rooms.events.names import lookup_names
from signal_rooms.events.sources.activity import activity_lookup

__all__ = [
    "DEFAULT_PAGE",
    "KINDS",
    "MAX_PAGE",
    "BriefSender",
    "Collector",
    "EventError",
    "EventFeed",
    "Found",
    "activity_lookup",
    "lookup_names",
    "pick_runner",
]
