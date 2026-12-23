"""The Browser page's rules routes: shape checks first, one dialog at a time, a fresh read after.

The `browser-rules` command is always a fake: nothing here runs it, opens a dialog or touches
a real browser config.
"""

import asyncio
import json
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from fakes.desk_cli_kit import FakeCli

from signal_console.server.tool_pages.desk.browser import PROVIDER, rules
from signal_console.server.tool_pages.frame import CliResult

URL = "/api/tools/browser/rules"
TRY_URL = URL + "/test-pattern"
APPLY = ("browser-rules", "apply", "--profile", "desktop")
SHOW = ("browser-rules", "show", "--profile", "desktop")
GOOD = {
    "allow": ["github.com"],
    "deny": [],
    "allow_all": False,
    "always_confirm": ["purchase", "send", "delete"],
    "patterns": [],
    "confirm_timeout_s": 120,
    "no_confirm_origins": [],
}
BODY = {"profile": "desktop", "rules": GOOD, "base_hash": "ab" * 32}
SAVED = {"ok": True, "asked": True, "changed": True, "words": "Allowed on the desktop and saved."}
DENIED = {"ok": False, "reason": "denied", "words": "Not saved: the desktop dialog wasn't allowed."}


def _with(**changes):
    return {**BODY, **changes}


@pytest.fixture
def cli(monkeypatch):
    PROVIDER.invalidate_rules()
    return FakeCli(monkeypatch, rules)


@pytest.mark.parametrize(
    "body",
    [
        _with(profile="work"),
        _with(rules={**GOOD, "allow_secret_fields": True}),  # an 8th key
        _with(rules={**GOOD, "allow_all": "yes"}),
        _with(rules={**GOOD, "allow": ["a.com"] * 501}),
        _with(rules={**GOOD, "deny": ["x" * 301]}),
        {k: v for k, v in BODY.items() if k != "base_hash"},
    ],
)
async def test_bodies_are_checked_before_any_command(pages, cli, body):
    response = await pages.post(URL, body)

    assert response.status == 400
    assert cli.calls == []


async def test_apply_saves_invalidates_and_writes_a_row(pages, cli):
    cli.answer(APPLY, json.dumps(SAVED))
    reads = []

    async def read():
        reads.append(1)
        return {"ok": True}

    now = datetime.now(UTC)
    await PROVIDER._rules_cache.get(now, read)
    await PROVIDER._rules_cache.get(now, read)
    assert len(reads) == 1  # held for the minute

    response = await pages.post(URL, BODY)

    assert response.status == 200
    assert (await response.json())["timed_out"] is False
    sent = json.loads(cli.stdins[0])
    assert sent == {"rules": GOOD, "base_hash": BODY["base_hash"]}
    await PROVIDER._rules_cache.get(now, read)
    assert len(reads) == 2  # the write dropped the held read
    assert [r["text"] for r in pages.activity("browser")] == [
        "desktop browser rules saved (allowed on the desktop)"
    ]


async def test_a_second_apply_while_a_dialog_is_up_is_409(pages, monkeypatch):
    release = asyncio.Event()
    started = asyncio.Event()
    calls = []

    async def slow_run(argv, cwd=None, timeout_s=None, is_background=False, stdin_text=None):
        calls.append(argv)
        started.set()
        await release.wait()  # the dialog is up until the test answers it
        return CliResult(0, json.dumps(SAVED), "")

    monkeypatch.setattr(rules, "run_tool_cli", slow_run)
    first = asyncio.ensure_future(pages.post(URL, BODY))
    await started.wait()

    second = await pages.post(URL, BODY)
    release.set()

    assert second.status == 409
    assert (await first).status == 200
    assert len(calls) == 1


async def test_denial_after_the_full_wait_reads_timed_out(pages, cli, monkeypatch):
    cli.answer(APPLY, json.dumps(DENIED), code=1)
    clock = iter([100.0, 100.0 + rules.DIALOG_ANSWER_S + 1])
    # Only this module's clock: patching time.monotonic itself would break asyncio.
    monkeypatch.setattr(rules, "time", SimpleNamespace(monotonic=lambda: next(clock)))

    reply = await (await pages.post(URL, BODY)).json()

    assert reply["reason"] == "denied" and reply["timed_out"] is True
    assert [r["text"] for r in pages.activity("browser")] == [
        "desktop browser rules not changed: Not saved: the desktop dialog wasn't allowed."
    ]


async def test_command_failures_are_502_and_pattern_tests_pass_through(pages, cli):
    cli.fail(SHOW, "browser-rules show didn't answer in 15 s")
    cli.answer(("browser-rules", "test-pattern"), json.dumps({"ok": True, "matches": True}))

    assert (await pages.get(URL)).status == 502
    assert (await pages.get(URL + "?profile=work")).status == 400
    assert (await pages.post(TRY_URL, {"pattern": "x", "text": 5})).status == 400
    tried = await pages.post(TRY_URL, {"pattern": r"\bcancel\b", "text": "Cancel order"})

    assert await tried.json() == {"ok": True, "matches": True}
    assert json.loads(cli.stdins[-1]) == {"pattern": r"\bcancel\b", "text": "Cancel order"}
