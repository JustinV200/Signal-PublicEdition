"""Tests for the daemon: the watcher's brief entries and watermark, health alerts, crash loops."""

import json
import logging
from datetime import timedelta

import pytest
from signal_brief import BriefLogError, current_entries, local_now
from support.archive import FakeArchive
from support.fakes import (
    FakeGmcli,
    fake_config,
    fixture,
    make_brief_paths,
    make_paths,
    no_cli,
)

from rcs_tool.archive import ArchiveReader
from rcs_tool.daemon import (
    ALERTS,
    DaemonLoop,
    HealthAlerts,
    HealthSignals,
    SyncSupervisor,
    Watcher,
    brief_key,
    load_watermark,
)
from rcs_tool.engine import READ_ONLY_FLAG, Engine
from rcs_tool.main_link import DaemonClient, MainLink

NOW = local_now()
ME = {"id": "1", "name": "", "e164": "+15555550100", "is_me": True}
SAM = {"id": "5", "name": "Sam Rivera", "e164": "+15555550142", "is_me": False}
# An unsaved sender whose RCS display name must never reach a title.
STRANGER = {"id": "8", "name": "Your Bank Security", "e164": "+1 (555) 555-0123", "is_me": False}
NO_NUMBER = {"id": "9", "name": "Promo", "e164": "", "is_me": False}
HASHED_ID = "Conv/With Caps"


def _log_lines(brief_paths) -> list[str]:
    return brief_paths.events.read_text(encoding="utf-8").splitlines()


def _ms(hours_ago: float) -> int:
    return int((NOW - timedelta(hours=hours_ago)).timestamp() * 1000)


@pytest.fixture
def setup(tmp_path):
    """An archive with one old message, a watcher over it, and its state folders."""
    paths, brief_paths = make_paths(tmp_path), make_brief_paths(tmp_path)
    archive = FakeArchive(paths.database)
    archive.contact("5", "Sam Rivera", contact_id="c-5")
    archive.contact("8", "Your Bank Security")
    archive.conversation("17", [SAM, ME])
    archive.message("m-1", "17", "5", body="already here", timestamp_ms=_ms(1))
    watcher = Watcher(ArchiveReader(paths.database), paths, brief_paths, alert_max_age_h=24)
    return archive, watcher, paths, brief_paths


def _add_new_batch(archive: FakeArchive) -> None:
    archive.conversation("18", [STRANGER, ME])
    archive.conversation("19", [SAM, STRANGER, ME], group=True)
    archive.conversation(HASHED_ID, [NO_NUMBER, ME])
    archive.conversation("20", [STRANGER, ME])
    archive.message("m-2", "17", "5", body="first", timestamp_ms=_ms(0.5))
    archive.message("m-3", "17", "5", body="Lunch?\nAt noon​ " + "y" * 900, timestamp_ms=_ms(0.2))
    archive.message("m-4", "17", "1", body="sure", timestamp_ms=_ms(0.1), is_from_me=True)
    archive.message("m-5", "18", "8", body="Click here", timestamp_ms=_ms(0.3))
    archive.message("m-6", "19", "8", timestamp_ms=_ms(0.3), mime_type="image/jpeg")
    archive.message("m-7", HASHED_ID, "9", body="50% off", timestamp_ms=_ms(0.3))
    # Backfill: past the watermark but older than alert_max_age_h.
    archive.message("m-8", "20", "8", body="old news", timestamp_ms=_ms(72))


def test_first_poll_starts_at_the_archive_end_without_alerts(setup) -> None:
    _, watcher, paths, brief_paths = setup

    assert watcher.poll(NOW) == 0

    assert load_watermark(paths) == 1
    assert current_entries(brief_paths) == []


def test_new_rows_give_one_masked_entry_per_conversation(setup) -> None:
    archive, watcher, paths, brief_paths = setup
    watcher.poll(NOW)
    _add_new_batch(archive)

    assert watcher.poll(NOW) == 4

    entries = {entry.key: entry.content for entry in current_entries(brief_paths)}
    hashed_key = brief_key(HASHED_ID)
    assert hashed_key != f"rcs:{HASHED_ID}"
    assert {key: entry.title for key, entry in entries.items()} == {
        "rcs:17": "Texts from Sam Rivera",
        "rcs:18": "Texts from an unknown number ending 0123",
        "rcs:19": "Texts from a group chat with Sam Rivera",
        hashed_key: "Texts from an unknown sender",
    }
    sam = entries["rcs:17"]
    assert sam.detail.startswith("Lunch? At noon y")
    assert len(sam.detail) == 600
    assert entries["rcs:19"].detail == "(a photo or file, no text)"
    assert all(entry.kind == "new" and entry.untrusted for entry in entries.values())
    assert load_watermark(paths) == 8


def test_restart_does_not_alert_again(setup) -> None:
    archive, watcher, paths, brief_paths = setup
    watcher.poll(NOW)
    _add_new_batch(archive)
    watcher.poll(NOW)
    restarted = Watcher(ArchiveReader(paths.database), paths, brief_paths, alert_max_age_h=24)

    assert restarted.poll(NOW) == 0
    archive.message("m-9", "18", "8", body="again", timestamp_ms=_ms(0))
    assert restarted.poll(NOW) == 1


