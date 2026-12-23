"""The outside event trigger kinds and their pollers, by kind name.

Each module exports `KIND` (its TriggerKind: validate, describe, checked every N minutes
and poll through hook.as_kind_poll) and `poll(spec, memory, sources) -> (memory, Event |
None)`, the poller itself, which tests call directly with fake Sources.

Public API: KINDS, POLLERS.
"""

from signal_scheduler.triggers import TriggerKind
from signal_scheduler.triggers.world.hook import Poller
from signal_scheduler.triggers.world.kinds import (
    calendar_soon,
    files,
    github,
    mail,
    room_message,
    texts,
    threshold,
    web_page,
)

_MODULES = (mail, texts, calendar_soon, github, files, web_page, threshold, room_message)

KINDS: dict[str, TriggerKind] = {module.KIND.name: module.KIND for module in _MODULES}
POLLERS: dict[str, Poller] = {module.KIND.name: module.poll for module in _MODULES}

__all__ = ["KINDS", "POLLERS"]
