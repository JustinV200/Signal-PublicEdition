"""The brief's missed-backup notice: what it says for each state of tools/backup."""

import json
from datetime import timedelta
from pathlib import Path

import pytest
from support import at

from signal_brief import (
    BriefPaths,
    compose,
    current_entries,
    resolve_entry,
    snooze_entries,
)

NOW = at(20, 12)  # a Tuesday
GOOD = {
    "v": 1,
    "set_up_at": "2026-10-01T12:00:00+00:00",
    "last_good_at": (NOW - timedelta(hours=2)).isoformat(),
    "last_partial_at": None,
    "last_try_at": (NOW - timedelta(hours=1)).isoformat(),
    "last_error": "",
    "warnings": [],
    "key_copied": True,
    "target": "Proton Drive",
}


def _ago(**span: float) -> str:
    return (NOW - timedelta(**span)).isoformat()


def _paths(tmp_path: Path) -> BriefPaths:
    state = tmp_path / "tools" / "brief" / ".state"
    state.mkdir(parents=True, exist_ok=True)
    return BriefPaths(state, tmp_path / "sleep.json")


def _write(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")


def _status(paths: BriefPaths, **changes: object) -> None:
    _write(paths.backup_status, GOOD | changes)


def _open(paths: BriefPaths) -> dict[str, str]:
    return {e.key: e.content.title for e in current_entries(paths) if not e.resolved}


@pytest.mark.parametrize(
    ("changes", "title"),
    [
        ({}, None),
        ({"last_good_at": _ago(hours=35)}, None),
        ({"last_good_at": _ago(days=3)}, "No good backup for 3 days"),
        ({"last_good_at": None}, "No good backup yet, 19 days after setup"),
        ({"last_good_at": None, "set_up_at": _ago(hours=1)}, None),
        (
            {"last_good_at": _ago(days=2), "last_partial_at": _ago(hours=9)},
            "The last 2 days' backups are missing some files",
        ),
        (
            {"last_good_at": _ago(hours=40), "last_partial_at": _ago(hours=9)},
            "The last 1 day's backups are missing some files",
        ),
        (
            {"last_good_at": _ago(hours=-2)},
            "No good backup to count from: the last one is dated in the future",
        ),
        ({"target": "", "last_good_at": None, "set_up_at": _ago(hours=23)}, None),
        (
            {"target": "", "last_good_at": None, "set_up_at": _ago(hours=25)},
            "Backups are set up but have nowhere to go",
        ),
        (
            {"target": "", "last_good_at": _ago(hours=1), "set_up_at": None},
            "Backups are set up but have nowhere to go",
        ),
        (
            {"target": "", "set_up_at": _ago(days=-2)},
            "Backups are set up but have nowhere to go",
        ),
        (
            {"last_try_at": None, "last_good_at": None, "set_up_at": _ago(hours=25)},
            "The backup's schedule hasn't run: finish setting it up",
        ),
        ({"last_try_at": None, "last_good_at": None, "set_up_at": _ago(hours=23)}, None),
        ({"v": 2}, "The backup's state can't be read"),
        ({"last_good_at": "soon", "set_up_at": None}, "The backup's state can't be read"),
    ],
)
def test_status_to_missed_entry(tmp_path, changes, title) -> None:
    paths = _paths(tmp_path)
    _status(paths, **changes)
    compose(paths, now=NOW)
    assert _open(paths).get("backup.missed") == title


@pytest.mark.parametrize(
    ("status", "progress", "inactive", "title"),
    [
        (None, "done", [], "The backup's state is gone from this PC"),
        (None, "failed", [], None),
        (None, "done", ["backup"], None),
        (None, None, [], None),
        ("{broken", None, [], "The backup's state can't be read"),
    ],
)
def test_setup_decides_whether_a_missing_backup_counts(
    tmp_path, status, progress, inactive, title
) -> None:
    paths = _paths(tmp_path)
    if status:
        _write(paths.backup_status, status)
    if progress:
        _write(paths.setup_progress, {"tools": {"backup": {"steps": {"init": progress}}}})
    _write(paths.setup_active, {"inactive": inactive})
    compose(paths, now=NOW)
    assert _open(paths).get("backup.missed") == title


def test_said_once_a_day_and_closed_when_good(tmp_path) -> None:
    paths = _paths(tmp_path)
    _status(paths, last_good_at=_ago(days=3), warnings=["a folder is gone", "x" * 700])
    compose(paths, now=NOW)
    first = current_entries(paths)
    compose(paths, now=NOW)
    assert current_entries(paths) == first
    assert _open(paths)["backup.notes"] == "Backup: a folder is gone"

    compose(paths, now=NOW + timedelta(days=1))
    assert _open(paths)["backup.missed"] == "No good backup for 4 days"

    _status(paths)
    compose(paths, now=NOW)
    assert _open(paths) == {}


def test_key_is_asked_until_copied_and_left_alone_while_snoozed(tmp_path) -> None:
    paths = _paths(tmp_path)
    _status(paths, key_copied=False)
    assert "backup.key" in [item.key for item in compose(paths, now=NOW).items]
    later = NOW + timedelta(days=15)
    _status(paths, key_copied=False, last_good_at=(later - timedelta(hours=1)).isoformat())
    assert "backup.key" in [item.key for item in compose(paths, now=later).items]

    entry = next(e for e in current_entries(paths) if e.key == "backup.key")
    snooze_entries(paths, [entry.ref], later + timedelta(days=20), later)
    brief = compose(paths, now=later + timedelta(days=8))
    assert [e.key for e in brief.snoozed] == ["backup.key"]

    _status(paths)
    compose(paths, now=later)
    assert "backup.key" not in _open(paths)


def test_changing_numbers_dont_repeat_it_and_outside_text_is_marked(tmp_path) -> None:
    paths = _paths(tmp_path)
    old = _ago(days=3)
    grew = ["this backup grew by 7 GB"]
    _status(paths, last_good_at=old, last_error="timed out after 300 s", warnings=grew)
    compose(paths, now=NOW)
    first = current_entries(paths)
    assert {e.key: e.content.untrusted for e in first} == {
        "backup.missed": True,
        "backup.notes": True,
    }
    grew = ["this backup grew by 9 GB"]
    _status(paths, last_good_at=old, last_error="timed out after 301 s", warnings=grew)
    compose(paths, now=NOW)
    assert current_entries(paths) == first


def test_key_entry_comes_back_when_marked_done(tmp_path) -> None:
    paths = _paths(tmp_path)
    _status(paths, key_copied=False)
    compose(paths, now=NOW)
    resolve_entry(paths, "backup.key", NOW)
    compose(paths, now=NOW)
    entry = next(e for e in current_entries(paths) if e.key == "backup.key")
    assert not entry.resolved and "marking it done brings it back" in entry.content.detail


def test_every_notice_gives_a_command_that_runs_as_written(tmp_path) -> None:
    paths = _paths(tmp_path)
    command = "uv run --project tools/backup --frozen --no-sync backup "
    error = "x" * 700
    _status(paths, last_good_at=_ago(days=3), last_error=error, warnings=[error], key_copied=False)
    compose(paths, now=NOW)
    details = {e.key: e.content.detail for e in current_entries(paths)}
    assert command + "status" in details["backup.missed"]
    assert command + "status" in details["backup.notes"]
    assert command + "key show" in details["backup.key"]
    _status(paths, target="")
    compose(paths, now=NOW)
    missed = next(e for e in current_entries(paths) if e.key == "backup.missed")
    assert command + "target set" in missed.content.detail


def test_a_status_file_being_written_is_read_again(tmp_path, monkeypatch) -> None:
    paths = _paths(tmp_path)
    _status(paths)
    read, failed = Path.read_bytes, []

    def busy_once(path: Path) -> bytes:
        if path == paths.backup_status and not failed:
            failed.append(path)
            raise PermissionError("being replaced")
        return read(path)

    monkeypatch.setattr(Path, "read_bytes", busy_once)
    compose(paths, now=NOW)
    assert failed and _open(paths) == {}
