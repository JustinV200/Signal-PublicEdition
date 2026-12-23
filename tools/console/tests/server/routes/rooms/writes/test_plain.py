"""Every plain and held write route, one row each: what the daemon gets and the page is told."""

import pytest
from fakes.rooms_samples import SAM_KEY, dm_listed

from signal_console.rooms.actions import HELD

ROOM, ID = "ab" * 32, "cd" * 32
REPO = "0f" * 8
HERE = f"/api/rooms/{ROOM}"

# (route, body, daemon path, daemon body, daemon reply, part of our reply, changed parts)
ROWS = [
    ("/api/rooms/join", {"code": " abcde-fg "}, "/join/pair", {"code": " abcde-fg "},
     {"stage": "summary"}, {}, ["list"]),
    (f"{HERE}/join-cancel", {}, "/join/decline", {"room": ROOM}, {"declined": "left"},
     {"outcome": "left"}, ["list", "head"]),
    ("/api/rooms/invites/accept", {"invite": ID, "inviter": ID}, "/join/invites/accept",
     {"invite": ID, "inviter": ID}, {"stage": "syncing"}, {}, ["list"]),
    ("/api/rooms/invites/decline", {"invite": ID, "inviter": ID}, "/join/invites/decline",
     {"invite": ID, "inviter": ID}, {"declined": ID}, {}, ["list"]),
    (f"{HERE}/vote", {"request": ID, "choice": "override"}, "/join/vote",
     {"room": ROOM, "request": ID, "choice": "override"}, {"entry": ID}, {},
     ["list", "head", "members"]),
    (f"{HERE}/code-create", {"expiresIn": 900}, "/join/codes/create",
     {"room": ROOM, "expires_s": 900},
     {"code": "AB-CD", "code_entry": ID, "public": "AB", "expires_at": 0},
     {"code": "AB-CD", "codeId": ID, "publicPart": "AB"}, ["codes"]),
    (f"{HERE}/code-revoke", {"codeId": ID}, "/join/codes/revoke",
     {"room": ROOM, "code_entry": ID}, {}, {}, ["codes"]),
    (f"{HERE}/invite", {"member": ID}, "/join/invite", {"room": ROOM, "invitee": ID},
     {"delivered": True}, {"delivered": True}, ["members"]),
    (f"{HERE}/chat", {"text": "  hi \n\n"}, "/chat/send", {"room": ROOM, "text": "  hi \n\n"},
     {"hash": ID, "ts": 0}, {"hash": ID, "at": "1970-01-01T00:00:00.000+00:00"}, None),
    (f"{HERE}/ask", {"text": "why"}, "/agent/ask", {"room": ROOM, "text": "why"},
     {"hash": ID, "runner": ID}, {"hash": ID, "runner": ID}, None),
    (f"{HERE}/compact", {}, "/agent/compact", {"room": ROOM}, {"hash": ID}, {}, ["agent"]),
    (f"{HERE}/clear", {}, "/agent/clear", {"room": ROOM, "confirm": True}, {}, {},
     ["agent", "thread"]),
    (f"{HERE}/typing", {"typing": False}, "/presence/typing", {"room": ROOM, "typing": False},
     {}, {}, None),
    (f"{HERE}/skill-unapprove", {"name": "a b"}, "/skills/unapprove",
     {"room": ROOM, "name": "a b"}, {}, {}, ["skills"]),
    (f"{HERE}/relay", {"on": False}, "/member_relay/set", {"room": ROOM, "on": False},
     {"on": False}, {}, ["settings"]),
    (f"{HERE}/repo-unlink", {"repo": REPO}, "/code/repos/unlink", {"room": ROOM, "repo": REPO},
     {}, {}, ["code"]),
    (f"{HERE}/deletes-restore", {}, "/files/deletes/restore", {"room": ROOM}, {"restored": 2},
     {"restored": 2}, ["files"]),
    (f"{HERE}/file-open", {"path": " a/b  c.md"}, "/files/open",
     {"room": ROOM, "path": " a/b  c.md"}, {"opened": " a/b  c.md"}, {}, None),
    (f"{HERE}/file-show", {"path": "a.ps1"}, "/files/show", {"room": ROOM, "path": "a.ps1"},
     {"shown": "a.ps1"}, {}, None),
    ("/api/rooms/dm", {"member": ID}, "/dm/open", {"member": ID},
     {"room": ROOM, "state": "waiting"}, {"room": ROOM, "state": "waiting"}, ["list"]),
    (f"{HERE}/dm-mode", {"folder": True}, "/dm/mode", {"room": ROOM, "folder": True},
     {"folder": False, "you": True, "them": False}, {"you": True}, ["list", "head", "files"]),
    (f"{HERE}/dm-end", {"block": True}, "/dm/end", {"room": ROOM, "block": True},
     {"ended": True, "blocked": True}, {"blocked": True}, ["list", "head"]),
    ("/api/rooms/dm-block", {"member": ID, "on": False}, "/dm/block", {"member": ID, "on": False},
     {"blocked": False}, {"blocked": False}, ["list"]),
]  # fmt: skip


