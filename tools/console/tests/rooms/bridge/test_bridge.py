"""What the bridge asks and when, and what a watched room says."""

import asyncio

import pytest
from fakes.rooms_bridge import feed_event
from fakes.rooms_samples import (
    ASK,
    JO_KEY,
    ROOM,
    SAM_KEY,
    TS,
    chat_list,
    message,
    presence_view,
    sync_status,
)

from signal_console.rooms import no_room
from signal_console.rooms.bridge.feed.event import read_event
from signal_console.rooms.errors import daemon_down, daemon_timeout

OTHER = "7" * 64
FEED = {"events": [], "cursor": "1.1", "more": False, "reset": False}


def _quiet(harness) -> None:
    harness.client.answers.update(
        {
            "/events/list": FEED,
            "/sync/status": sync_status(),
            "/events/unread": {"rooms": {}},
            "/presence/view": presence_view(typing={"keys": []}, seen={"chat": [], "agent": []}),
            "/chat/list": chat_list,
            "/agent/status": {"asks": []},
        }
    )


async def test_with_no_page_only_the_feed_is_asked_every_30_seconds(harness) -> None:
    _quiet(harness)
    harness.viewers = False
    harness.watch()

    for second in range(61):
        await harness.at(second)

    assert harness.paths() == ["/events/list"] * 3
    assert harness.events == []


async def test_a_watched_room_speaks_once_then_only_when_something_changes(harness) -> None:
    _quiet(harness)
    await harness.at(0)
    assert "/presence/view" not in harness.paths()

    harness.watch()
    await harness.at(2)

    assert [name for name, _ in harness.events] == [
        "room.presence",
        "room.changed",
        "room.changed",
        "room.working",
    ]
    assert [data["parts"] for data in harness.said("room.changed")] == [["thread"], ["agent"]]

    harness.forget()
    beat = presence_view(typing={"keys": []}, seen={"chat": [], "agent": []})
    for member in beat["members"]:
        if member["online"] and member["last_seen"]:
            member["last_seen"] += 5  # a heartbeat
    harness.client.answers["/presence/view"] = beat
    await harness.at(3)
    assert harness.events == []

    harness.client.answers["/presence/view"] = presence_view()
    harness.client.answers["/agent/status"] = {
        "asks": [{"ask": ASK, "asker": SAM_KEY, "runner": SAM_KEY, "since": TS, "state": "working"}]
    }
    later = [*chat_list({}).get("messages"), message("d1" * 32, JO_KEY, "New.")]
    harness.client.answers["/chat/list"] = lambda body: (
        {"messages": later, "next": None} if body["thread"] == "chat" else chat_list(body)
    )
    await harness.at(4)

    assert [name for name, _ in harness.events] == [
        "room.typing",
        "room.receipt",
        "room.chat",
        "room.working",
    ]
    [line] = harness.said("room.chat")
    assert (line["room"], line["message"]["text"]) == (ROOM, "New.")
    assert line["message"]["authorName"] != "someone"


async def test_a_first_empty_working_answer_is_said_once(harness) -> None:
    _quiet(harness)
    harness.watch()

    await harness.at(0)
    await harness.at(2)

    assert harness.said("room.working") == [{"room": ROOM, "asks": []}]
    assert harness.said("room.typing") == harness.said("room.receipt") == []


@pytest.mark.parametrize("how", ["lease-ran-out", "no-room"])
async def test_a_room_without_a_lease_is_not_asked(harness, how) -> None:
    _quiet(harness)
    harness.watch()
    await harness.at(0)
    if how == "no-room":
        harness.client.answers["/presence/view"] = no_room()
        await harness.at(1)
    harness.forget()

    await harness.at(46 if how == "lease-ran-out" else 2)

    assert "/presence/view" not in harness.paths()
    assert harness.service.leases.active() == ()


