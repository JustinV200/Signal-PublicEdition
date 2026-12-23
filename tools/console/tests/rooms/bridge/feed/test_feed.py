"""The event feed: the cursor, activity rows and notices, and what else they make re-read."""

import pytest
from fakes.rooms_bridge import WALL, deliver, feed_event, serve_feed
from fakes.rooms_samples import OWN_KEY, ROOM, SAM_KEY, sync_status

from signal_console.rooms import error_for
from signal_console.rooms.errors import daemon_down, with_code


async def test_the_first_run_is_silent_and_a_restart_goes_on_from_the_file(harness) -> None:
    serve_feed(harness, feed_event("join_request"))
    harness.viewers = False
    await harness.at(0)
    assert (harness.events, harness.rows) == ([], [])

    harness.bridge = harness.new_bridge()
    harness.forget()
    await harness.at(1)

    assert harness.client.calls == [("/events/list", {"since": "1.1", "limit": 200})]
    assert harness.rows == [("asked", "Sam asked to join Website project")]


async def test_a_short_page_with_more_is_followed_and_a_reset_reloads_the_list(harness) -> None:
    # The daemon ends a page early to keep the reply small: only `more` says whether to go on.
    pages = {
        "1.1": {"events": [feed_event("join_request")], "cursor": "1.2", "more": True},
        "1.2": {"events": [], "cursor": "1.3", "more": False},
        "1.3": {
            "events": [feed_event("join_request")],
            "cursor": "2.9",
            "more": True,
            "reset": True,
        },
    }
    harness.client.answers["/events/list"] = lambda body: pages.get(
        body.get("since"), {"events": [], "cursor": "1.1"}
    )
    harness.viewers = False
    await harness.at(0)

    await harness.at(30)
    assert [body["since"] for _, body in harness.client.calls[1:]] == ["1.1", "1.2"]

    harness.forget()
    await harness.at(60)
    assert harness.said("room.changed") == [{"room": None, "parts": ["list"]}]
    assert harness.said("room.notice") == []
    assert harness.rows == []


@pytest.mark.parametrize(
    ("words", "code", "last_call"),
    [
        ("that isn't an event cursor", None, {"limit": 1}),
        ("that isn't an event cursor", "bad_request", {"limit": 1}),  # a daemon that sends codes
        ("events isn't running", None, {"since": "3.1", "limit": 200}),  # still starting
        ("events isn't running", "bad_request", {"since": "3.1", "limit": 200}),
    ],
)
async def test_only_a_bad_cursor_starts_the_feed_over(harness, words, code, last_call) -> None:
    def feed(body):
        if "since" in body:
            return with_code(error_for("/events/list", 400, words), code)
        return {"events": [feed_event("join_request")], "cursor": "3.1"}

    harness.client.answers["/events/list"] = feed
    harness.viewers = False
    for second in (0, 30, 60):
        await harness.at(second)

    assert (harness.events, harness.rows) == ([], [])
    assert harness.client.calls[-1] == ("/events/list", last_call)


@pytest.mark.parametrize(
    ("event", "notices", "rows"),
    [
        pytest.param(feed_event("join_request"), 1, 1, id="old-ts-still-notified"),
        pytest.param(feed_event("join_request", seen_at=int(WALL) - 100), 0, 1, id="seen-long-ago"),
        pytest.param(
            feed_event("message", data={"text": "x\ny" * 200, "truncated": True}),
            {"morePaths": False, "withMain": None},
            0,
            id="message",
        ),
        pytest.param(
            feed_event("message", data={"text": "", "withdrawn": True}),
            0,
            0,
            id="withdrawn-message",
        ),
        pytest.param(
            feed_event("file_shared", data={"path": "", "withdrawn": True}),
            0,
            0,
            id="withdrawn-file",
        ),
        pytest.param(
            feed_event("file_shared", who=OWN_KEY, data={"path": "shared/a", "agent": "main"}),
            0,
            1,
            id="our-own-share",
        ),
        pytest.param(feed_event("join_request", room="nope"), 0, 0, id="bad-event"),
        pytest.param(
            feed_event("conflict", who=None, who_name=None, data={"with_main": True}),
            {"morePaths": False, "withMain": True},
            "! conflict: you and main on ",
            id="conflict-with-main",
        ),
        pytest.param(
            feed_event("conflict", data={"with_main": False}),
            {"morePaths": False, "withMain": False},
            "! conflict: you and Sam on ",
            id="conflict-with-a-member",
        ),
        pytest.param(
            feed_event("conflict", who=None, who_name=None, data={"with_main": False}),
            1,
            "! conflict: you and someone who can't be looked up any more on ",
            id="conflict-with-someone-gone",
        ),
        pytest.param(
            feed_event("conflict", who=None, who_name=None, data={"with_main": "no"}),
            {"morePaths": False, "withMain": None, "isMe": False},
            "! conflict: you and main on ",
            id="conflict-odd-flag",
        ),
        pytest.param(
            feed_event("overlap", data={"shared": ["a", "b"], "truncated": True}),
            {"morePaths": True, "withMain": None},
            "! overlap: you and Sam on a, b and more",
            id="daemon-cut-the-paths",
        ),
        pytest.param(
            feed_event("conflict", data={"shared": list("abcdef"), "with_main": True}),
            {"morePaths": True, "withMain": True},
            "! conflict: you and main on a, b, c, d, e and more",
            id="we-cut-the-paths",
        ),
        pytest.param(
            # As the daemon blanks it once the room is no longer ours.
            feed_event("join_request", data={"request": "r", "name": "", "withdrawn": True}),
            0,
            0,
            id="blanked-join-request",
        ),
        pytest.param(
            feed_event("kick", data={"is_me": True, "by": SAM_KEY}),
            {"isMe": True},
            "you were kicked from Website project",
            id="our-own-removal",
        ),
    ],
)
async def test_what_an_event_gives(harness, event, notices, rows) -> None:
    await deliver(harness, event)

    if isinstance(notices, dict):  # one notice, with these flags
        [notice] = harness.said("room.notice")
        assert {name: notice[name] for name in notices} == notices
    else:
        assert len(harness.said("room.notice")) == notices
    if isinstance(rows, str):  # the one row's words
        assert [text for _, text in harness.rows] == [rows]
    else:
        assert len(harness.rows) == rows
    for notice in harness.said("room.notice"):
        assert len(notice["text"]) <= 80
        assert "\n" not in notice["text"]
    if event["data"].get("withdrawn"):
        assert "/admin/view" not in harness.paths()  # nothing to ask about a blanked share
        assert harness.said("room.changed") == [{"room": ROOM, "parts": ["list", "thread"]}]


