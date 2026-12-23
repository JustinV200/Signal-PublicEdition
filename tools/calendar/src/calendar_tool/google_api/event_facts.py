"""What a raw Calendar API event says about itself: marker, repeats, guests, invites, reminders.

The marker is a *private* extended property, which Google keeps on one
calendar's copy of an event only. Whoever sends the owner an invite can't set
it on their copy. Anyone who can write to the same calendar can, though (as can
another app using the key "signal"), so it's a convenience, not a boundary
against co-writers.
"""

from typing import Any

MARKER_KEY = "signal"
MARKER_VALUE = "1"


def marker_properties() -> dict[str, Any]:
    """The extendedProperties value that marks a new event as the tool's own."""
    return {"private": {MARKER_KEY: MARKER_VALUE}}


def is_tool_event(raw: dict[str, Any]) -> bool:
    """True when the event carries the tool's private marker."""
    properties = raw.get("extendedProperties")
    private = properties.get("private") if isinstance(properties, dict) else None
    return isinstance(private, dict) and private.get(MARKER_KEY) == MARKER_VALUE


def is_recurring(raw: dict[str, Any]) -> bool:
    """True for an occurrence of a repeating series, or the series itself."""
    return bool(raw.get("recurringEventId") or raw.get("recurrence"))


def own_attendee(raw: dict[str, Any]) -> dict[str, Any] | None:
    """The owner's own attendee entry when someone else invited them, else None.

    An event they organise isn't an invitation, even when they're on its guest list.
    """
    organizer = raw.get("organizer")
    if isinstance(organizer, dict) and organizer.get("self") is True:
        return None
    attendees = raw.get("attendees")
    if not isinstance(attendees, list):
        return None
    for attendee in attendees:
        if isinstance(attendee, dict) and attendee.get("self") is True:
            return attendee
    return None


def has_guests(raw: dict[str, Any]) -> bool:
    """True when people other than the owner are on the event.

    Needs no addresses, and doesn't rely on Google setting attendeesOmitted when
    maxAttendees cuts the list (that counts too). Any attendee list counts, even one
    holding only the owner's own entry, so the dialog's Guests line errs towards
    showing, on purpose.
    """
    attendees = raw.get("attendees")
    return raw.get("attendeesOmitted") is True or (isinstance(attendees, list) and bool(attendees))


def invite_response(raw: dict[str, Any]) -> str | None:
    """The owner's response to someone else's invite (needsAction, accepted, ...), else None."""
    attendee = own_attendee(raw)
    status = attendee.get("responseStatus") if attendee else None
    return status if isinstance(status, str) else None


def popup_minutes(reminders: object) -> tuple[int, ...]:
    """The popup entries' minutes in a Google reminder list, longest first (no email ones)."""
    if not isinstance(reminders, list):
        return ()
    popups = (r for r in reminders if isinstance(r, dict) and r.get("method") == "popup")
    return tuple(
        sorted({m for r in popups if isinstance(m := r.get("minutes"), int)}, reverse=True)
    )


def own_reminders(raw: dict[str, Any], defaults: tuple[int, ...]) -> tuple[int, ...] | None:
    """When the owner's popup reminders for this event come, in minutes before its start.

    Args:
        raw: The event.
        defaults: Its calendar's own reminders, for an event that uses them.

    Returns:
        The minutes, empty when it has no popup reminder, or None when the read didn't ask for them.
    """
    reminders = raw.get("reminders")
    if not isinstance(reminders, dict):
        return None
    if reminders.get("useDefault") is True:
        return defaults
    return popup_minutes(reminders.get("overrides"))
