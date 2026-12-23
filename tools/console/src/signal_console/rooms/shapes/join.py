"""Joining: the join state and summary, requests, codes, invites and suggestions.

Part of rooms/shapes.
"""

from typing import Any

from signal_console.rooms.shapes.fields import (
    NAME_CHARS,
    PAYER_CHARS,
    count,
    hex_or_none,
    is_on,
    is_shown,
    iso,
    iso_or_none,
    line,
    lines,
    lines_or_none,
    mode_of,
    number,
    obj,
    one_of,
    text_or_none,
)
from signal_console.rooms.shapes.people import people, person, person_told
from signal_console.rooms.shapes.told import NOT_SHOWN, MayBeEmpty, is_told

STAGES = (
    "summary",
    "requested",
    "syncing",
    "denied",
    "refused",
    "confirm_again",
    "joined",
    "left",
    "withdrawn",
    "removed",
    "ended",
    "unknown",  # ours: a stage this version doesn't know
)
RUNS_ON = ("asker", "owner", "member")
ALLOWS = {
    "shared_folder": "sharedFolder",
    "room_skills": "roomSkills",
    "room_agent": "roomAgent",
    "requests_to_your_main": "requestsToYourMain",
    "code_wip_sharing": "codeWipSharing",
    "intents": "intents",
}


def join_state(raw: object) -> dict[str, Any]:
    """JoinState from a daemon JoinStatus."""
    source = obj(raw)
    votes = source.get("votes")
    return {
        "room": hex_or_none(source.get("room")) or "",
        "name": line(source.get("name"), NAME_CHARS),
        "stage": one_of(source.get("stage"), STAGES, "unknown"),
        "ready": is_on(source.get("log_ready")),
        "votes": {
            "approved": people(votes.get("approved")),
            "waitingOn": people(votes.get("waiting_on")),
        }
        if isinstance(votes, dict)
        else None,
        "newMembers": people(source.get("unknown_members")),
        "deniedBy": person(source.get("denied_by")),  # TODO: the daemon doesn't send it yet (Q8)
        "text": line(source.get("text")),
    }


def _summary_told(shown: dict[str, Any]) -> dict[str, Any]:
    """What a RoomSummary tells, in the daemon's fields."""
    payer, warning = shown["payer"], shown["fullTrustWarning"]
    member = person_told(payer["member"]) if payer["member"] else None
    return {
        "room": shown["room"],
        # The members, keys and mode still say which room; a rename must not block every join.
        "name": MayBeEmpty(shown["name"]),
        "members": [person_told(member) for member in shown["members"]],
        "mode": shown["mode"],
        "mode_line": shown["modeLine"],
        "allows": {theirs: shown["allows"][ours] for theirs, ours in ALLOWS.items()},
        "payer": {
            "runs_on": payer["runsOn"],
            # Named exactly when the agent runs on one member's machine.
            "member": member if payer["runsOn"] == "member" else MayBeEmpty(None),
            "text": payer["text"],
        },
        "join_report": {
            "automatic": shown["joinReport"]["automatic"],
            "opt_in": shown["joinReport"]["optIn"],
            "opt_in_ticked": NOT_SHOWN,  # the page always starts with nothing ticked
        },
        "ip_notice": shown["ipNotice"],
        "full_trust_warning": warning if shown["mode"] == "full_trust" else MayBeEmpty(warning),
        "hash": shown["hash"],
    }


