"""What goes without a dialog, and what must not: take-aways, quiet writes and stale windows."""

import pytest
from fakes.rooms_asking import HERE, REV, access, preview, state, view
from fakes.rooms_room import JO_KEY, ROOM

LEFT = (
    "You left the room, but some files couldn't be deleted: a.txt",
    "You left the room, but its files weren't all deleted: its folder couldn't be read.",
)


def serve(daemon, **replies):
    for path, answered in (state() | replies).items():
        daemon.answer(path, answered)


async def post(page, tail, body):
    reply = await page.post(f"{HERE}/{tail}", body)
    return reply.status, await reply.json()


@pytest.mark.parametrize(
    ("tail", "body", "path", "sent"),
    [
        ("access", {"noTools": True}, "/agent/access/set", {"tool_picks": []}),
        ("access", {"fullAuto": False}, "/agent/access/set", {"room_full_auto": False}),
        ("access", {"contribute": False}, "/agent/access/set", {"contribute": False}),
        ("skill-auto", {"on": False}, "/skills/auto-approve", {"on": False}),
        ("powers", {"member": JO_KEY, "powers": []}, "/admin/powers",
         {"member": JO_KEY, "powers": []}),
    ],
)  # fmt: skip
async def test_a_turn_off_reads_and_asks_nothing(rooms_page, rooms_daemon, tail, body, path, sent):
    rooms_daemon.answer(path, {**access(), "also": []})
    status, _ = await post(rooms_page, tail, body)
    assert status == 200
    assert len(rooms_daemon.calls) == 1
    assert rooms_daemon.bodies(path) == [{"room": ROOM, **sent}]


async def test_a_removal_never_asks_and_stops_an_open_addition(rooms_page, rooms_daemon):
    saved = ["Read", "Shell", "WebFetch"]
    serve(rooms_daemon, **{"/agent/access": access(tool_picks=saved)})
    rooms_daemon.answer("/agent/access/set", access(tool_picks=["Read", "Shell"]))
    await post(rooms_page, "access", {"removePicks": ["WebFetch"]})
    assert rooms_daemon.bodies("/agent/access/set") == [
        {"room": ROOM, "tool_picks": ["Read", "Shell"], "was": REV}
    ]
    # Refused for an old rev: nothing changed, and pressing again works at once.
    rooms_daemon.refuse("/agent/access/set", "Your choices for this room changed. Look again.")
    status, got = await post(rooms_page, "access", {"removePicks": ["WebFetch"]})
    assert (status, got["code"]) == (409, "changed_meanwhile")
    rooms_daemon.answer("/agent/access/set", access(tool_picks=[]))
    status, _ = await post(rooms_page, "access", {"removePicks": saved})
    assert status == 200
    assert rooms_daemon.bodies("/agent/access/set")[-1] == {"room": ROOM, "tool_picks": []}
    assert rooms_page.confirm.dialogs == []


async def test_a_harmless_addition_needs_no_dialog_and_a_rev(rooms_page, rooms_daemon):
    serve(rooms_daemon)
    rooms_daemon.answer("/agent/access/set", access(tool_picks=["Read", "Grep"]))
    await post(rooms_page, "access", {"addPicks": ["Grep"]})
    assert rooms_daemon.bodies("/agent/access/set") == [
        {"room": ROOM, "tool_picks": ["Read", "Grep"], "was": REV}
    ]
    serve(rooms_daemon, **{"/agent/access": access(rev=None)})
    for body in ({"addPicks": ["Glob"]}, {"fullAuto": True}):
        status, got = await post(rooms_page, "access", body)
        assert (status, got["code"]) == (409, "busy")  # nothing sent, so never "may have"
    assert len(rooms_daemon.bodies("/agent/access/set")) == 1
    assert rooms_page.confirm.dialogs == []


@pytest.mark.parametrize(
    "body",
    [
        *({"addPicks": [pick]} for pick in
          ("Bash", "shell", "Shell ", "mcp__*", "mcp__mail", "mcp__sessions__start", "a b")),
        {"addPicks": []},
        {"addPicks": ["Grep"], "removePicks": ["Read"]},
        {"noTools": False},
        {"fullAuto": 1},
    ],
)  # fmt: skip
async def test_a_pick_nobody_can_add_reaches_no_dialog(rooms_page, rooms_daemon, body):
    status, got = await post(rooms_page, "access", body)
    assert (status, got["code"]) == (400, "bad_request")
    assert rooms_daemon.calls == []


