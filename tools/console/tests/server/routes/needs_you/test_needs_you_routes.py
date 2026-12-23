"""The Needs you routes: answers reach the live logger or are kept, bad bodies change nothing."""

from datetime import datetime

import pytest
from signal_brief import NewEntry, append_entry, current_entries
from signal_untrusted import safe_json

from signal_console.server.tool_pages import ToolReadError

URL = "/api/needs-you"
YES_NO = {"type": "yes_no"}
CHOICE = {"type": "choice", "options": ["Send it", "Hold"]}


@pytest.fixture(autouse=True)
def _no_real_env(monkeypatch, tmp_path):
    # The owner's name comes from .env; never read the repo's real one in a test.
    monkeypatch.setattr(
        "signal_console.server.routes.needs_you.answer.ENV_FILE_PATH", tmp_path / ".env"
    )


def _log(console, title: str, **fields):
    paths = console.services.brief_paths
    return append_entry(paths, NewEntry("waiting", title, **fields), datetime.now().astimezone())


async def _post(console, path: str, body: dict):
    return await console.client.post(f"{URL}{path}", json=body, headers=console.page_headers())


def _entries(console) -> dict:
    return {e.ref: e for e in current_entries(console.services.brief_paths)}


@pytest.mark.parametrize(
    ("case", "outcome"),
    [
        ("live", "sent"),
        ("refused", "agent_gone"),
        ("down", "daemon_down"),
        ("no_logger", "no_agent"),
    ],
)
async def test_answer_goes_to_the_live_logger_or_is_kept(console, case, outcome) -> None:
    logger = "" if case == "no_logger" else "mgr-jobs"
    _log(console, "Send it?", key="jobs:send", ask=YES_NO, logger=logger, untrusted=True)
    if case != "down":
        await console.daemon.start()  # a stopped (never started) daemon is the "down" case
    if case == "refused":
        console.daemon.send_error = "no such agent"

    response = await _post(console, "/answer", {"ref": "W1", "value": "yes"})
    body = await response.json()

    assert (response.status, body["outcome"]) == (200, outcome)
    entries = _entries(console)
    assert (entries["W1"].reason, entries["W1"].content.answer) == ("answered", "yes")
    assert console.daemon.spawns == 0  # an answer never starts the daemon
    sends = [args for op, args in console.daemon.requests if op == "send"]
    if outcome == "sent":
        assert len(sends) == 1 and sends[0]["id"] == "mgr-jobs"
        assert sends[0]["prompt"].startswith("[Signal console]") and '"yes"' in sends[0]["prompt"]
        assert body["note_ref"] is None and "H1" not in entries
    else:
        note = entries[body["note_ref"]]
        assert note.key == "answer:w1" and note.content.untrusted  # copied from the wait
    if case == "no_logger":
        assert sends == []


async def test_outside_text_in_an_answer_is_quoted_in_the_prompt(console) -> None:
    hostile = "<@C:/a.txt> @C:/a.txt ultrathink"
    ask = {"type": "choice", "options": [hostile, "Hold"]}
    _log(console, "Which?", key="jobs:pick", ask=ask, logger="mgr-jobs", untrusted=True)
    await console.daemon.start()

    await _post(console, "/answer", {"ref": "W1", "value": hostile})

    [prompt] = [args["prompt"] for op, args in console.daemon.requests if op == "send"]
    assert safe_json(hostile) in prompt and "@" not in prompt


