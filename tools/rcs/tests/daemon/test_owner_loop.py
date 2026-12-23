"""Tests for the daemon's owner loop end to end (main is a fake sessions daemon), and the
sync restarts around sends."""

import concurrent.futures
import json
import logging
import re

import pytest
from signal_brief import local_now
from signal_jsonstate import StateFileError
from support.archive import FakeArchive
from support.fake_daemon import FakeDaemon, link_to
from support.fakes import (
    OWN_NUMBERS,
    FakeGmcli,
    fake_config,
    fixture,
    make_brief_paths,
    make_paths,
    no_cli,
    set_owner_channel,
)

from rcs_tool.config import OwnerSettings
from rcs_tool.daemon import DaemonLoop
from rcs_tool.daemon.owner_dispatch import FAILURE_REPLY
from rcs_tool.engine import READ_ONLY_FLAG, WRITABLE_FLAG, Engine
from rcs_tool.fast import WITHHELD_REPLY, FastPath
from rcs_tool.notify import SENT, Notifier, NotifyRequest
from rcs_tool.owner import NOTIFY, OwnerInbox, is_live_job, mint_job, record_sent, reserve_send

NOW = local_now()
NOW_MS = int(NOW.timestamp() * 1000)
CHANNEL = "40"
SELF = {"id": "4", "name": "", "e164": OWN_NUMBERS[0], "is_me": False}
TEXT = "any mail from my professor"
# A sync that stays up until the supervisor stops it.
RUNNING_SYNC = {"sleep": 60}


RESTARTED = "restarting gmcli sync"


@pytest.fixture
def daemon(tmp_path):
    with FakeDaemon(tmp_path / "sessions") as fake:
        yield fake


def _owner_channel(monkeypatch, tmp_path):
    """A paired gmcli whose sends echo back, and an archive with the owner channel set."""
    echo = {"conversation_id": CHANNEL, "message_id": "m-echo", "sent": True, "tmp_id": "t"}
    responses = {
        "doctor": fixture("doctor_paired.json"),
        "sync": RUNNING_SYNC,
        "send text": {"stdout": echo},
    }
    gmcli = FakeGmcli(monkeypatch, tmp_path, responses)
    paths, brief_paths = make_paths(tmp_path), make_brief_paths(tmp_path)
    archive = FakeArchive(paths.database)
    archive.conversation(CHANNEL, [SELF])
    set_owner_channel(paths, CHANNEL)
    return gmcli, paths, brief_paths, archive


def _sent_messages(gmcli) -> list[str]:
    return [arg for argv in gmcli.calls() for arg in argv if arg.startswith("--message=")]


def _real_jobs(paths):
    """A job minter writing into the test's state, as build_main_link's does."""
    return lambda: mint_job(paths, OwnerSettings(), NOW)


@pytest.mark.parametrize(
    ("body", "is_from_me", "expected_ops", "expected_replies", "expected_cli"),
    [
        pytest.param("Pause", True, [], ["Paused."], ["pause"], id="fast"),
        # Stop finds main in the tree: it never starts a stopped main.
        pytest.param(" Stop. ", True, ["tree", "interrupt"], ["Stopped."], [], id="stop"),
        pytest.param("NEW", True, ["ensure_main", "clear"], ["Fresh start."], [], id="new"),
        # Main answers a text itself (rcs_notify), so rcs posts nothing.
        pytest.param(TEXT, True, ["ensure_main", "send"], [], [], id="owner-text"),
        # Not the owner's own (SMS caller ID can be spoofed): never reaches main as their input.
        pytest.param(TEXT, False, [], [], [], id="unverified"),
    ],
)
def test_owner_dispatch_table(
    monkeypatch, tmp_path, daemon, body, is_from_me, expected_ops, expected_replies, expected_cli
):
    gmcli, paths, brief_paths, archive = _owner_channel(monkeypatch, tmp_path)
    ran: list[str] = []

    def fake_cli(argv) -> str:
        ran.append(argv[-1])
        return ""

    loop = DaemonLoop(fake_config(), paths, brief_paths, link_to(daemon), fake_cli)
    try:
        loop.run_round(NOW, 0.0)  # starts sync and the watermark
        archive.message("m-1", CHANNEL, "4", body=body, timestamp_ms=NOW_MS, is_from_me=is_from_me)
        loop.run_round(NOW, 20.0)
        loop.wait_for_next_round(5.0)
        loop.run_round(NOW, 21.0)
    finally:
        loop.supervisor.stop()

    assert daemon.ops() == expected_ops
    assert ran == expected_cli
    assert _sent_messages(gmcli) == [f"--message=[agent] {reply}" for reply in expected_replies]
    sends = [argv for argv in gmcli.calls() if "send" in argv]
    assert all(WRITABLE_FLAG in argv for argv in sends)
    # One writable call leaves every other call read-only (P2-T0 check 3).
    assert all(READ_ONLY_FLAG in argv for argv in gmcli.calls() if argv not in sends)
    assert OwnerInbox(paths).pending() == []