@pytest.mark.parametrize(
    ("tail", "body", "path"),
    [
        ("reinstate", {"member": JO_KEY}, "/admin/reinstate"),
        ("grants", {"member": JO_KEY, "grants": ["invite"]}, "/admin/grant"),
        ("setting", {"key": "model", "value": "sonnet"}, "/admin/setting"),
    ],
)
async def test_no_dialog_when_the_preview_needs_none(rooms_page, rooms_daemon, tail, body, path):
    serve(rooms_daemon, **{"/admin/preview": preview(needs_dialog=False)})
    rooms_daemon.answer(path, {"also": ["K7Q4 is out."]})
    status, got = await post(rooms_page, tail, body)
    assert (status, got["also"]) == (200, ["K7Q4 is out."])
    assert len(rooms_daemon.bodies(path)) == 1
    assert rooms_page.confirm.dialogs == []


async def test_grants_stop_at_a_deny_and_say_what_was_saved(rooms_page, rooms_daemon):
    rows = view()["members"]
    held = view(members=[*rows[:2], {**rows[2], "grants": ["shared_files"]}])
    serve(rooms_daemon, **{"/admin/view": held})
    rooms_daemon.answer("/admin/grant", {})  # no `also`: the reply must not read as "nothing"
    rooms_page.confirm.answers = [False]
    _, got = await post(rooms_page, "grants", {"member": JO_KEY, "grants": ["invite"]})
    assert (got["ok"], got["saved"], got["also"]) == (False, ["shared_files"], None)
    assert [body["on"] for body in rooms_daemon.bodies("/admin/grant")] == [False]


async def test_a_stale_payer_window_changes_nothing(rooms_page, rooms_daemon):
    serve(rooms_daemon)
    # The room's payer is `asker`; this window still shows `owner`.
    was = {"runsOn": "owner", "member": None, "include": [], "exclude": []}
    status, got = await post(rooms_page, "setting", {"key": "payer", "value": was, "was": was})
    assert (status, got["code"]) == (409, "changed_meanwhile")
    assert rooms_daemon.bodies("/admin/setting") == []


@pytest.mark.parametrize(
    ("tail", "body", "read", "write"),
    [
        ("reinstate", {"member": JO_KEY}, "/admin/preview", "/admin/reinstate"),
        ("access", {"removePicks": ["Read"]}, "/agent/access", "/agent/access/set"),
        ("kick", {"member": JO_KEY}, "/admin/view", "/admin/kick"),
    ],
)
async def test_a_failed_read_says_nothing_was_sent(
    rooms_page, rooms_daemon, tail, body, read, write
):
    serve(rooms_daemon)
    rooms_daemon.fail(read, 500)
    status, got = await post(rooms_page, tail, body)
    assert (status, got["code"]) == (409, "busy")
    assert rooms_daemon.bodies(write) == []


async def test_an_include_list_is_said_to_limit_who_runs(rooms_page, rooms_daemon):
    serve(rooms_daemon)
    was = {"runsOn": "asker", "member": None, "include": [], "exclude": []}
    value = {**was, "include": [JO_KEY]}
    rooms_page.confirm.answers = [False]
    await post(rooms_page, "setting", {"key": "payer", "value": value, "was": was})
    message = rooms_page.confirm.dialogs[0][1]
    assert message.startswith("Asks will run only on the PCs of the members included below.\n")


@pytest.mark.parametrize("delete", [True, False])
async def test_an_owners_leave_is_held(rooms_page, rooms_daemon, delete):
    you = {**view()["you"], "role": "owner"}
    serve(rooms_daemon, **{"/admin/view": view(you=you)})
    body = {"deleteCopy": delete, "recoveryCode": "SECRET"}
    status, got = await post(rooms_page, "leave", body)
    assert (status, got["code"]) == (501, "not_built")
    assert rooms_daemon.bodies("/admin/leave") == []


async def test_leaving_passes_no_code_and_tells_of_files_left(rooms_page, rooms_daemon):
    serve(rooms_daemon)
    rooms_daemon.answer("/admin/leave", {"also": []})
    await post(rooms_page, "leave", {"deleteCopy": False, "recoveryCode": "SECRET"})
    assert rooms_daemon.bodies("/admin/leave") == [{"room": ROOM, "delete_copy": False}]
    for words in LEFT:
        rooms_daemon.refuse("/admin/leave", words)
        rooms_page.confirm.answers = [True]
        status, got = await post(rooms_page, "leave", {"deleteCopy": True})
        assert (status, got["ok"], got["deleted"], got["also"]) == (200, True, False, None)
