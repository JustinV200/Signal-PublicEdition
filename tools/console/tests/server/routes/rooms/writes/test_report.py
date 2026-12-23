"""The join report's ticks: one part at a time, and no typed path reaches the network."""

import asyncio
import sys
from pathlib import Path

import pytest

ROOM = "ab" * 32
ROUTE = f"/api/rooms/{ROOM}/report"


def _ticks(daemon, start: list[str]) -> list[str]:
    """A daemon that keeps the ticks it is given."""
    ticked = list(start)
    opt_in = {"files": [], "information": None, "scripts": []}

    def save(body):
        ticked[:] = body["ticked"]
        return {**opt_in, "ticked": list(ticked)}

    daemon.answer(
        "/report/mine",
        lambda body: {"report": None, "opt_in": {**opt_in, "ticked": list(ticked)}},
    )
    daemon.answer("/report/opt-in", save)
    return ticked


async def test_two_changes_at_once_both_hold(rooms_page, rooms_daemon):
    ticked = _ticks(rooms_daemon, ["files", "information"])
    await asyncio.gather(
        rooms_page.post(ROUTE, {"part": "files", "on": False, "files": ["C:\\not sent"]}),
        rooms_page.post(ROUTE, {"part": "scripts", "on": True, "scripts": []}),
    )
    assert ticked == ["information", "scripts"]
    # Turning a part off sends no content.
    assert all("files" not in body for body in rooms_daemon.bodies("/report/opt-in"))


async def test_nothing_reads_nothing_and_content_is_unaltered(rooms_page, rooms_daemon, tmp_path):
    ticked = _ticks(rooms_daemon, ["files"])
    rooms_daemon.refuse("/report/mine", "down for now")
    got = await (await rooms_page.post(ROUTE, {"nothing": True})).json()
    assert (got["ok"], got["optIn"]["ticked"], ticked) == (True, [], [])

    _ticks(rooms_daemon, [])
    mine = tmp_path / "my  file.txt"
    mine.write_text("x")
    body = {"part": "files", "on": True, "files": [str(mine)]}
    assert (await rooms_page.post(ROUTE, body)).status == 200
    assert rooms_daemon.bodies("/report/opt-in")[-1]["files"] == [str(mine)]


async def test_a_script_always_goes_with_an_about(rooms_page, rooms_daemon):
    _ticks(rooms_daemon, [])
    scripts = [{"name": "a"}, {"name": "b", "about": ""}, {"name": "c", "about": "x"}]
    await rooms_page.post(ROUTE, {"part": "scripts", "on": True, "scripts": scripts})
    sent = rooms_daemon.bodies("/report/opt-in")[-1]["scripts"]
    assert [row["about"] for row in sent] == [None, None, "x"]


# (the line, whether it is refused without touching the disk)
BAD_PATHS = [
    ("\\\\host\\share\\x", True),
    ("//host/x", True),
    ("\\\\?\\C:\\x", True),
    ("\\\\.\\pipe\\x", True),
    ("x.txt", True),
    ("C:x", True),
    ("", True),
]
# A full path is this system's kind only.
BAD_PATHS += (
    [
        ("/x", True),
        ("C:\\a\0b", True),
        ("C:\\", False),
        ("C:\\no such file anywhere.secret", False),
    ]
    if sys.platform == "win32"
    else [
        ("C:\\x", True),
        ("/a\0b", True),
        ("/", False),
        ("/no such file anywhere.secret", False),
    ]
)


@pytest.mark.parametrize(("line", "is_untouched"), BAD_PATHS)
async def test_a_bad_path_names_its_line_only(
    rooms_page, rooms_daemon, monkeypatch, caplog, line, is_untouched
):
    if is_untouched:
        monkeypatch.setattr(Path, "is_file", lambda self: pytest.fail("the disk was touched"))
    reply = await rooms_page.post(ROUTE, {"part": "files", "on": True, "files": [line]})
    got = await reply.json()
    assert (reply.status, got["error"]) == (400, "Line 1: that isn't a file on this PC.")
    assert "secret" not in caplog.text
    assert rooms_daemon.calls == []


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"part": "files", "on": True, "information": "x"},
        {"nothing": True, "part": "files"},
        {"part": "files", "on": True, "files": ["C:\\x"] * 65},
    ],
)
async def test_a_mixed_up_report_is_refused(rooms_page, rooms_daemon, body):
    assert (await rooms_page.post(ROUTE, body)).status == 400
    assert rooms_daemon.calls == []
