"""A room with something in every reply, and every way to spoil one of its replies.

For test_checked.py: losing any of these replies changes the page.
"""

import copy
from collections.abc import Iterator
from typing import Any

from fakes.rooms_samples import (
    AGENT_STATUS,
    ANSWERS,
    CAN,
    CHAT,
    DM_OLDER,
    DM_REQUEST,
    FILES,
    JOIN_REQUESTS,
    JOIN_STATUS,
    LOG,
    MEMBER_RELAY,
    OWN_KEY,
    PRIYA_KEY,
    REPO,
    REPORT_LIST,
    REPORT_MINE,
    ROOMS_LIST,
    SAM_KEY,
    SKILLS,
    STATUS,
    TS,
    admin_view,
    dm_listed,
    member,
    person_of,
    presence_view,
    sync_status,
)

PENDING = "d00d" * 16
_LISTED = {**ROOMS_LIST["rooms"][0], "last_activity": None}  # so the newest message is asked for
_SHARED = {"repo": REPO, "shared": ["api.ts"], "text": "You and Sam Reyes both have api.ts open"}
_BLANKED = {"repo": REPO, "shared": [], "text": "", "withdrawn": True}
_REPORT = REPORT_LIST["reports"][0]
_SERVERS = {"mcp_servers": ["mail"]}
_TICKED = {
    "files": [{"name": "cv.txt", "size": 40}],
    "scripts": [{"name": "backup", "about": "Copies my files"}],
}
_SEEN = [{"hash": "c3" * 32, "readers": [SAM_KEY], "text": "Seen"}]
_VOTES = {"approved": [person_of(SAM_KEY, "owner")], "waiting_on": [person_of(OWN_KEY)]}
_WHO = {"key": SAM_KEY, "repo": REPO}

