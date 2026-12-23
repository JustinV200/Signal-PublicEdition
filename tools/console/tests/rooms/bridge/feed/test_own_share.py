"""The "is this share my own" read: it never holds a page, and a failed one waits a minute."""

import pytest
from fakes.rooms_bridge import feed_event, serve_feed
from fakes.rooms_samples import admin_view

from signal_console.rooms.errors import daemon_down, daemon_error, daemon_timeout


@pytest.mark.parametrize("failure", [daemon_timeout(), daemon_error()], ids=["hung", "broken"])
async def test_the_own_share_read_never_holds_a_page_and_runs_once(harness, failure) -> None:
    shares = [feed_event("file_shared", data={"path": "a"}) for _ in range(5)]
    serve_feed(harness, *shares, feed_event("kick"))
    harness.client.answers["/admin/view"] = failure
    harness.viewers = False
    await harness.at(0)
    await harness.at(30)

    assert harness.paths().count("/admin/view") == 1
    assert len(harness.said("room.notice")) == 6
    assert harness.rows[-1][0] == "kicked"


async def test_a_failed_own_share_read_is_not_repeated_for_a_minute(harness) -> None:
    share = feed_event("file_shared", data={"path": "a"})
    harness.client.answers.update(
        {
            "/events/list": lambda body: (
                {"events": [share], "cursor": f"1.{harness.now}"}
                if "since" in body
                else {"events": [], "cursor": "1.1"}
            ),
            "/admin/view": daemon_timeout(),
        }
    )
    harness.viewers = False
    for second in (0, 30, 60):
        await harness.at(second)
    assert harness.paths().count("/admin/view") == 1

    await harness.at(90)

    assert harness.paths().count("/admin/view") == 2


async def test_a_daemon_down_at_the_own_share_read_leaves_the_page_for_later(harness) -> None:
    serve_feed(harness, feed_event("file_shared", data={"path": "a", "agent": "main"}))
    harness.client.answers["/admin/view"] = daemon_down()
    harness.viewers = False
    await harness.at(0)
    await harness.at(30)
    assert (harness.rows, harness.said("room.notice")) == ([], [])

    harness.client.answers["/admin/view"] = admin_view()
    await harness.at(60)

    assert len(harness.rows) == len(harness.said("room.notice")) == 1
