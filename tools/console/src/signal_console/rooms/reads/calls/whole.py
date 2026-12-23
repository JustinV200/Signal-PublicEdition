"""What a whole reply holds, per daemon route. A reply that isn't whole counts as a failed read.

Part of rooms/reads/calls. `RoomReads` looks every route up here, so one that isn't in the
table can't be read. What would read as "none", "off", 0 or good news when it's missing is
asked for. A name, a time or a text that is missing shows as missing, so it isn't here.

The lists in `MEMBER_FED` are made of what members write themselves, so there one odd row, or a
page cut short, mustn't cost the others: the good rows stay and the field counts as unchecked.
Everywhere else one odd row fails the reply.
"""

from typing import Any

from signal_console.rooms.reads.calls.patterns import (
    TEXT,
    TIME,
    are_flags,
    has_tries,
    is_count,
    is_id,
    is_plain_or_blank,
    is_repo,
    is_text,
    is_time,
    is_unread,
    is_waiting_entry,
    keeps,
    keeps_work,
    one_of_these,
)
from signal_console.rooms.shapes import (
    code_warning,
    dm_request,
    dm_row,
    history_rows,
    invite_row,
    is_withdrawn,
    join_code,
    join_request,
    known_person,
    linked_repo,
    member,
    member_report,
    payer,
    person,
    room_file,
    room_skill,
    suggestion,
    waiting_share,
    working_asks,
)

WARNING_KINDS = ("overlap", "conflict")
# A stranger's card: its label can warn of someone posing as a person you know.
_JUDGED = {"fingerprint": is_text, "label": str, "label_text": is_text}
# The approvals: rooms/shapes itself refuses one that isn't told whole.
_APPROVAL: dict[str, Any] = {}

# Route -> its lists of members' own text. A new route with such a list belongs here.
MEMBER_FED: dict[str, tuple[str, ...]] = {
    "/code/work": ("peers", "intents", "warnings"),
    "/events/list": ("events",),
    "/files/list": ("rows",),
    "/report/list": ("reports",),
    "/skills/list": ("skills",),
}

