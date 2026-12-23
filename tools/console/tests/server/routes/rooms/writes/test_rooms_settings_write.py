"""Rooms-wide settings: relays go to the CLI as an argument list, and only when well formed."""

import pytest

from signal_console.server.routes.rooms.writes import settings
from signal_console.server.tool_pages.frame.tool_cli import CliResult

ROUTE = "/api/rooms/settings"
URL = "https://relay.example/a?x=1&y=2"


@pytest.fixture
def cli(monkeypatch):
    """The rooms CLI: `runs` holds each argv, `result` is what it answers."""

    class Cli:
        runs: list = []
        result = CliResult(0, "", "")

    async def run(argv):
        Cli.runs.append(argv)
        return Cli.result

    monkeypatch.setattr(settings, "run_tool_cli", run)
    return Cli


async def test_relays_and_switches_are_saved(rooms_page, rooms_daemon, cli):
    rooms_daemon.answer("/presence/settings", {"typing": False, "receipts": True})
    status = {"fingerprint": "f", "node_id": "n", "relays": {"mode": "custom", "urls": [URL]}}
    rooms_daemon.answer("/status", status)
    body = {"relays": {"mode": "custom", "urls": [URL]}, "sendTyping": False}
    got = await (await rooms_page.post(ROUTE, body)).json()
    assert (got["ok"], got["settings"]["sendTyping"]) == (True, False)
    assert cli.runs[0][-5:] == ["set", "--mode", "custom", "--url", URL]
    assert rooms_daemon.bodies("/presence/settings")[0] == {"typing": False}


@pytest.mark.parametrize(
    ("said", "code", "published"),
    [
        ("relay url needs a host and no user name or password.", "refused", 0),
        # It saves first, then reloads: any other failure may have saved.
        ("can't reload from C:\\secret\\relays.json", "daemon_error", 1),
    ],
)
async def test_only_the_clis_own_check_is_a_refusal(
    rooms_page, rooms_daemon, cli, said, code, published
):
    cli.result = CliResult(1, "", said)
    got = await (await rooms_page.post(ROUTE, {"relays": {"mode": "public", "urls": []}})).json()
    assert (got["code"], "secret" in got["error"]) == (code, False)
    assert len(rooms_page.events()) == published


async def test_saved_relays_are_told_when_the_switches_fail(rooms_page, rooms_daemon, cli):
    rooms_daemon.refuse("/presence/settings", "no")
    body = {"relays": {"mode": "public", "urls": []}, "sendTyping": False}
    got = await (await rooms_page.post(ROUTE, body)).json()
    assert got["code"] == "conflict"
    assert got["error"].startswith("The relays were saved.")
    assert len(rooms_page.events()) == 1


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"relays": {"mode": "custom", "urls": []}},
        {"relays": {"mode": "custom", "urls": ["--mode"]}},
        {"relays": {"mode": "custom", "urls": ["http://x"]}},
        {"relays": {"mode": "public", "urls": []}, "sendTyping": 1},
    ],
)
async def test_bad_settings_run_nothing(rooms_page, rooms_daemon, cli, body):
    cli.runs.clear()
    assert (await rooms_page.post(ROUTE, body)).status == 400
    assert (cli.runs, rooms_daemon.calls) == ([], [])
