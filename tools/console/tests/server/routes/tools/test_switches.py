"""GET and POST /api/tools/switches with a fake `setup` CLI and the fake daemon."""

import json
import sys
from pathlib import Path

import pytest

from signal_console.paths import REPO_ROOT
from signal_console.setup_snapshot import status_cache_for

FAKE_CLI = str(Path(__file__).parents[3] / "fakes" / "fake_setup_switches.py")

PATH = "/api/tools/switches"


def _health(tool: str, state: str = "active", *, active: bool = True) -> dict:
    return {"id": tool, "name": tool.title(), "state": state, "active": active}


@pytest.fixture
def switches(console, monkeypatch):
    """The console with its setup runner pointed at the switch fake; returns a `canned` setter."""
    monkeypatch.setattr(console.services.setup, "_prefix", [sys.executable, FAKE_CLI])
    folder = console.state_dir

    def canned(health, *, active=None, exit_code=0):
        (folder / "status.json").write_text(json.dumps(health))
        if active is not None:
            (folder / "active.json").write_text(json.dumps(active))
        (folder / "active-exit").write_text(str(exit_code))

    def calls(command="active"):
        path = folder / "calls.jsonl"
        lines = path.read_text().splitlines() if path.exists() else []
        return [json.loads(line) for line in lines if json.loads(line)[0] == command]

    return canned, calls


async def _post(console, body):
    return await console.client.post(PATH, json=body, headers=console.page_headers())


async def test_get_reports_active_needs_dependents_and_show_tab_defaults(console, switches):
    canned, _ = switches
    canned(
        [_health("vault"), _health("browser"), _health("mail", "not_set_up"), _health("console")],
    )

    rows = {
        r["id"]: r
        for r in (await (await console.client.get(PATH, headers=console.page_headers())).json())[
            "tools"
        ]
    }

    assert "console" not in rows  # no switches, no row
    assert rows["vault"]["dependents"] == ["browser"] and rows["browser"]["needs"] == ["vault"]
    assert rows["mail"]["setUp"] is False and rows["mail"]["showTab"] is True  # a default
    assert rows["browser"]["showTab"] is False and rows["vault"]["switches"] == [
        "active",
        "showTab",
    ]


async def test_show_tab_change_runs_no_setup_command(console, switches):
    canned, _ = switches
    canned([_health("browser")])
    await console.client.get(PATH, headers=console.page_headers())  # warms the cache
    (console.state_dir / "calls.jsonl").unlink(missing_ok=True)
    console.daemon.requests.clear()

    response = await _post(console, {"tool": "browser", "showTab": True})

    body = await response.json()
    assert response.status == 200 and body["rows"][0]["showTab"] is True
    assert not (console.state_dir / "calls.jsonl").exists()  # no setup call at all
    assert not console.daemon.requests


async def test_off_passes_dependents_flag_then_reloads_agents_for_this_repo(console, switches):
    canned, calls = switches
    canned(
        [_health("vault"), _health("browser")],
        active={"tool": "vault", "active": False, "switched": ["vault", "browser"], "messages": []},
    )

    await console.client.get(PATH, headers=console.page_headers())  # warm: both read as on
    (console.state_dir / "calls.jsonl").unlink(missing_ok=True)
    # What setup will report once the switch is done, for the background re-check to read.
    (console.state_dir / "status.json").write_text(
        json.dumps([_health("vault", active=False), _health("browser", active=False)])
    )

    response = await _post(console, {"tool": "vault", "active": False, "withDependents": True})

    body = await response.json()
    assert response.status == 200
    assert calls() == [["active", "vault", "off", "--json", "--with-dependents"]]
    assert ("reload_tools", {"repo": str(REPO_ROOT)}) in console.daemon.requests
    assert [(r["id"], r["active"]) for r in body["rows"]] == [("vault", False), ("browser", False)]
    await status_cache_for(console.services.setup).settled()
    seen = [json.loads(x) for x in (console.state_dir / "calls.jsonl").read_text().splitlines()]
    others = [c for c in seen if c[0] != "active"]
    assert all(c[0] == "autostart" or (c[0] == "status" and "--only" in c) for c in others)
    only = next(c for c in others if c[0] == "status")  # the targeted re-check of the switched
    assert "vault,browser" in only[only.index("--only") + 1]


@pytest.mark.parametrize("failure", ["old daemon", "daemon broke"])
async def test_reload_falls_back_for_an_old_daemon_and_never_fails_the_switch(
    console, switches, failure
):
    canned, _ = switches
    canned([_health("mail")], active={"switched": ["mail"], "messages": []})
    if failure == "old daemon":
        console.daemon.refuse_args["reload_tools"] = {"repo"}
    else:
        console.daemon.op_errors["reload_tools"] = "reload broke"

    response = await _post(console, {"tool": "mail", "active": False})

    reload = (await response.json())["reload"]
    assert response.status == 200
    sent = [a for op, a in console.daemon.requests if op == "reload_tools"]
    if failure == "old daemon":
        assert reload["ok"] is True and sent == [{"repo": str(REPO_ROOT)}, {}]
    else:
        assert reload["ok"] is False and reload["error"]


async def test_a_tool_without_servers_or_hooks_does_not_reload(console, switches):
    canned, _ = switches
    canned([_health("vault")], active={"switched": ["vault"], "messages": []})

    response = await _post(console, {"tool": "vault", "active": False})

    assert (await response.json())["reload"] is None and not console.daemon.requests


async def test_on_passes_with_needs(console, switches):
    canned, calls = switches
    canned([_health("browser", active=False)], active={"switched": ["browser"], "messages": []})

    await _post(console, {"tool": "browser", "active": True, "withNeeds": True})

    assert calls() == [["active", "browser", "on", "--json", "--with-needs"]]


async def test_blocked_switch_is_409_and_does_not_reload(console, switches):
    canned, _ = switches
    canned([_health("vault"), _health("browser")], active={"blocked_by": ["browser"]}, exit_code=3)

    response = await _post(console, {"tool": "vault", "active": False})

    assert response.status == 409 and (await response.json())["blockedBy"] == ["browser"]
    assert not console.daemon.requests


async def test_show_tab_is_refused_while_inactive_then_sticks_once_set(console, switches):
    canned, calls = switches
    canned([_health("mail", active=False)])

    refused = await _post(console, {"tool": "mail", "showTab": True})
    assert refused.status == 400 and calls() == []

    status_cache_for(console.services.setup).patch_active(["mail"], True)
    saved = await _post(console, {"tool": "mail", "showTab": False})
    assert (await saved.json())["showTab"] is False
    assert json.loads(Path(console.state_dir / "tool-switches.json").read_text())["mail"] == {
        "showTab": False,
        "touched": True,
    }


@pytest.mark.parametrize(
    "body",
    [
        {"tool": "sessions", "active": False},  # always on
        {"tool": "contextmeter", "showTab": True},  # no page
        {"tool": "console", "active": False},  # no switches at all
        {"tool": "mail"},  # names no switch
        {"tool": "mail", "active": "yes"},
    ],
)
async def test_refuses_switches_a_tool_does_not_have(console, switches, body):
    canned, calls = switches
    canned([_health("mail"), _health("sessions"), _health("contextmeter")])

    assert (await _post(console, body)).status == 400 and calls() == []
