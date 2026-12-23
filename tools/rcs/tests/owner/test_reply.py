"""Tests for OwnerReplier: chunking and marker, approval wording, the hourly cap, ledger order."""

import json
import logging

import pytest
from signal_brief import local_now
from support.fakes import FakeGmcli, fake_config, make_paths, set_owner_channel

from rcs_tool.config import OwnerSettings, StatePaths
from rcs_tool.engine import READ_ONLY_FLAG, WRITABLE_FLAG, Engine
from rcs_tool.owner import (
    AGENT_MARKER,
    MAX_CHUNK_CHARS,
    MAX_CHUNKS,
    NOTIFY,
    SENT,
    WITHHELD,
    OwnerReplier,
    ledger_view,
)

NOW = local_now()
CHANNEL = "40"
ECHO = {"stdout": {"conversation_id": CHANNEL, "message_id": "m-echo", "sent": True, "tmp_id": "t"}}


def _replier(monkeypatch, tmp_path, send: dict, owner: OwnerSettings | None = None):
    gmcli = FakeGmcli(monkeypatch, tmp_path, {"send text": send})
    paths = make_paths(tmp_path)
    set_owner_channel(paths, CHANNEL)
    config = fake_config(owner=owner)
    return OwnerReplier(Engine(config.engine, paths), paths, config.owner), gmcli, paths


def _sent_texts(gmcli: FakeGmcli) -> list[str]:
    return [
        arg.removeprefix("--message=")
        for argv in gmcli.calls()
        for arg in argv
        if arg.startswith("--message=")
    ]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Done. **Paused** the `music`.", [f"{AGENT_MARKER} Done. Paused the music."]),
        ("word " * 300, ["(1/2)", "(2/2)"]),
        ("word " * 1000, ["(1/3)", "(2/3)", "(3/3)"]),
    ],
)
def test_replies_are_marked_plain_and_chunked(monkeypatch, tmp_path, text, expected) -> None:
    replier, gmcli, _ = _replier(monkeypatch, tmp_path, ECHO)

    result = replier.reply(text, NOW)

    sent = _sent_texts(gmcli)
    assert result.sent == len(sent) == len(expected) <= MAX_CHUNKS
    assert all(s.startswith(AGENT_MARKER) and len(s) <= MAX_CHUNK_CHARS for s in sent)
    assert all(e in s for e, s in zip(expected, sent, strict=True))
    if len(expected) == MAX_CHUNKS:
        assert sent[-1].endswith("...more on the PC")


@pytest.mark.parametrize(
    ("text", "is_withheld"),
    [
        ("Reply YES 7Q4K to go on", True),
        ("Approve? rm -rf build", True),
        ("no h7q2", True),
        ("YES 7Q4K", True),
        ("no 3HKP", True),
        ("Reply​YES to go on", True),  # the zero-width space is gone after cleaning
        # Ordinary replies: a code needs a digit, so these go out as written.
        ("No rush, take your time", False),
        ("Yes that worked", False),
        ("no luck with Sam", False),
        ("yes call me", False),
    ],
)
def test_approval_wording_is_withheld_and_never_logged(
    monkeypatch, tmp_path, caplog, text, is_withheld
):
    replier, gmcli, paths = _replier(monkeypatch, tmp_path, ECHO)

    with caplog.at_level(logging.INFO):
        result = replier.reply(text, NOW)

    if not is_withheld:
        assert not result.withheld
        assert _sent_texts(gmcli) == [f"{AGENT_MARKER} {text}"]
        return
    assert result.withheld
    assert _sent_texts(gmcli) == [f"{AGENT_MARKER} {WITHHELD}"]
    assert text not in caplog.text
    assert text not in paths.sent_ids.read_text(encoding="utf-8")


def test_the_hourly_cap_stops_replies(monkeypatch, tmp_path) -> None:
    owner = OwnerSettings(max_replies_per_hour=2)
    replier, gmcli, _ = _replier(monkeypatch, tmp_path, ECHO, owner)

    first = replier.reply("word " * 1000, NOW)
    second = replier.reply("again", NOW)

    assert (first.sent, first.planned, second.sent) == (2, 3, 0)
    assert len(_sent_texts(gmcli)) == 2


@pytest.mark.parametrize("is_delivered", [True, False])
def test_the_ledger_is_written_before_the_send(monkeypatch, tmp_path, is_delivered) -> None:
    snapshot = tmp_path / "ledger-at-send.jsonl"
    ledger = StatePaths(tmp_path / "state").sent_ids  # where make_paths puts it
    send = {**(ECHO if is_delivered else {"exit": 1}), "capture": [str(ledger), str(snapshot)]}
    replier, gmcli, paths = _replier(monkeypatch, tmp_path, send)

    replier.reply("hello", NOW)

    at_send = [json.loads(line) for line in snapshot.read_text().splitlines()]
    assert [record["event"] for record in at_send] == ["pending"]
    (argv,) = gmcli.calls()
    assert WRITABLE_FLAG in argv
    assert READ_ONLY_FLAG not in argv
    view = ledger_view(paths, OwnerSettings(), CHANNEL, NOW)
    assert view.pending_hashes == frozenset()
    assert view.sent_ids == (frozenset({"m-echo"}) if is_delivered else frozenset())
    assert bool(view.failed_hashes) is not is_delivered


def test_an_echo_without_a_message_id_still_counts_as_sent(monkeypatch, tmp_path) -> None:
    # Regression (2026-12-07 on): gmcli exits 0 with sent=true but an empty
    # message_id, and every rcs notify was logged as BAD_OUTPUT and held.
    idless = {
        "conversation_id": "",
        "message_id": "",
        "send_mode": "settings",
        "sent": True,
        "tmp_id": "0b6f1c9e-3c1a-4d0e-9f53-2d4b7e8a1c55",
    }
    replier, _, paths = _replier(monkeypatch, tmp_path, {"stdout": idless})

    assert replier.post("Market closed early today.", NOW, kind=NOTIFY) == SENT

    view = ledger_view(paths, OwnerSettings(), CHANNEL, NOW)
    assert (view.pending_hashes, view.failed_hashes) == (frozenset(), frozenset())