FULL: dict[str, Any] = {
    **ANSWERS,
    "/rooms/list": {"rooms": [_LISTED, {**_LISTED, "id": PENDING, "status": "pending"}]},
    "/admin/view": admin_view(kicked=[person_of(PRIYA_KEY)]),
    "/agent/status": {
        **AGENT_STATUS,
        "last_error": "the run stopped",
        "last_clear": {"by": OWN_KEY, "ts": TS},
    },
    "/chat/list": {"messages": CHAT, "next": "9", "skipped": 0},
    # A waiting one, so presence isn't asked for it: an open one's is test_dms.py's.
    "/dm/list": {
        "dms": [dm_listed(state="waiting", files_folder="C:\\Rooms\\Sam", older=[DM_OLDER])],
        "requests": [DM_REQUEST],
    },
    "/events/list": {
        "events": [
            {
                "kind": "overlap",
                "who": SAM_KEY,
                "who_name": "Sam Reyes",
                "ts": TS,
                "data": _SHARED,
            },
            {"kind": "conflict", "who": None, "ts": TS, "data": _BLANKED},
        ],
        "more": False,
    },
    "/files/deletes": {"held": 25, "sample": ["shared/old.ts"]},
    "/files/list": {**FILES, "rows": [{**FILES["rows"][0], "conflict": True}]},
    "/join/invite/suggestions": {
        "suggestions": [
            {
                "suggestion": "5e" * 32,
                "by": person_of(SAM_KEY),
                "invitee": person_of(PRIYA_KEY),
                "ts": TS,
            }
        ]
    },
    "/join/requests": {"requests": [{**JOIN_REQUESTS["requests"][0], **_VOTES}]},
    "/join/status": {
        **JOIN_STATUS,
        "log_ready": True,
        "votes": _VOTES,
        "unknown_members": [person_of(SAM_KEY)],
    },
    "/member_relay/show": {
        **MEMBER_RELAY,
        **dict.fromkeys(("on", "running", "reached"), True),
        "clients": 2,
        "url": "https://203.0.113.7:4433",
        "error": "the port is taken",
    },
    "/presence/view": presence_view(seen={"chat": _SEEN, "agent": copy.deepcopy(_SEEN)}),
    "/report/list": {"reports": [{**_REPORT, "report": {**_REPORT["report"], **_SERVERS}}]},
    "/report/mine": {**REPORT_MINE, "opt_in": {**REPORT_MINE["opt_in"], **_TICKED}},
    "/skills/list": {
        **SKILLS,
        "auto_approve": True,
        "skills": [{**SKILLS["skills"][0], "state": "approved"}],
    },
    "/status": {**STATUS, "relays": {"mode": "custom", "urls": ["https://relay.example"]}},
}
# Not in the daemon yet. With them, /events/list and most of /presence/view aren't asked.
LATER: dict[str, Any] = {
    "/links": {"links": [{"name": "Jo Park", "path": "direct", "relay": None, "rtt_ms": 12}]},
    "/code/work": {
        "mine": [{"repo": REPO, "at": TS, "next_at": None, "files": 2, "skipped": None}],
        "peers": [{**_WHO, "at": TS, "files": 1, "ref": "main"}],
        "intents": [
            {**_WHO, "branch": "main", "paths": ["api.ts"], "task": "Fix login", "since": TS}
        ],
        "warnings": [
            {
                "kind": "conflict",
                "repo": REPO,
                "branch": "main",
                "who": SAM_KEY,
                "paths": ["api.ts"],
                "text": "Sam Reyes changed api.ts too",
            }
        ],
    },
}
_NOTHING_TICKED = {**REPORT_MINE, "report": None, "opt_in": {**REPORT_MINE["opt_in"], "ticked": []}}
_ODD = "\u202e" + "N" * 62 + "\u3164"  # a name the daemon takes, and nothing we'd choose
_NULLS = {
    "computer": {**dict.fromkeys(("os", "cpu", "cores", "ram_gb", "disk_gb")), "gpus": []},
    "claude": dict.fromkeys(("plan", "five_hour_left_pct", "weekly_left_pct")),
}
_OUT = {"own_status": "kicked", "you": {"key": OWN_KEY, "role": "member", "can": CAN}}
# Replies the daemon can honestly give, some with what a member chose at its limits.
HONEST: tuple[tuple[str, Any], ...] = (
    ("/admin/view", admin_view(name=None, settings={"name": None, "model": None, "payer": None})),
    ("/admin/view", admin_view(members=[member(SAM_KEY, "owner", name=_ODD)], **_OUT)),
    ("/admin/view", admin_view(ended=True, index_status="ended")),
    ("/admin/log", {"rows": [{**LOG["rows"][0], "ts": 10**15}, {"state": "waiting"}]}),
    ("/presence/view", presence_view(seen={"chat": [], "agent": []})),
    ("/sync/status", sync_status(own_mode=None, peers=[])),
    ("/sync/status", {"rooms": []}),
    ("/events/unread", {"rooms": {}}),
    ("/events/list", {"events": [], "more": False}),
    # An odd `withdrawn` with no text to lose is a withdrawn event (R1).
    (
        "/events/list",
        {
            "events": [
                {
                    "kind": "conflict",
                    "who": None,
                    "data": {"repo": REPO, "shared": [], "text": "", "withdrawn": "yes"},
                }
            ],
            "more": False,
        },
    ),
    # A skill's description is blank while its files are copied (Amendment 26).
    ("/skills/list", {**SKILLS, "skills": [{**SKILLS["skills"][0], "description": ""}]}),
    ("/join/invites", {"invites": []}),
    ("/join/status", {**JOIN_STATUS, "votes": None}),
    ("/join/status", {**JOIN_STATUS, "stage": "a_later_one"}),  # shows as `unknown` (R2)
    (
        "/files/list",
        {
            "rows": [
                {**FILES["rows"][0], "path": "\u202e\u3164" + "p" * 398, "agent": None},
                {**FILES["rows"][0], "state": "syncing", "synced_at": None, "done": 0},
                {**FILES["rows"][0], "conflict": True, "note": "disk full"},
            ],
            "last_synced": None,
        },
    ),
    (
        "/skills/list",
        {"available": False, "reason": "chat only", "auto_approve": False, "skills": []},
    ),
    # A folder whose casefolded name is 3 times as long as its own.
    (
        "/skills/list",
        {
            **SKILLS,
            "skills": [
                *SKILLS["skills"],
                {**SKILLS["skills"][0], "name": "\u0390".casefold() * 255, "problem": "bad name"},
            ],
        },
    ),
    ("/report/mine", {**REPORT_MINE, "report": None}),
    ("/report/mine", _NOTHING_TICKED),
    (
        "/report/list",
        {"reports": [{**_REPORT, "name": _ODD, "report": {**_REPORT["report"], **_NULLS}}]},
    ),
)
# What a member can do to a list of members' own text: (route, reply, the field that has to be
# named, how many of its rows stay).
_WARNING = FULL["/events/list"]["events"][0]
_FAR = {**_WARNING, "ts": TS - 1, "data": {**_SHARED, "shared": ["pay.py"]}}
_WITHDRAWN = {**_WARNING, "data": _BLANKED}
_WORK = LATER["/code/work"]
_ODD_FLAG = {**_WARNING, "data": {**_SHARED, "withdrawn": "no"}}
NOT_ALL: tuple[tuple[str, Any, str, int], ...] = (
    # An odd `withdrawn` beside text: it may be a real warning.
    ("/events/list", {"events": [_FAR, _ODD_FLAG], "more": False}, "room.code.warnings", 1),
    ("/files/list", {**FULL["/files/list"], "rows": [*FILES["rows"], {}]}, "room.files.rows", 1),
    ("/files/list", {**FILES, "rows": [{}, *FILES["rows"]]}, "room.code.sharedFiles", 1),
    ("/skills/list", {**SKILLS, "skills": [*SKILLS["skills"], {}]}, "room.skills.skills", 1),
    (
        "/report/list",
        {"reports": [*FULL["/report/list"]["reports"], {}]},
        "room.reports.reports",
        1,
    ),
    ("/code/work", {**_WORK, "peers": [*_WORK["peers"], {}]}, "room.code.work", 1),
    ("/code/work", {**_WORK, "warnings": [{}, *_WORK["warnings"]]}, "room.code.warnings", 1),
    # Long paths: the daemon cut its page at 512 KB.
    ("/events/list", {"events": [_FAR, _WARNING], "more": True}, "room.code.warnings", 2),
    # As many as we asked for: a real conflict may be older than all of them.
    ("/events/list", {"events": [_WITHDRAWN] * 50, "more": False}, "room.code.warnings", 0),
    ("/events/list", {"events": [_WARNING] * 50, "more": False}, "room.code.warnings", 50),
)
GONE = object()


def spoiled(reply: Any) -> Iterator[tuple[str, str, Any]]:
    """Each place in `reply` gone, null, and of the wrong type: (place, what was done, the reply).
    A place has no list positions: `rooms.peers.online`.

    Items of a list become null and the wrong type; a shorter list is an honest reply.
    """
    for path in _places(reply):
        old = _at(reply, path)
        wrong: Any = 7 if isinstance(old, str | dict | list) else "x"
        for word, new in (("gone", GONE), ("null", None), ("wrong", wrong)):
            if new is old or (new is GONE and isinstance(path[-1], int)):
                continue
            changed = copy.deepcopy(reply)
            holder = _at(changed, path[:-1])
            if new is GONE:
                del holder[path[-1]]
            else:
                holder[path[-1]] = new
            place = ".".join(key for key in path if isinstance(key, str))
            yield place, word, changed


def _places(value: Any, path: tuple = ()) -> Iterator[tuple]:
    if path:
        yield path
    items = value.items() if isinstance(value, dict) else ()
    for key, item in enumerate(value) if isinstance(value, list) else items:
        yield from _places(item, (*path, key))


def _at(value: Any, path: tuple) -> Any:
    for key in path:
        value = value[key]
    return value