WHOLE: dict[str, dict[str, Any]] = {
    "/admin/log": {"rows": [(is_waiting_entry, keeps(history_rows, {}))]},
    "/admin/opt_in/summary": _APPROVAL,
    "/admin/preview": _APPROVAL,
    "/admin/view": {
        "mode": str,
        "own_status": str,
        "ended": bool,
        # A role we don't know passes and shows as unknown (`role_of`); one bad word mustn't
        # cost the page.
        "you": {"key": is_id, "role": str, "can": are_flags},
        "members": [
            lambda row: member(row, ""),
            {
                "role": str,
                "mode": str,
                "opted_in": bool,
                "grants": [str],
                "powers": [str],
            },
        ],
        "kicked": [person],
        "settings": dict,
        "opt_in_needed": bool,
        "recovery_code_waiting": bool,
    },
    "/agent/access": {"tool_picks": [str], "room_full_auto": bool},
    "/agent/status": {
        "enabled": bool,
        "payer": (None, payer),
        "asks": [keeps(working_asks, {}, "")],
        "last_error": TEXT,
        "last_compact": (None, {"ts": is_time}),
        "last_clear": (None, {"ts": is_time}),
    },
    "/agent/tools": {"builtin": [str], "servers": [str]},
    # A thread counts the messages it can't show in `skipped`, so any object will do.
    "/chat/list": {"messages": [dict], "next": TEXT, "skipped": is_count},
    "/code/repos/list": {"repos": [linked_repo]},
    "/code/share/pending": {"pending": [waiting_share, {"size": is_count}]},
    "/code/share/setting": {"file_sharing": one_of_these("on", "ask", "off")},
    "/code/work": {
        "mine": [keeps_work("mine"), {"files": is_count, "skipped": TEXT}],
        "peers": [keeps_work("peers"), {"files": is_count}],
        "intents": [keeps_work("intents"), {"paths": [str]}],
        "warnings": [
            lambda row: code_warning(row, {}),
            {"who": TEXT, "paths": [str], "text": is_text},  # `who` null is main
        ],
    },
    # A row that isn't whole fails the list: a dropped or half-read one would hide a direct
    # message, or show its folder or block as off.
    "/dm/list": {
        "dms": [
            dm_row,
            {
                "room": is_id,
                "person": is_id,
                "name": TEXT,
                "fingerprint": is_text,
                "state": one_of_these("waiting", "open", "ended"),
                "folder": bool,
                "you": bool,
                "them": bool,
                "files_folder": TEXT,
                "blocked": bool,
                "older": [is_id],
            },
        ],
        "requests": [
            dm_request,
            {"person": is_id, "fingerprint": is_text, "room": {"id": is_id}, "at": is_time},
        ],
    },
    "/events/list": {
        "events": [
            (
                is_withdrawn,
                {
                    "kind": one_of_these(*WARNING_KINDS),
                    "who": TEXT,
                    "data": {"repo": is_repo, "shared": [str], "text": is_text},
                },
            ),
            is_plain_or_blank,
        ],
        "more": bool,
    },
    "/events/unread": {"rooms": is_unread},
    "/files/deletes": {"held": is_count, "sample": [str]},
    "/files/list": {
        "rows": [
            lambda row: room_file(row, {}),
            {"size": is_count, "state": str, "executable": bool, "conflict": bool},
        ],
        "last_synced": TIME,
    },
    "/join/codes": {"codes": [join_code, {"seconds_left": int, "open_here": bool}, has_tries]},
    "/join/invite/people": {"people": [known_person, {"via_room": is_id}]},
    "/join/invite/suggestions": {"suggestions": [suggestion, {"invitee": _JUDGED}]},
    "/join/invites": {"invites": [invite_row, {"inviter": _JUDGED}]},
    "/join/requests": {
        "requests": [
            join_request,
            {"joiner": _JUDGED, "you_can_vote": bool, "you_can_override": bool},
            {"approved": [person], "waiting_on": [person]},
        ]
    },
    "/join/status": {
        "room": is_id,
        "log_ready": bool,
        "stage": is_text,  # one we don't know shows as `unknown`
        "votes": (None, {"approved": [person], "waiting_on": [person]}),
        "unknown_members": [person, _JUDGED],
    },
    "/join/summary": {"ready": bool},
    "/links": {"links": [dict]},
    "/member_relay/show": {
        "on": bool,
        "running": bool,
        "reached": bool,
        "clients": is_count,
        "url": TEXT,
        "error": TEXT,
    },
    "/presence/settings": {"typing": bool, "receipts": bool},
    "/presence/view": {
        "members": [{"key": is_id, "you": bool, "online": bool, "last_seen": TIME}],
        "seen": dict.fromkeys(("chat", "agent"), [{"hash": is_id, "readers": [is_id]}]),
    },
    "/report/list": {
        "reports": [
            member_report,
            {
                "report": {
                    "tools": [{"id": str, "shared": bool}],
                    "computer": {"gpus": [{"name": str}]},
                    "claude": dict,
                    "skills": [str],
                    "mcp_servers": [str],
                }
            },
        ]
    },
    "/report/mine": {
        "report": (None, {"opt_in": dict}),
        "opt_in": {
            "ticked": [str],
            "files": [{"name": str}],
            "information": TEXT,
            "scripts": [{"name": str}],
        },
    },
    "/skills/list": {
        "available": bool,
        "auto_approve": bool,
        "skills": [
            room_skill,
            {"file_count": is_count, "total_bytes": is_count, "state": str, "problem": TEXT},
        ],
    },
    "/skills/review": _APPROVAL,
    "/status": {"fingerprint": str, "node_id": str, "relays": {"mode": str, "urls": [str]}},
    "/sync/status": {
        "rooms": [
            {
                "room": is_id,
                "own_status": str,
                "own_mode": TEXT,
                "peers": [{"kind": str, "online": bool, "last_pull_ok": TIME}],
            }
        ]
    },
}