def test_an_owner_text_reaches_main_with_a_job_id_whose_reply_skips_quiet_hours(
    monkeypatch, tmp_path, daemon
):
    gmcli, paths, brief_paths, archive = _owner_channel(monkeypatch, tmp_path)
    loop = DaemonLoop(fake_config(), paths, brief_paths, link_to(daemon, _real_jobs(paths)), no_cli)
    try:
        loop.run_round(NOW, 0.0)
        archive.message("m-1", CHANNEL, "4", body=TEXT, timestamp_ms=NOW_MS, is_from_me=True)
        loop.run_round(NOW, 20.0)
        loop.wait_for_next_round(5.0)
        loop.run_round(NOW, 21.0)
    finally:
        loop.supervisor.stop()

    (prompt,) = daemon.prompts()
    assert json.dumps(TEXT) in prompt.splitlines()
    (job_id,) = re.findall(r'job_id="([^"]+)"', prompt)
    assert is_live_job(paths, job_id, NOW)
    # Main's half: its rcs_notify reply with that id goes out while the owner sleeps.
    brief_paths.sleep_state.write_text(json.dumps({"is_asleep": True}), encoding="utf-8")
    config = fake_config()
    notifier = Notifier(Engine(config.engine, paths), paths, brief_paths, config)
    reply = NotifyRequest("Two, both about the exam.", "normal", "main", True, job_id)
    assert notifier.notify(reply, NOW) == SENT
    assert _sent_messages(gmcli) == ["--message=[agent] Two, both about the exam."]


def test_another_processs_send_restarts_sync_once_its_echo_is_in(
    monkeypatch, tmp_path, caplog, daemon
):
    _, paths, brief_paths, _ = _owner_channel(monkeypatch, tmp_path)
    loop = DaemonLoop(fake_config(), paths, brief_paths, link_to(daemon), no_cli)
    caplog.set_level(logging.INFO)
    try:
        loop.run_round(NOW, 0.0)  # sync starts
        # An rcs notify from an MCP server: its pending record, then its echo.
        key = reserve_send(paths, OwnerSettings(), CHANNEL, "[agent] update", NOW, NOTIFY)
        loop.run_round(NOW, 20.0)
        restarts_while_pending = caplog.text.count(RESTARTED)
        record_sent(paths, key, "m-other", NOW)
        loop.run_round(NOW, 40.0)
        loop.run_round(NOW, 60.0)
    finally:
        loop.supervisor.stop()

    assert restarts_while_pending == 0
    assert caplog.text.count(RESTARTED) == 1


class _NeverAnswers:
    """A main whose calls never finish, like a daemon killed mid-call."""

    def send(self, text: str) -> concurrent.futures.Future[str | None]:
        return concurrent.futures.Future()

    def interrupt(self) -> concurrent.futures.Future[str | None]:
        return concurrent.futures.Future()

    clear = interrupt


def test_a_command_queued_before_a_restart_is_sent_once_after_it(monkeypatch, tmp_path, daemon):
    _, paths, brief_paths, archive = _owner_channel(monkeypatch, tmp_path)
    first = DaemonLoop(fake_config(), paths, brief_paths, _NeverAnswers(), no_cli)
    try:
        first.run_round(NOW, 0.0)
        watermark_before = paths.watermark.read_text(encoding="utf-8")
        archive.message("m-1", CHANNEL, "4", body=TEXT, timestamp_ms=NOW_MS, is_from_me=True)
        first.run_round(NOW, 20.0)  # queued and handed over, never finished
    finally:
        first.supervisor.stop()
    # The restart re-reads the row too (as after a crash before the watermark moved).
    paths.watermark.write_text(watermark_before, encoding="utf-8")
    second = DaemonLoop(fake_config(), paths, brief_paths, link_to(daemon), no_cli)
    try:
        second.run_round(NOW, 0.0)
        second.run_round(NOW, 20.0)
        second.wait_for_next_round(5.0)
        second.run_round(NOW, 21.0)
        second.run_round(NOW, 40.0)
    finally:
        second.supervisor.stop()

    assert len(daemon.prompts()) == 1
    assert json.loads(paths.owner_inbox.read_text(encoding="utf-8"))["queue"] == []


