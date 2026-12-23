"""join-confirm: the ticks on screen are saved first, or nothing is signed."""

import asyncio

import pytest

ROOM, HASH = "ab" * 32, "cd" * 32
ROUTE = f"/api/rooms/{ROOM}/join-confirm"
BODY = {
    "summary": HASH,
    "email": "me@example.com",
    "emailConsent": True,
    "trustConfirm": False,
    "optIn": ["files"],
}


def _status(stage: str) -> dict:
    return {
        "room": ROOM,
        "stage": stage,
        "log_ready": True,
        "votes": None,
        "unknown_members": [],
    }


def _writes(daemon) -> list[str]:
    return [path for path, _ in daemon.calls if path != "/join/status"]


@pytest.mark.parametrize(
    ("stage", "ticks"), [("summary", []), ("confirm_again", ["files"]), ("withdrawn", [])]
)
async def test_ticks_go_before_the_join(rooms_page, rooms_daemon, stage, ticks):
    rooms_daemon.answer("/join/status", _status(stage))
    rooms_daemon.answer("/report/opt-in", {"ticked": ticks})
    rooms_daemon.answer("/join/confirm", _status("requested"))
    got = await (await rooms_page.post(ROUTE, {**BODY, "optIn": ticks})).json()
    assert (got["ok"], got["join"]["stage"], got["reportWords"]) == (True, "requested", "")
    assert _writes(rooms_daemon) == ["/report/opt-in", "/join/confirm"]
    assert rooms_daemon.bodies("/report/opt-in") == [{"room": ROOM, "ticked": ticks}]
    assert rooms_daemon.bodies("/join/confirm")[0]["summary"] == HASH


@pytest.mark.parametrize("failure", ["refused", "lost"])
async def test_failed_ticks_sign_nothing(rooms_page, rooms_daemon, failure):
    rooms_daemon.answer("/join/status", _status("summary"))
    rooms_daemon.answer("/join/confirm", _status("requested"))
    if failure == "refused":
        rooms_daemon.refuse("/report/opt-in", "no")
    else:
        rooms_daemon.drop("/report/opt-in")
    reply = await rooms_page.post(ROUTE, BODY)
    assert reply.status in (409, 502)
    assert rooms_daemon.bodies("/join/confirm") == []


async def test_a_daemon_without_reports_still_joins(rooms_page, rooms_daemon):
    rooms_daemon.answer("/join/status", _status("summary"))
    rooms_daemon.answer("/join/confirm", _status("requested"))
    got = await (await rooms_page.post(ROUTE, BODY)).json()
    assert got["reportWords"] == "Not available yet"


@pytest.mark.parametrize("stage", ["requested", "joined", "something_new", None, "no hash"])
async def test_a_stale_window_changes_nothing(rooms_page, rooms_daemon, stage):
    if stage is None:
        rooms_daemon.refuse("/join/status", "no")
    else:
        rooms_daemon.answer("/join/status", _status(stage))
    body = {**BODY, "summary": ""} if stage == "no hash" else BODY
    reply = await rooms_page.post(ROUTE, body)
    assert reply.status in (400, 409)
    assert _writes(rooms_daemon) == []
    assert (await rooms_page.console.services.rooms.ui.read()).email is None


async def test_two_confirms_at_once(rooms_page, rooms_daemon):
    stage = ["summary"]
    rooms_daemon.answer("/join/status", lambda body: _status(stage[-1]))
    rooms_daemon.answer("/report/opt-in", {})

    def confirmed(body):
        stage.append("requested")
        return _status("requested")

    rooms_daemon.answer("/join/confirm", confirmed)
    replies = await asyncio.gather(
        rooms_page.post(ROUTE, BODY), rooms_page.post(ROUTE, {**BODY, "optIn": []})
    )
    assert sorted(reply.status for reply in replies) == [200, 409]
    assert len(rooms_daemon.bodies("/report/opt-in")) == 1
