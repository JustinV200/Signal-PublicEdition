"""signal_rooms.code.intents: intent announcements and the overlap check (spec 7.9a)."""

from signal_rooms.code.intents.active import IDLE_LIMIT_S, active_intents, live_starts
from signal_rooms.code.intents.fields import end_fields, parse_intent, start_fields
from signal_rooms.code.intents.model import (
    Intent,
    IntentEnd,
    IntentError,
    IntentRecord,
    OverlapWarning,
)
from signal_rooms.code.intents.overlap import (
    IndexedPaths,
    index_paths,
    overlaps,
    shared_paths,
    warning_text,
)
from signal_rooms.code.intents.render import render_member_log, write_member_logs

__all__ = [
    "IDLE_LIMIT_S",
    "IndexedPaths",
    "Intent",
    "IntentEnd",
    "IntentError",
    "IntentRecord",
    "OverlapWarning",
    "active_intents",
    "end_fields",
    "index_paths",
    "live_starts",
    "overlaps",
    "parse_intent",
    "render_member_log",
    "shared_paths",
    "start_fields",
    "warning_text",
    "write_member_logs",
]
