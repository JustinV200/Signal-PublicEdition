"""`init` and `target set`."""

import json
from argparse import Namespace

import pytest
from support.fake_restic import FakeRestic
from support.pc import tree, write

from signal_backup.errors import BackupError, TargetError
from signal_backup.key import save_key
from signal_backup.run import local_now, pick_target
from signal_backup.run.admin import report, setup
from signal_backup.run.status import read_status, update_status


def test_init_twice_changes_nothing(paths, monkeypatch):
    monkeypatch.setattr(setup, "install_engine", lambda paths, name: None)
    monkeypatch.setattr(setup, "open_restic", lambda paths: FakeRestic(paths.repo))

    setup.init(paths, Namespace())
    before = tree(paths.tool_dir)
    setup.init(paths, Namespace())

    after = tree(paths.tool_dir)
    after.pop(".state/status.lock", None)
    before.pop(".state/status.lock", None)
    assert after == before
    assert {"backup.toml", ".state/key.txt", ".state/repo/config"} <= set(after)
    assert b'"set_up_at": "2' in after[".state/status.json"]


def test_check_wants_a_target(paths, capsys):
    update_status(paths, set_up_at=local_now().isoformat())

    assert report.check(paths, Namespace()) == 1

    line = json.loads(capsys.readouterr().out)
    assert line["command"].endswith("backup target set")


def test_target_set_asks_only_in_a_terminal(pc, tmp_path, monkeypatch):
    asked = Namespace(kind=None, path=None)
    other = tmp_path / "other"
    other.mkdir()
    monkeypatch.setattr("builtins.input", lambda prompt: f'"{other}"')

    assert setup.set_target(pc.paths, asked) == 2  # pytest's input isn't a terminal
    monkeypatch.setattr(setup, "_has_terminal", lambda: True)
    assert setup.set_target(pc.paths, asked) == 0
    assert pc.status["target"] == f"folder {other}"


def test_new_target_starts_unproven(pc, tmp_path):
    pc.run()
    assert pc.status["last_good_at"]
    other = tmp_path / "other drive"
    other.mkdir()

    setup.set_target(pc.paths, Namespace(kind="folder", path=str(other)))

    status = pc.status
    assert (status["last_good_at"], status["last_partial_at"]) == (None, None)
    assert status["set_up_at"] and status["target"] == f"folder {other}"
    assert pc.paths.readback_file.read_text(encoding="utf-8") == "{}"
    assert str(other) in pc.paths.settings_file.read_text(encoding="utf-8").replace("\\\\", "\\")


def test_init_with_a_key_but_no_repo_is_not_ready(paths, monkeypatch, capsys):
    monkeypatch.setattr(setup, "install_engine", lambda paths, name: None)
    save_key(paths, "A" * 32)

    with pytest.raises(BackupError, match="backup adopt"):
        setup.init(paths, Namespace())

    assert "Ready" not in capsys.readouterr().out
    assert read_status(paths)["set_up_at"] is None


def test_several_pcs_are_listed_with_the_command(pc):
    for other in ("1111111111111111", "2222222222222222"):
        write(pc.drive / "signal-backup" / other / "config")

    with pytest.raises(TargetError) as told:
        pick_target(pc.paths, None, "restore --from target")

    for other in ("1111111111111111", "2222222222222222"):
        assert f"backup restore --from target --pc {other}" in str(told.value)
