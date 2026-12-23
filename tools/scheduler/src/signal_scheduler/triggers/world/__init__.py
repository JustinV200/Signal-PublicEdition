"""Outside event triggers (spec 7.18): new mail, texts, room messages, a calendar event soon,
a PR or CI state change, a file, a web page, a value crossing a threshold. All are polled.

Public API: KINDS (found by triggers/ discovery), POLLERS (kind -> poller, for direct
use and tests), Sources, live_sources, Event, sanitize_title_part, WorldError.
Depends on: checks, client, commands, paths, triggers (TriggerKind, checked, event).
"""

from signal_scheduler.triggers.world.common import WorldError
from signal_scheduler.triggers.world.event import Event, sanitize_title_part
from signal_scheduler.triggers.world.kinds import KINDS, POLLERS
from signal_scheduler.triggers.world.sources import Sources, live_sources

__all__ = [
    "KINDS",
    "POLLERS",
    "Event",
    "Sources",
    "WorldError",
    "live_sources",
    "sanitize_title_part",
]