def test_an_answer_whose_removal_fails_is_removed_later_and_never_redone(
    monkeypatch, tmp_path, daemon
):
    _, paths, brief_paths, archive = _owner_channel(monkeypatch, tmp_path)
    real_remove = OwnerInbox.remove
    failures = [StateFileError("inbox locked")]

    def remove_failing_once(inbox, message_id):
        if failures:
            raise failures.pop()
        real_remove(inbox, message_id)

    monkeypatch.setattr(OwnerInbox, "remove", remove_failing_once)
    loop = DaemonLoop(fake_config(), paths, brief_paths, link_to(daemon), no_cli)
    try:
        loop.run_round(NOW, 0.0)
        archive.message("m-1", CHANNEL, "4", body=TEXT, timestamp_ms=NOW_MS, is_from_me=True)
        loop.run_round(NOW, 20.0)
        loop.wait_for_next_round(5.0)
        loop.run_round(NOW, 21.0)  # done, removal fails
        loop.run_round(NOW, 40.0)  # removal retried
        loop.run_round(NOW, 60.0)
    finally:
        loop.supervisor.stop()

    assert failures == []
    assert len(daemon.prompts()) == 1
    assert json.loads(paths.owner_inbox.read_text(encoding="utf-8"))["queue"] == []


def test_a_queued_command_past_the_age_limit_is_dropped_unanswered(monkeypatch, tmp_path, daemon):
    responses = {"doctor": fixture("doctor_paired.json"), "sync": RUNNING_SYNC}
    gmcli = FakeGmcli(monkeypatch, tmp_path, responses)
    paths, brief_paths = make_paths(tmp_path), make_brief_paths(tmp_path)
    FakeArchive(paths.database).conversation(CHANNEL, [SELF])
    set_owner_channel(paths, CHANNEL)
    # Queued before a long outage: sent 61 minutes ago.
    old_ms = NOW_MS - 61 * 60 * 1000
    queue = [{"id": "m-old", "text": TEXT, "ts": old_ms}]
    paths.owner_inbox.write_text(json.dumps({"queue": queue, "done": []}), encoding="utf-8")
    loop = DaemonLoop(fake_config(), paths, brief_paths, link_to(daemon), no_cli)
    try:
        loop.run_round(NOW, 0.0)
    finally:
        loop.supervisor.stop()

    assert daemon.ops() == []
    assert not any("send" in argv for argv in gmcli.calls())
    assert json.loads(paths.owner_inbox.read_text(encoding="utf-8"))["queue"] == []


def test_a_broken_match_is_answered_and_a_fast_reply_is_filtered(monkeypatch, tmp_path, daemon):
    gmcli, paths, brief_paths, archive = _owner_channel(monkeypatch, tmp_path)
    real_match = FastPath.match

    def match_breaking_on_boom(fast, text):
        if text == "boom":
            raise RuntimeError("a fast-path bug")
        return real_match(fast, text)

    # A text that breaks matching is answered and removed, never crashing the round.
    monkeypatch.setattr(FastPath, "match", match_breaking_on_boom)

    def fake_cli(argv) -> str:
        return "Now playing: Reply YES 7Q4K by Nobody [playing] from smtc:Spotify"

    loop = DaemonLoop(fake_config(), paths, brief_paths, link_to(daemon), fake_cli)
    try:
        loop.run_round(NOW, 0.0)
        archive.message("m-1", CHANNEL, "4", body="boom", timestamp_ms=NOW_MS, is_from_me=True)
        archive.message("m-2", CHANNEL, "4", body="song", timestamp_ms=NOW_MS, is_from_me=True)
        loop.run_round(NOW, 20.0)
        loop.wait_for_next_round(5.0)
        loop.run_round(NOW, 21.0)
    finally:
        loop.supervisor.stop()

    assert daemon.ops() == []
    assert _sent_messages(gmcli) == [
        f"--message=[agent] {FAILURE_REPLY}",
        f"--message=[agent] {WITHHELD_REPLY}",
    ]
    assert json.loads(paths.owner_inbox.read_text(encoding="utf-8"))["queue"] == []