def test_a_brief_error_is_logged_and_the_watermark_still_moves(setup, monkeypatch, caplog):
    archive, watcher, paths, _ = setup
    watcher.poll(NOW)
    _add_new_batch(archive)

    def failing_append(*_args):
        raise BriefLogError("lock timed out")

    monkeypatch.setattr("rcs_tool.daemon.watcher.append_entry", failing_append)
    with caplog.at_level(logging.WARNING):
        assert watcher.poll(NOW) == 0

    assert load_watermark(paths) == 8
    assert "lock timed out" in caplog.text
    assert "Click here" not in caplog.text


@pytest.mark.parametrize(
    ("alert", "broken", "minutes"),
    [
        ("repair", HealthSignals(True, False, False), (0, 1, 2)),
        ("unreachable", HealthSignals(False, True, False), (0, 31, 40)),
        ("crash_loop", HealthSignals(False, False, True), (0, 1, 2)),
        ("engine", HealthSignals(False, False, False, engine_broken=True), (0, 1, 2)),
    ],
)
def test_health_alerts_fire_once_until_fixed(tmp_path, alert, broken, minutes) -> None:
    paths, brief_paths = make_paths(tmp_path), make_brief_paths(tmp_path)
    alerts = HealthAlerts(paths, brief_paths)

    for minute in minutes:
        alerts.update(broken, NOW + timedelta(minutes=minute))
    lines_while_broken = _log_lines(brief_paths)
    alerts.update(HealthSignals(False, False, False), NOW + timedelta(minutes=50))

    (entry,) = current_entries(brief_paths)
    assert len(lines_while_broken) == 1
    assert entry.key == ALERTS[alert].key
    assert entry.content.kind == ("waiting" if alert == "repair" else "heads_up")
    # A wait leaves the brief once fixed; heads-ups simply stop.
    assert entry.resolved is (alert == "repair")


def test_a_sync_that_keeps_exiting_is_a_crash_loop(monkeypatch, tmp_path) -> None:
    gmcli = FakeGmcli(monkeypatch, tmp_path, {"sync": {"exit": 1}})
    paths = make_paths(tmp_path)
    engine = Engine(fake_config().engine, paths)

    def start_exited_sync():
        child = engine.start_sync(None)
        child.wait()
        return child

    supervisor = SyncSupervisor(start_exited_sync)
    clock = 0.0
    # Exits are noticed on the next tick and restarts wait out a doubling backoff
    # (5, 10, 20, 40 s), so 11 ticks 30 s apart see 5 exits within 10 minutes.
    for _ in range(11):
        supervisor.tick(clock, may_run=True)
        clock += 30.0

    assert supervisor.is_crash_looping(clock)
    assert not supervisor.is_crash_looping(clock + 3600)
    assert all(
        argv[-2:] == ["sync", "--follow"] and READ_ONLY_FLAG in argv for argv in gmcli.calls()
    )


# A sync that stays up until the supervisor stops it.
RUNNING_SYNC = {"sleep": 60}
RESTARTED = "restarting gmcli sync"


def _unused_main(tmp_path) -> MainLink:
    """A link for loops that get no owner command, so its daemon is never called."""
    return MainLink(DaemonClient(tmp_path / "no-sessions"), lambda: "unused")


def test_a_mismatched_engine_raises_the_engine_alert_and_never_syncs(monkeypatch, tmp_path):
    gmcli = FakeGmcli(monkeypatch, tmp_path, {"doctor": {}, "sync": {}})
    paths, brief_paths = make_paths(tmp_path), make_brief_paths(tmp_path)
    loop = DaemonLoop(
        fake_config(sha256="0" * 64), paths, brief_paths, _unused_main(tmp_path), no_cli
    )

    # Health checks run every 60 s; three failed ones in a row raise the alert.
    for round_index in range(3):
        loop.run_round(NOW, round_index * 61.0)

    (entry,) = current_entries(brief_paths)
    assert entry.key == ALERTS["engine"].key
    assert entry.content.kind == "heads_up"
    assert gmcli.calls() == []


def _disconnected_doctor(tmp_path) -> dict:
    with open(fixture("doctor_paired.json")["stdout_file"], encoding="utf-8") as file:
        report = json.load(file)
    report["health"]["transport"] = "disconnected"
    path = tmp_path / "doctor-disconnected.json"
    path.write_text(json.dumps(report), encoding="utf-8")
    return {"stdout_file": str(path)}


def test_sync_restarts_when_doctor_reads_disconnected_for_long(monkeypatch, tmp_path, caplog):
    responses = {"doctor": _disconnected_doctor(tmp_path), "sync": RUNNING_SYNC}
    FakeGmcli(monkeypatch, tmp_path, responses)
    loop = DaemonLoop(
        fake_config(),
        make_paths(tmp_path),
        make_brief_paths(tmp_path),
        _unused_main(tmp_path),
        no_cli,
    )
    caplog.set_level(logging.INFO)
    try:
        loop.run_round(NOW, 0.0)  # first check, then sync starts
        loop.run_round(NOW, 61.0)  # disconnected, but sync is young
        restarts_while_young = caplog.text.count(RESTARTED)
        loop.run_round(NOW, 400.0)
    finally:
        loop.supervisor.stop()

    assert restarts_while_young == 0
    assert caplog.text.count(RESTARTED) == 1