async def test_a_notice_carries_the_key_the_thread_and_a_joiners_own_name(harness) -> None:
    message = feed_event("message", data={"text": "hi", "thread": "agent"})
    joiner = feed_event("join_request", who_name=None, data={"name": "Priya\nN", "thread": "x"})
    message["who_key"] = joiner["who_key"] = "K7Q4-MZ2A"
    serve_feed(harness)
    harness.viewers = False
    await harness.at(0)
    harness.client.answers["/events/list"] = {"events": [message, joiner], "cursor": "1.3"}

    await harness.at(30)

    said, asked = harness.said("room.notice")
    assert (said["who"], said["whoKey"], said["thread"]) == ("Sam", "K7Q4 MZ2A", "agent")
    assert (asked["who"], asked["whoKey"], asked["thread"]) == ("Priya N", "K7Q4 MZ2A", None)


async def test_a_later_page_failing_keeps_the_earlier_notices(harness) -> None:
    def feed(body):
        if body.get("since") == "1.2":
            return daemon_down()
        if "since" not in body:
            return {"events": [], "cursor": "1.1"}
        return {"events": [feed_event("join_request")], "cursor": "1.2", "more": True}

    harness.client.answers["/events/list"] = feed
    harness.viewers = False
    await harness.at(0)
    await harness.at(30)

    assert [notice["kind"] for notice in harness.said("room.notice")] == ["join_request"]


async def test_a_page_that_fails_to_be_handled_is_read_again(harness) -> None:
    serve_feed(harness, feed_event("join_request"))
    harness.viewers = False
    await harness.at(0)
    harness.fails_to_record = True
    with pytest.raises(RuntimeError):
        await harness.at(30)

    harness.fails_to_record = False
    await harness.at(60)

    assert harness.rows == [("asked", "Sam asked to join Website project")]


async def test_a_kick_reads_the_unread_counts_again_in_the_same_tick(harness) -> None:
    serve_feed(harness)
    counts = {"chat": 3, "agent": 0, "mentions": 0, "events": 0}
    harness.client.answers.update(
        {"/sync/status": sync_status(), "/events/unread": {"rooms": {ROOM: counts}}}
    )
    harness.viewers = False
    await harness.at(0)  # the feed's baseline
    harness.viewers = True
    await harness.at(1)  # the overview's, so its next turn is at 3
    harness.forget()
    harness.client.answers["/events/list"] = {"events": [feed_event("kick")], "cursor": "1.3"}
    harness.client.answers["/events/unread"] = {"rooms": {}}

    await harness.at(2)

    assert harness.said("room.unread") == [
        {"room": ROOM, "unread": {"chat": 0, "agent": 0, "mentions": 0, "events": 0}}
    ]


@pytest.mark.parametrize(
    ("changes", "parts"),
    [
        ({"head": "bb" * 32}, ["list", "head", "members", "codes", "agent", "settings"]),
        ({"items": 6}, ["files", "skills"]),
        ({"own_mode": "secure", "items": 6}, "both"),
        (None, "gone"),
    ],
)
async def test_a_changed_sync_row_says_what_to_read_again(harness, changes, parts) -> None:
    serve_feed(harness)
    harness.client.answers.update({"/sync/status": sync_status(), "/events/unread": {"rooms": {}}})
    await harness.at(0)
    assert harness.events == []
    harness.client.answers["/sync/status"] = (
        {"rooms": []} if changes is None else sync_status(**changes)
    )

    await harness.at(2)

    expected = {
        "both": {
            "room": ROOM,
            "parts": ["list", "head", "members", "codes", "files", "agent", "skills", "settings"],
        },
        "gone": {"room": None, "parts": ["list"]},
    }
    wanted = expected[parts] if isinstance(parts, str) else {"room": ROOM, "parts": parts}
    assert harness.said("room.changed") == [wanted]