@pytest.mark.parametrize("row", ROWS, ids=[row[2] for row in ROWS])
async def test_each_route_sends_and_answers(rooms_page, rooms_daemon, row):
    route, body, path, sent, answered, ours, changed = row
    rooms_daemon.answer(path, answered)
    reply = await rooms_page.post(route, body)
    got = await reply.json()
    assert (reply.status, got["ok"]) == (200, True)
    assert rooms_daemon.bodies(path) == [sent]
    assert ours.items() <= got.items()
    assert [data["parts"] for _, data in rooms_page.events()] == ([changed] if changed else [])


async def test_a_bad_body_reaches_no_daemon_route(rooms_page, rooms_daemon):
    for route, body, *_ in ROWS:
        bad = [{**body, "extra": 1}]
        bad += [{**body, name: None} for name in body]
        bad += [{k: v for k, v in body.items() if k != name} for name in body]
        for wrong in bad:
            reply = await rooms_page.post(route, wrong)
            assert (reply.status, (await reply.json())["code"]) == (400, "bad_request"), wrong
    assert rooms_daemon.calls == []


async def test_held_routes_do_nothing(rooms_page, rooms_daemon):
    for action in HELD:
        route = "/api/rooms/" + action.tail.replace("{room}", ROOM)
        for body in ({}, dict.fromkeys(action.fields, ["odd"])):
            reply = await rooms_page.post(route, body)
            assert (reply.status, (await reply.json())["code"]) == (501, "not_built"), route
    assert rooms_daemon.calls == []
    assert rooms_page.confirm.dialogs == []


@pytest.mark.parametrize(
    ("route", "body", "path"),
    [
        (f"{HERE}/chat", {"text": "hi"}, "/chat/send"),  # content
        (f"{HERE}/skill-unapprove", {"name": "a"}, "/skills/unapprove"),  # a turn-off
    ],
)
async def test_a_lost_reply_says_so_and_is_not_retried(rooms_page, rooms_daemon, route, body, path):
    rooms_daemon.drop(path)
    reply = await rooms_page.post(route, body)
    got = await reply.json()
    assert (reply.status, got["code"]) == (502, "daemon_error")
    assert got["error"].startswith("Couldn't tell whether it happened")
    assert len(rooms_daemon.bodies(path)) == 1
    assert len(rooms_page.events()) == (1 if "skill" in path else 0)


@pytest.mark.parametrize(
    ("rows", "status"),
    [([], 200), ([dm_listed(state="waiting")], 200), ([dm_listed()], 409), (None, 409)],
    ids=["no message", "waiting", "open", "unreadable"],
)
async def test_blocking_alone_is_refused_while_a_direct_message_may_be_open(
    rooms_page, rooms_daemon, rows, status
):
    """/dm/block would leave it and its folder running (contract Amendment 63)."""
    if rows is not None:
        rooms_daemon.answer("/dm/list", {"dms": rows, "requests": []})
    else:
        rooms_daemon.fail("/dm/list", 500)
    rooms_daemon.answer("/dm/block", {"blocked": True})
    reply = await rooms_page.post("/api/rooms/dm-block", {"member": SAM_KEY, "on": True})
    assert reply.status == status, await reply.text()
    assert len(rooms_daemon.bodies("/dm/block")) == (1 if status == 200 else 0)
    assert rooms_page.activity() == []
