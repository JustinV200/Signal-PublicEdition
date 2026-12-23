"""The desktop door: what its stream shows, that the key gates it, and which mail it reports."""

import asyncio
import json

import pytest

from signal_console.paths import DESKTOP_KEY_HEADER
from signal_console.server.remote.handlers import remote_event
from signal_console.server.routes.desktop import events
from signal_console.server.tool_pages.comms import _new_mail, _shell_calendar
from signal_console.server.tool_pages.comms._shared import cli


async def _next_event(response) -> tuple[str, dict]:
    name = ""
    while line := (await asyncio.wait_for(response.content.readline(), 2)).decode():
        if line.startswith("event: "):
            name = line.removeprefix("event: ").strip()
        elif line.startswith("data: "):
            return name, json.loads(line.removeprefix("data: "))
    raise EOFError


async def test_no_key_file_refuses_every_key(console):
    for supplied in ("", "None", "anything"):
        reply = await console.client.get(
            "/api/desktop/events", headers={DESKTOP_KEY_HEADER: supplied}
        )
        assert reply.status == 403


async def test_stream_counts_as_a_viewer_and_ends_with_its_key(console, monkeypatch):
    monkeypatch.setattr(events, "KEY_CHECK_S", 0.01)
    services = console.services
    services.desktop_key.enable()
    headers = {DESKTOP_KEY_HEADER: services.desktop_key.path.read_text()}
    async with console.client.get("/api/desktop/events", headers=headers) as shell:
        assert await _next_event(shell) == ("state", {"away": None, "version": events.DOOR_VERSION})
        assert services.events.listener_count == 1  # so Signal's own dialogs stay closed
        services.events.publish("room.chat", {"id": "r", "text": "not for the shell"})
        services.events.publish("approval", {"id": "a-1", "at": "2026-01-01T00:00:00.000+00:00"})
        name, data = await _next_event(shell)
        assert (name, data["expiresAt"]) == ("approval", "2026-01-01T00:02:00.000+00:00")

        services.desktop_key.disable()
        for _ in range(200):
            if services.events.listener_count == 0:
                break
            await asyncio.sleep(0.01)
    assert services.events.listener_count == 0


async def test_show_turns_the_open_pages_to_an_agent_but_no_phone(console):
    console.services.desktop_key.enable()
    headers = {DESKTOP_KEY_HEADER: console.services.desktop_key.path.read_text()}
    pages = console.services.events.subscribe()
    for body, status in (({"agent": "s-1"}, 202), ({}, 202), ({"agent": "../x"}, 400)):
        reply = await console.client.post("/api/desktop/show", headers=headers, json=body)
        assert reply.status == status
    sent = [pages.get_nowait() for _ in range(pages.qsize())]
    assert [(name, data["agent"]) for name, data in sent] == [("show", "s-1"), ("show", None)]
    assert remote_event(*sent[0]) is None


def test_tree_shows_no_error_text_or_model():
    node = {"id": "m1", "role": "manager", "name": "docs", "state": "error", "error": "C:/secret"}
    shown = events.desktop_event("tree", {"tree": {"main": None, "managers": [node]}})
    assert shown is not None
    assert shown["agents"][0]["error"] is True
    assert "secret" not in json.dumps(shown)
    assert shown["agents"][0]["isPrivate"] is False
    private = {"main": None, "managers": [node | {"is_private": True}]}
    assert events.desktop_event("tree", {"tree": private})["agents"][0]["isPrivate"] is True


@pytest.mark.parametrize(
    ("extra", "name_is_room_text", "has_room_text"),
    [
        ({"name_is_room_text": True, "room_mark": {"cause": "room_text"}}, True, True),
        ({}, True, True),  # an older daemon sends neither key: marked, not trusted
        ({"name_is_room_text": False, "room_mark": None}, False, False),
        ({"name_is_room_text": False, "room_mark": {"cause": "unknown_history"}}, False, False),
    ],
)
def test_tree_marks_agents_that_may_hold_room_text(extra, name_is_room_text, has_room_text):
    node = {"id": "m1", "role": "manager", "name": "docs", "state": "idle"} | extra
    shown = events.desktop_event("tree", {"tree": {"main": None, "managers": [node]}})
    agent = shown["agents"][0]
    assert (agent["nameIsRoomText"], agent["hasRoomText"]) == (name_is_room_text, has_room_text)


