"""Trigger kinds, found by discovery.

Each subpackage `triggers/<group>/` exports `KINDS: dict[str, TriggerKind]`. Later tasks
add a group folder (event triggers) without editing this file (m2 plan, overlap rules).

Public API: TriggerKind, TriggerSpec, trigger_kinds(), trigger_kind(name); for event
kinds Fired, PollContext, Polled, PollError, MAX_CHAIN_LINKS, and how one is checked:
SUBSCRIBED, poll_every, check_every, checked_words, EVERY_FIELD.
"""

import importlib
import pkgutil
from functools import cache

from signal_scheduler.triggers.checked import (
    EVERY_FIELD,
    SUBSCRIBED,
    check_every,
    checked_words,
    poll_every,
)
from signal_scheduler.triggers.event import MAX_CHAIN_LINKS, Fired, PollContext, Polled, PollError
from signal_scheduler.triggers.kind import TriggerKind, TriggerSpec

__all__ = [
    "EVERY_FIELD",
    "MAX_CHAIN_LINKS",
    "SUBSCRIBED",
    "Fired",
    "PollContext",
    "PollError",
    "Polled",
    "TriggerKind",
    "TriggerSpec",
    "check_every",
    "checked_words",
    "poll_every",
    "trigger_kind",
    "trigger_kinds",
]


@cache
def trigger_kinds() -> dict[str, TriggerKind]:
    """Every trigger kind, by name, from each group package's KINDS.

    Raises:
        ValueError: Two groups register the same kind name.
    """
    kinds: dict[str, TriggerKind] = {}
    for module in pkgutil.iter_modules(__path__):
        if not module.ispkg:
            continue
        group = importlib.import_module(f"{__name__}.{module.name}")
        for name, kind in getattr(group, "KINDS", {}).items():
            if name in kinds:
                raise ValueError(f"trigger kind {name!r} is registered twice")
            kinds[name] = kind
    return kinds


def trigger_kind(name: str) -> TriggerKind | None:
    """The trigger kind called `name`, or None if there's no such kind."""
    return trigger_kinds().get(name)
