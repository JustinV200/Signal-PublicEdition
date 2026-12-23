"""The calendar trigger: an event starting within N minutes, through `calendar agenda --json`.

  {"kind": "calendar", "minutes_before": 15, "title_has": "standup", "every_minutes": 5}

Each check fires once for timed events now less than `minutes_before` away that it hasn't
fired for (by event id and start, so a moved event fires again). All-day events never
fire. With a check every M minutes the heads-up can be up to M minutes later than N.
Unlike the other kinds, the first check is not a baseline: an event already close fires.
"""

import json
from datetime import datetime, timedelta

from signal_scheduler.checks import CheckContext, Errors, check_int, check_text
from signal_scheduler.triggers import TriggerKind, poll_every
from signal_scheduler.triggers.world.common import (
    WorldError,
    check_spec,
    parse_json_output,
    track_new_ids,
)
from signal_scheduler.triggers.world.event import Event, make_event
from signal_scheduler.triggers.world.hook import as_kind_poll
from signal_scheduler.triggers.world.sources import Sources

FIELDS = {"minutes_before", "title_has"}
MAX_MINUTES_BEFORE = 24 * 60
MAX_TITLE_HAS_CHARS = 100
AGENDA_DAYS = "2"
KEPT_FIELDS = ("title", "start", "end", "calendar")


def validate(spec: dict, ctx: CheckContext) -> Errors:
    """Field errors for a calendar trigger."""
    errors = check_spec(spec, FIELDS, ctx)
    error = check_int(spec.get("minutes_before"), 1, MAX_MINUTES_BEFORE, what="minutes")
    if error:
        errors["minutes_before"] = error
    if "title_has" in spec:
        error = check_text(spec["title_has"], MAX_TITLE_HAS_CHARS)
        if error:
            errors["title_has"] = error
    return errors


def describe(spec: dict) -> str:
    """'A calendar event 15 minutes away'."""
    which = f" with {json.dumps(spec['title_has'])} in its title" if "title_has" in spec else ""
    return f"A calendar event{which} {spec['minutes_before']} minutes away"


def poll(spec: dict, memory: dict | None, sources: Sources) -> tuple[dict, Event | None]:
    """Check for events about to start.

    Raises:
        WorldError: The agenda failed or printed something unexpected.
    """
    args = ["agenda", "--json", "--days", AGENDA_DAYS]
    agenda = parse_json_output(sources.run_tool("calendar", args), "calendar agenda")
    events = agenda.get("events") if isinstance(agenda, dict) else None
    if not isinstance(events, list):
        raise WorldError("calendar agenda printed an unexpected shape")
    soon = {_key(event): event for event in events if _is_soon(event, spec, sources.now)}
    # Not a baseline: memory {} instead of None, so an event already close fires.
    fresh, memory = track_new_ids(list(soon), memory or {})
    if not fresh:
        return memory, None
    found = [{field: soon[key].get(field) for field in KEPT_FIELDS} for key in fresh]
    data = {"source": "calendar", "events": found}
    words = f"In {spec['minutes_before']} minutes or less:"
    return memory, make_event(words, found[0]["title"], data)


def _is_soon(event: object, spec: dict, now: datetime) -> bool:
    if not isinstance(event, dict) or event.get("all_day"):
        return False
    try:
        start = datetime.fromisoformat(str(event.get("start")))
    except ValueError:
        return False
    if start.tzinfo is None:
        return False
    title = str(event.get("title", "")).casefold()
    if "title_has" in spec and spec["title_has"].casefold() not in title:
        return False
    return timedelta(0) < start - now <= timedelta(minutes=spec["minutes_before"])


def _key(event: dict) -> str:
    return f"{event.get('id')}@{event.get('start')}"


KIND = TriggerKind(
    name="calendar",
    validate=validate,
    describe=describe,
    checked=poll_every,
    poll=as_kind_poll(poll),
)
