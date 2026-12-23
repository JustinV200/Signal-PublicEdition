"""The actions that can raise a dialog: nothing without Allow, and only what was shown."""

import pytest
from fakes.rooms_asking import (
    HERE,
    OWN_LINE,
    ROWS,
    SKILL,
    access,
    file_row,
    preview,
    review,
    skills,
    state,
    view,
)
from fakes.rooms_room import DIGEST, FINGERPRINTS, JO_KEY, ROOM, member

from signal_console.rooms.actions.asking import ASKING
from signal_console.server.routes.registry import LOCAL
from signal_console.server.routes.rooms.writes import asking as asking_routes

EACH = pytest.mark.parametrize("row", ROWS, ids=[row.name for row in ROWS])


def serve(daemon, row=None, **replies):
    """The fake daemon with every read the dialogs make, and the row's write."""
    for path, answered in (state() | replies).items():
        daemon.answer(path, answered)
    if row:
        daemon.answer(row.path, row.reply)


def writes(daemon, row):
    """The writes to the row's path; `/code/share/setting` also reads, with the room alone."""
    bodies = daemon.bodies(row.path)
    if row.path != "/code/share/setting":
        return bodies
    return [body for body in bodies if "file_sharing" in body]


async def post(page, row):
    if row.route == "skill-approve":  # only a review this server handed over
        await page.get(f"{HERE}/skill?name={SKILL}")
    reply = await page.post(f"{HERE}/{row.route}", row.body)
    return reply.status, {} if reply.status == 500 else await reply.json()


@EACH
async def test_allow_sends_exactly_what_was_shown(rooms_page, rooms_daemon, row):
    serve(rooms_daemon, row)
    rooms_page.confirm.answers = [True]
    status, got = await post(rooms_page, row)
    assert (status, got["ok"]) == (200, True), got
    assert writes(rooms_daemon, row) == [row.sent]
    ((title, message),) = rooms_page.confirm.dialogs
    assert title == row.title
    assert all(text in message + "\n" for text in row.shows), message
    assert f"Room id: {ROOM[:16]}" in message and message.endswith('Room name: "Website project"')


@EACH
@pytest.mark.parametrize("answer", ["deny", "dialog fails", "changed meanwhile"])
async def test_without_a_good_allow_nothing_is_sent(rooms_page, rooms_daemon, row, answer):
    serve(rooms_daemon, row)
    confirm = rooms_page.confirm
    confirm.answers = [answer != "deny"]
    if answer == "dialog fails":
        confirm.while_open = lambda: (_ for _ in ()).throw(OSError("no desktop"))
    if answer == "changed meanwhile":
        confirm.while_open = lambda: rooms_daemon.answer(*row.change)
    status, got = await post(rooms_page, row)
    assert writes(rooms_daemon, row) == []
    if answer == "deny":
        assert (status, got["ok"], got["denied"]) == (200, False, True)
    elif answer == "changed meanwhile":
        assert (status, got["code"]) == (409, "changed_meanwhile")
    else:
        assert status == 500


HOSTILE = [
    "Sam\nKey: AAAA-BBBB",
    'Sam" Room id: 0000',
    "\u202eevil\u200b\u00a0",
    "W" * 20 + " Key: " + FINGERPRINTS[JO_KEY],
    "x" * 5000,
]


@pytest.mark.parametrize("name", HOSTILE)
async def test_a_hostile_name_cannot_rewrite_the_dialog(rooms_page, rooms_daemon, name):
    rows = view()["members"]
    effects = [f"This also changes: {name} is out of the room."] * 2
    serve(
        rooms_daemon,
        **{
            "/admin/view": view(name=name, members=[*rows[:2], member(JO_KEY, name=name)]),
            "/admin/preview": preview(f"{name} keeps their copy.", *effects, *["More."] * 18),
        },
    )
    rooms_page.confirm.answers = [False]
    reply = await rooms_page.post(f"{HERE}/kick", {"member": JO_KEY})
    assert (await reply.json())["denied"] is True
    lines = rooms_page.confirm.dialogs[0][1].split("\n")
    assert lines[0] == f"Key: {FINGERPRINTS[JO_KEY]}"
    assert "and 18 more changes" in lines
    ours = ("Key: ", "They keep", "Room id: ", "Member: ", "Also changes: ", "and ", "Room name: ")
    assert all(line.startswith(ours) for line in lines), lines
    assert "\u202e" not in "".join(lines)