async def test_a_slow_room_rests_while_another_still_gets_its_message(harness) -> None:
    _quiet(harness)
    lines = chat_list({})["messages"]

    def chat(body):
        return (
            daemon_timeout() if body["room"] == OTHER else {"messages": list(lines), "next": None}
        )

    harness.client.answers["/chat/list"] = chat
    harness.watch()
    harness.service.leases.renew(OTHER)
    await harness.at(0)
    harness.forget()
    lines.append(message("d2" * 32, SAM_KEY, "Still here."))

    await harness.at(1)

    assert [event["room"] for event in harness.said("room.chat")] == [ROOM]
    assert OTHER not in [body.get("room") for _, body in harness.client.calls]  # resting

    await harness.at(11)
    assert OTHER in [body.get("room") for _, body in harness.client.calls]


async def test_a_dead_daemon_is_retried_more_slowly_and_nothing_is_lost(harness) -> None:
    _quiet(harness)
    harness.viewers = False
    await harness.at(0)  # up, and the cursor saved
    event = {
        "room": ROOM,
        "kind": "join_request",
        "who_name": "Ana",
        "room_name": "Website project",
    }

    def feed(body):
        assert body["since"] == "1.1"
        return {**FEED, "events": [event], "cursor": "1.2"}

    harness.client.answers["/events/list"] = daemon_down()
    harness.forget()
    tried = []
    for second in range(30, 105):
        if second == 80:
            harness.client.answers["/events/list"] = feed
        before = len(harness.client.calls)
        await harness.at(second)
        if len(harness.client.calls) > before:
            tried.append(second)

    assert tried[:6] == [30, 32, 36, 44, 74, 104]
    assert harness.said("room.changed") == [
        {"room": None, "parts": ["list"]},  # down
        {"room": ROOM, "parts": ["head", "members"]},  # what it missed
        {"room": None, "parts": ["list"]},  # back
    ]
    assert harness.rows == [("asked", "Ana asked to join Website project")]


async def test_a_daemon_down_from_the_start_publishes_nothing(harness) -> None:
    harness.client.answers = {path: daemon_down() for path in ("/events/list", "/sync/status")}

    await harness.at(0)
    await harness.at(2)

    assert harness.events == []


async def test_run_logs_a_failed_tick_without_its_words_and_goes_on(
    harness, monkeypatch, caplog
) -> None:
    ticks = []

    async def tick() -> None:
        ticks.append(1)
        if len(ticks) == 1:
            raise KeyError("a member's text")

    async def sleep(_seconds: float) -> None:
        if len(ticks) == 2:
            raise asyncio.CancelledError

    monkeypatch.setattr(harness.bridge, "tick", tick)
    monkeypatch.setattr(asyncio, "sleep", sleep)

    with pytest.raises(asyncio.CancelledError):
        await harness.bridge.run()

    assert len(ticks) == 2
    assert "KeyError" in caplog.text
    assert "a member's text" not in caplog.text


@pytest.mark.parametrize(
    "reply",
    [{"asks": [{"ask": ASK, "asker": SAM_KEY, "runner": SAM_KEY, "state": "new"}]}, {}],
)
async def test_an_ask_we_cant_read_is_never_said_as_nobody_working(harness, reply) -> None:
    _quiet(harness)
    harness.client.answers["/agent/status"] = reply
    harness.watch()

    await harness.at(0)
    await harness.at(2)

    assert harness.said("room.working") == []
    assert [e["parts"] for e in harness.said("room.changed")].count(["agent"]) == 1

    harness.forget()
    harness.client.answers["/agent/status"] = {"asks": []}
    await harness.at(4)

    assert harness.said("room.changed") == [{"room": ROOM, "parts": ["agent"]}]
    assert harness.said("room.working") == [{"room": ROOM, "asks": []}]


async def test_a_change_to_what_the_agent_panel_shows_has_it_read_again(harness) -> None:
    """Someone else's new payer showed until the panel was opened afresh."""
    _quiet(harness)
    status = {"asks": [], "payer": {"runs_on": "member"}, "thread_pct": 10, "rev": 1}
    harness.client.answers["/agent/status"] = status
    harness.watch()
    await harness.at(0)
    harness.forget()

    harness.client.answers["/agent/status"] = {**status, "rev": 2}  # nothing drawn
    await harness.at(2)
    assert harness.events == []

    harness.client.answers["/agent/status"] = {**status, "payer": {"runs_on": "asker"}}
    await harness.at(4)
    assert harness.said("room.changed") == [{"room": ROOM, "parts": ["agent"]}]

    # A value that never settles is said once per status poll, no more.
    harness.forget()
    for second in range(5, 13):
        harness.client.answers["/agent/status"] = {**status, "thread_pct": second}
        await harness.at(second)
    assert len(harness.said("room.changed")) == 4

    # A signed setting moves the room's head, which every page hears, watched or not.
    harness.forget()
    harness.client.answers["/sync/status"] = sync_status(head="f" * 64)
    await harness.at(14)
    assert any("agent" in data["parts"] for data in harness.said("room.changed"))