def room_summary(raw: object) -> dict[str, Any]:
    """RoomSummary from a daemon Summary.

    `hash` passes unchanged, since the page sends it back to agree. It is "" unless the page
    tells the whole summary, so one that hides something can't be confirmed.
    """
    source = obj(raw)
    allows, payer, report = (obj(source.get(k)) for k in ("allows", "payer", "join_report"))
    name = line(source.get("name"), NAME_CHARS)
    shown = {
        "room": hex_or_none(source.get("room")) or "",
        "name": name if is_shown(name) else "",  # the page's "(no name)"
        "members": people(source.get("members")),
        "mode": mode_of(source.get("mode")) or "chat_only",
        "modeLine": line(source.get("mode_line")),
        "allows": {ours: is_on(allows.get(theirs)) for theirs, ours in ALLOWS.items()},
        "model": None,  # TODO: read and tell it once the daemon sends it
        "payer": {
            "runsOn": one_of(payer.get("runs_on"), RUNS_ON, "asker"),
            "member": person(payer.get("member")),
            "text": line(payer.get("text"), PAYER_CHARS),
        },
        "joinReport": {
            "automatic": lines(report.get("automatic")),
            "optIn": lines(report.get("opt_in")),
        },
        "ipNotice": line(source.get("ip_notice")),
        "fullTrustWarning": lines_or_none(source.get("full_trust_warning")),
        "hash": hex_or_none(source.get("hash")) or "",
    }
    if not is_told(source, _summary_told(shown)):
        shown["hash"] = ""
    return shown


def join_summary(reply: object) -> dict[str, Any]:
    """`room_summary` of a ready /join/summary reply; no hash with a field beside the summary."""
    shown = room_summary(obj(reply).get("summary"))
    # What is inside the summary is checked by `room_summary`.
    if not is_told(reply, {"ready": True, "summary": NOT_SHOWN}):
        shown["hash"] = ""
    return shown


def join_request(raw: object) -> dict[str, Any] | None:
    """JoinRequest, or None without its id or joiner, or a `via` we know."""
    source = obj(raw)
    request, joiner = hex_or_none(source.get("request")), person(source.get("joiner"))
    # The owner approves from this: a way in we don't know must not read as one we do.
    via = one_of(source.get("via"), ("code", "invite"), None)
    if request is None or joiner is None or via is None:
        return None
    # TODO: the daemon doesn't send `ts`, `code_public` or `inviter` yet (Q9).
    return {
        "id": request,
        "joiner": joiner,
        "via": via,
        "at": iso_or_none(source.get("ts")),
        "codePublic": text_or_none(source.get("code_public"), NAME_CHARS),
        "inviter": person(source.get("inviter")),
        "approved": people(source.get("approved")),
        "waitingOn": people(source.get("waiting_on")),
        "youCanVote": is_on(source.get("you_can_vote")),
        "youCanOverride": is_on(source.get("you_can_override")),
    }


def join_code(raw: object) -> dict[str, Any] | None:
    """JoinCode, or None without its id or author."""
    source = obj(raw)
    entry, author = hex_or_none(source.get("code_entry")), person(source.get("author"))
    if entry is None or author is None:
        return None
    return {
        "id": entry,
        "author": author,
        "publicPart": text_or_none(source.get("public"), NAME_CHARS),
        "expiresAt": iso(source.get("expires")),
        "secondsLeft": count(source.get("seconds_left")),
        "uses": number(source.get("uses")),
        # Whether this PC holds the code open, and the wrong tries so far (3 close it).
        "openHere": is_on(source.get("open_here")),
        "failed": number(source.get("failed")),
    }


def invite_row(raw: object) -> dict[str, Any] | None:
    """InviteRow from an invite card, or None without its ids or inviter."""
    source = obj(raw)
    invite, room = hex_or_none(source.get("invite")), hex_or_none(source.get("room"))
    inviter = person(source.get("inviter"), with_role=False)
    if invite is None or room is None or inviter is None:
        return None
    mode = obj(obj(source.get("create")).get("body")).get("mode")
    return {
        "invite": invite,
        "room": room,
        "roomName": line(source.get("room_name"), NAME_CHARS),
        "mode": mode_of(mode),
        "inviter": inviter,
        "expiresAt": iso(source.get("expires")),
    }


def suggestion(raw: object) -> dict[str, Any] | None:
    """Suggestion, or None without its id or either person."""
    source = obj(raw)
    entry = hex_or_none(source.get("suggestion"))
    by, invitee = person(source.get("by")), person(source.get("invitee"))
    if entry is None or by is None or invitee is None:
        return None
    return {"id": entry, "by": by, "invitee": invitee, "at": iso(source.get("ts"))}
