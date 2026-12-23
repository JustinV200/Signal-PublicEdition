"""TriggerKind: what one trigger kind (time, mail, a web page...) tells the rest of the tool."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, tzinfo

from signal_scheduler.checks import CheckContext, Errors
from signal_scheduler.triggers.event import Fired, PollContext, Polled

# A trigger spec is the item's "trigger" object, a JSON dict with a "kind".
TriggerSpec = dict


@dataclass(frozen=True)
class TriggerKind:
    """One trigger kind.

    A time kind has next_runs. An event kind has checked, plus match (it subscribes:
    the daemon offers it every event from the sessions daemon and the scheduler's own
    runs) or poll (the daemon polls it every checked(spec)["minutes"]).

    Attributes:
        name: The value of the spec's "kind".
        validate: Returns field errors for a spec (keys relative to the trigger).
        describe: The plain-words preview ("Weekdays at 8:00 AM") of a valid spec.
        next_runs: For time-based kinds, the next `count` run times after a time;
            None for event kinds, which have no fixed times.
        prepare_to_save: Fills in what a valid spec leaves to the save time (an
            "every 30 minutes" repeat counts from when it's saved); None if nothing.
        checked: How a valid spec is checked, for the page and the daemon:
            {"method": "subscribe"} or {"method": "poll", "minutes": N}
            (triggers.checked helps); None for time kinds.
        match: For a subscribed kind, the Fired a daemon event means for this spec, or
            None when it doesn't concern it. Events are dicts with a "type".
        poll: For a polled kind, looks once and returns what fired and its memory.
            Raises PollError when it can't look.
    """

    name: str
    validate: Callable[[TriggerSpec, CheckContext], Errors]
    describe: Callable[[TriggerSpec], str]
    next_runs: Callable[[TriggerSpec, datetime, int, tzinfo | None], list[datetime]] | None = None
    prepare_to_save: Callable[[TriggerSpec, CheckContext], TriggerSpec] | None = None
    checked: Callable[[TriggerSpec], dict] | None = None
    match: Callable[[TriggerSpec, dict], Fired | None] | None = None
    poll: Callable[[TriggerSpec, PollContext], Polled] | None = None