async def test_a_new_message_we_cant_show_has_the_thread_read_again(harness) -> None:
    _quiet(harness)
    harness.watch()
    await harness.at(0)
    harness.forget()
    odd = {**message("d1" * 32, JO_KEY, "New."), "author": "not a key"}
    later = [*chat_list({}).get("messages"), odd]
    harness.client.answers["/chat/list"] = lambda body: (
        {"messages": later, "next": None} if body["thread"] == "chat" else chat_list(body)
    )

    await harness.at(2)

    assert harness.said("room.changed") == [{"room": ROOM, "parts": ["thread"]}]


async def test_a_message_without_a_hash_has_the_thread_read_again_once(harness) -> None:
    _quiet(harness)
    harness.watch()
    await harness.at(0)
    harness.forget()
    later = [*chat_list({}).get("messages"), {"text": "no hash"}]
    harness.client.answers["/chat/list"] = lambda body: (
        {"messages": later, "next": None} if body["thread"] == "chat" else chat_list(body)
    )

    await harness.at(2)
    await harness.at(3)

    assert harness.said("room.changed") == [{"room": ROOM, "parts": ["thread"]}]


async def test_an_unread_count_we_cant_read_isnt_said_as_none(harness) -> None:
    _quiet(harness)
    counts = {"chat": 3, "agent": 0, "mentions": 0, "events": 0}
    harness.client.answers["/events/unread"] = {"rooms": {ROOM: counts}}
    await harness.at(0)
    harness.client.answers["/events/unread"] = {"rooms": {ROOM: counts, OTHER: counts}}
    await harness.at(2)
    harness.forget()
    bad = {ROOM: {**counts, "chat": "3"}, OTHER: {**counts, "chat": 4}}
    harness.client.answers["/events/unread"] = {"rooms": bad}

    await harness.at(4)
    await harness.at(6)

    assert [data["room"] for data in harness.said("room.unread")] == [OTHER]
    assert harness.said("room.changed").count({"room": None, "parts": ["list"]}) == 1


async def test_an_accepted_direct_message_publishes_the_list_and_its_head(harness) -> None:
    _quiet(harness)
    row = {"room": OTHER, "state": "waiting"}
    harness.client.answers["/dm/list"] = {"dms": [row], "requests": []}
    await harness.at(0)
    assert harness.said("room.changed") == []

    harness.client.answers["/dm/list"] = {"dms": [{**row, "state": "open"}], "requests": []}
    await harness.at(2)
    assert harness.said("room.changed") == [
        {"room": None, "parts": ["list"]},
        {"room": OTHER, "parts": ["head", "files"]},
    ]


async def test_a_hanging_direct_message_list_leaves_live_chat_going(harness) -> None:
    _quiet(harness)
    lines = list(chat_list({})["messages"])  # a copy: other tests add to the shared one
    harness.client.answers["/chat/list"] = lambda _: {"messages": list(lines), "next": None}
    harness.client.answers["/dm/list"] = daemon_timeout()
    harness.watch()
    await harness.at(0)
    lines.append(message("d9" * 32, SAM_KEY, "Still here."))
    await harness.at(2)
    assert [event["room"] for event in harness.said("room.chat")] == [ROOM]


@pytest.mark.parametrize(("shared", "has_more"), [(["a.py", "b.py"], False), (["a.py", 7], True)])
def test_a_path_we_cant_read_still_counts_as_more(shared, has_more) -> None:
    event = read_event(feed_event("overlap", data={"shared": shared}))
    assert event.has_more_paths is has_more