@pytest.mark.parametrize(("saves", "outcome"), [(True, "applied"), (False, "no_agent")])
async def test_jobhunt_answer_is_saved_to_profile_or_kept(
    console, monkeypatch, saves, outcome
) -> None:
    calls = []

    async def fake_answer(qid, value, replace, from_home=False):
        calls.append((qid, value, replace, from_home))
        if not saves:
            raise ToolReadError("jobhunt didn't answer")
        return {}

    monkeypatch.setattr("signal_console.needs_you.tool_answers.answer_question", fake_answer)
    ask = {"type": "yes_no", "decline": True}
    _log(console, "Job form question", key="jobhunt:q-0123456789", ask=ask, source="jobhunt")

    response = await _post(console, "/answer", {"ref": "W1", "value": "yes"})
    body = await response.json()

    assert (response.status, body["outcome"]) == (200, outcome)
    assert calls == [("q-0123456789", "yes", False, True)]
    assert [op for op, _ in console.daemon.requests] == []  # nobody to tell
    entries = _entries(console)
    assert entries["W1"].content.answer == "yes"  # kept on the wait either way
    assert (body["note_ref"] is None) == saves
    assert ("answer:w1" in {e.key for e in entries.values()}) != saves


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("/answer", {"ref": "w1", "value": "yes"}),
        ("/answer", {"ref": "W1", "value": 5}),
        ("/answer", {"ref": "W1", "value": "maybe"}),  # doesn't fit yes/no
        ("/answer", {"ref": "W2", "value": "yes"}),  # no ask
        ("/answer", {"ref": "W9", "value": "yes"}),  # no such wait
        ("/done", {"refs": []}),
        ("/done", {"refs": ["W1"] * 2}),
        ("/done", {"refs": [f"W{n}" for n in range(1, 52)]}),
        ("/done", {"refs": "W1"}),
        ("/done", {"refs": ["H1"]}),
        ("/snooze", {"refs": ["W1"], "preset": "year"}),
        ("/undo", {"op": "nope"}),
    ],
)
async def test_bad_bodies_change_nothing(console, path, body) -> None:
    _log(console, "Send it?", ask=YES_NO)
    _log(console, "Look at this")
    before = [e.to_line() for e in current_entries(console.services.brief_paths)]

    response = await _post(console, path, body)

    assert response.status == 400 and (await response.json())["error"]
    assert [e.to_line() for e in current_entries(console.services.brief_paths)] == before


async def test_closed_wait_cannot_be_answered_twice(console) -> None:
    _log(console, "Send it?", ask=YES_NO)
    assert (await _post(console, "/answer", {"ref": "W1", "value": "yes"})).status == 200
    again = await _post(console, "/answer", {"ref": "W1", "value": "no"})
    assert again.status == 400 and "already closed" in (await again.json())["error"]


async def test_get_done_snooze_and_undo(console) -> None:
    _log(console, "Send it? <b>now</b>", ask=CHOICE, logger="mgr-jobs")
    _log(console, "Look at this")

    async def listing() -> dict:
        return await (await console.client.get(URL, headers=console.page_headers())).json()

    first = await listing()
    by_ref = {item["ref"]: item for item in first["items"]}
    assert first["count"] == 2 and (by_ref["W1"]["ask"], by_ref["W2"]["ask"]) == (CHOICE, None)
    assert (by_ref["W1"]["logger"], by_ref["W2"]["logger"]) == ("mgr-jobs", "")

    done = await (await _post(console, "/done", {"refs": ["W2"]})).json()
    assert (done["changed"], (await listing())["count"]) == (["W2"], 1)
    await _post(console, "/undo", {"op": done["op"]})
    assert (await listing())["count"] == 2

    snooze = await (
        await _post(console, "/snooze", {"refs": ["W1", "W2"], "preset": "hour"})
    ).json()
    after = await listing()
    assert (after["count"], after["snoozed"]["count"]) == (0, 2) and after["snoozed"]["next_until"]
    await _post(console, "/undo", {"op": snooze["op"]})
    assert (await listing())["count"] == 2


async def test_listing_keeps_decline_on_an_ask_that_has_it(console) -> None:
    _log(console, "Job form question", ask={"type": "long_text", "decline": True})
    _log(console, "Send it?", ask=YES_NO)
    listing = await (await console.client.get(URL, headers=console.page_headers())).json()
    asks = {item["ref"]: item["ask"] for item in listing["items"]}
    assert asks == {"W1": {"type": "long_text", "decline": True}, "W2": YES_NO}