async def test_the_longest_skill_dialog_still_fits(rooms_page, rooms_daemon):
    name, authors = "W" * 64, ("W" * 16 + "a", "W" * 16 + "b", "c", "d")
    files = [file_row(f"f{n}", "a\U000e0041", who) for n, who in enumerate(authors)]
    files.append(file_row("bin", None, "c"))
    replies = {
        "/skills/review": review(*files, name=name),
        "/skills/list": skills(name=name),
        "/agent/access": access(room_full_auto=True),
        "/admin/view": view(name="W" * 48),
    }
    serve(rooms_daemon, **replies)
    await rooms_page.get(f"{HERE}/skill?name={name}")
    rooms_page.confirm.answers = [False]
    reply = await rooms_page.post(f"{HERE}/skill-approve", {"name": name, "digest": DIGEST})
    assert (await reply.json())["denied"] is True
    message = rooms_page.confirm.dialogs[0][1]
    assert "Careful: 4 of its files hold characters you can't see." in message
    assert "1 of its files aren't text." in message
    assert "Room full auto is on" in message and "and 2 more" in message


@pytest.mark.parametrize(
    ("replies", "opened", "code"),
    [
        ({}, False, "not_shown"),
        ({"/skills/review": review(file_row("\u00a0", "x"))}, True, "not_shown"),
        ({"/skills/review": {**review(), "file_count": 2}}, True, "not_shown"),
    ],
)
async def test_an_unseen_or_incomplete_review_is_not_approved(
    rooms_page, rooms_daemon, replies, opened, code
):
    serve(rooms_daemon, **replies)
    if opened:
        await rooms_page.get(f"{HERE}/skill?name={SKILL}")
    reply = await rooms_page.post(f"{HERE}/skill-approve", {"name": SKILL, "digest": DIGEST})
    assert (await reply.json())["code"] == code
    assert rooms_daemon.bodies("/skills/approve") == []


async def test_the_daemons_refusal_opens_no_dialog(rooms_page, rooms_daemon):
    refusal = preview() | {"allowed": False, "reason": "Only the owner can do that."}
    serve(rooms_daemon, **{"/admin/preview": refusal})
    reply = await rooms_page.post(f"{HERE}/kick", {"member": JO_KEY})
    got = await reply.json()
    assert (got["code"], got["error"]) == ("refused", "Only the owner can do that.")
    assert rooms_page.confirm.dialogs == []


async def test_a_lost_reply_after_allow_says_so(rooms_page, rooms_daemon):
    serve(rooms_daemon)
    rooms_daemon.drop("/admin/end")
    rooms_page.confirm.answers = [True]
    got = await (await rooms_page.post(f"{HERE}/end", {})).json()
    assert got["error"].startswith("Couldn't tell whether it happened")
    assert rooms_page.activity()[0]["text"] == "sent, no answer: End the room?"
    assert OWN_LINE in rooms_page.confirm.dialogs[0][1]


async def test_the_phone_door_has_none_of_these(rooms_page, console, rooms_daemon):
    assert {route.door for route in asking_routes.ROUTES} == {LOCAL}
    assert len(asking_routes.ROUTES) == len(ASKING) + 1
    phone = console.services.rooms.for_phone()
    for path in ("/admin/kick", "/skills/approve", "/agent/access/set", "/files/deletes/send"):
        with pytest.raises(Exception, match="can't be done from here"):
            await phone.gate.ask_then_write(path, None)
    assert rooms_daemon.calls == []