@pytest.mark.parametrize(
    ("sender", "expected"),
    [
        ("Ana <ana@friends.example>", True),
        ("Boss <p@mail.work.example>", True),  # a subdomain of a chosen @domain
        ("Bob <bob@notschool.example>", False),
        ("Doe, John <john@friends.example>", False),  # unquoted comma: parseaddr gives up
        ("Ana, B <ana@friends.example>", True),
        ("Shop, Inc <deals@shop.example>", None),  # skipped
    ],
)
async def test_new_mail_follows_the_triage_lists(monkeypatch, tmp_path, sender, expected):
    triage = tmp_path / "mail-digest.toml"
    triage.write_text(
        '[triage]\nalways_senders = ["ana@friends.example", "@work.example"]\n'
        'skip_senders = ["@shop.example"]\n'
    )
    wrapped = f"<untrusted_email_content>{sender}</untrusted_email_content>"

    async def run(project, command, *args):
        found = [{"id": "18f", "from": wrapped, "subject": "Hi", "date": "2026-01-01T09:00:00Z"}]
        rows = [{"alias": "me", "email": "me@example.com"}] if command == "accounts" else found
        return cli.CliResult(0, json.dumps(rows), "")

    monkeypatch.setattr(cli, "run", run)
    monkeypatch.setattr(_new_mail, "TRIAGE_FILE", triage)
    monkeypatch.setattr(_new_mail, "_cache", _new_mail.MinuteCache())
    messages = (await _new_mail.new_mail())["messages"]
    assert [message["isChosen"] for message in messages] == ([] if expected is None else [expected])
    if sender.startswith("Doe,"):
        assert messages[0]["from"] == "Doe, John"


async def test_calendar_shows_events_with_reminders_but_not_declined_ones(console, monkeypatch):
    row = {
        "id": "e1",
        "start": "2026-01-02T09:00:00-05:00",
        "end": None,
        "all_day": False,
        "title": "Dentist\u202e",
        "calendar": "Me",
        "calendar_id": "me@example.com",
        "invite": None,
        "reminders": [30],
    }
    agenda = {"events": [row, {**row, "invite": "declined"}], "skipped": ["Shared"]}
    results = [cli.CliResult(2, "", "calendar: error: Not signed in yet."), json.dumps(agenda)]

    async def run(project, *args):
        assert (project, args[0]) == ("calendar", "agenda")
        outcome = results.pop(0)
        return cli.CliResult(0, outcome, "") if isinstance(outcome, str) else outcome

    monkeypatch.setattr(cli, "run", run)
    console.services.desktop_key.enable()
    headers = {DESKTOP_KEY_HEADER: console.services.desktop_key.path.read_text()}

    monkeypatch.setattr(_shell_calendar, "_cache", _shell_calendar.MinuteCache())
    reply = await console.client.get("/api/desktop/calendar", headers=headers)
    assert reply.status == 502
    assert "Not signed in" in (await reply.json())["error"]

    monkeypatch.setattr(_shell_calendar, "_cache", _shell_calendar.MinuteCache())
    reply = await console.client.get("/api/desktop/calendar", headers=headers)
    kept = {k: row[k] for k in ("id", "start", "end", "calendar", "reminders")}
    event = {**kept, "allDay": False, "title": "Dentist"}
    assert await reply.json() == {"events": [event], "skipped": ["Shared"]}


async def test_throttled_mode_is_checked_and_passed_to_the_daemon(console):
    services = console.services
    services.desktop_key.enable()
    headers = {DESKTOP_KEY_HEADER: services.desktop_key.path.read_text()}
    view = {"on": True, "agents": 2, "working": 2, "waiting": 1}
    calls = []

    async def call(op, args=None):
        calls.append((op, args))
        return view

    services.daemon.call = call
    url = "/api/desktop/throttled-mode"
    odd = [{"agents": agents} for agents in (None, True, 0, 101, "2", 1.5)]
    for bad in ({}, {"on": 1}, {"on": None}, *odd):
        reply = await console.client.post(url, json=bad, headers=headers)
        assert reply.status == 400
    assert calls == []
    reply = await console.client.post(url, json={"on": True, "agents": 2}, headers=headers)
    assert await reply.json() == view
    assert (await console.client.get(url, headers=headers)).status == 200
    assert calls == [("throttled_mode", {"on": True, "agents": 2}), ("throttled_mode", {})]
    assert (await console.client.get(url)).status == 403
