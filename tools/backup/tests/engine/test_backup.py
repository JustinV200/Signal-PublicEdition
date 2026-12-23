"""What a snapshot lacks: unreadable and vanished files, told by a fake restic."""

import json
from pathlib import Path

import pytest

from signal_backup import proc
from signal_backup.engine import Restic, snapshot_path
from signal_backup.errors import BackupError, LocalDamage, NotFinished


class FakeRestic:
    """Answers `backup`, `ls` and `forget`; `locked` is reported unreadable on every try."""

    def __init__(self, held: list[Path], locked: list[Path], gone: list[Path]) -> None:
        self.held, self.locked, self.gone = held, locked, gone
        self.calls: list[list[str]] = []

    def __call__(self, argv, *, env=None, cwd=None, timeout_s):
        args = argv[3:]  # after the binary, --no-cache and --json
        self.calls.append(args)
        if args[0] == "forget":
            return proc.Done(0, "", "")
        if args[0] == "ls":
            nodes = [
                {"message_type": "node", "type": "file", "path": snapshot_path(path)}
                for path in self.held
            ]
            return proc.Done(0, "\n".join(map(json.dumps, nodes)), "")
        number = sum(1 for call in self.calls if call[0] == "backup")
        summary = {"message_type": "summary", "snapshot_id": f"id{number}", "data_added": 5}
        errors = [f"{path} does not exist, skipping" for path in self.gone]
        errors += [json.dumps({"message_type": "error", "item": str(p)}) for p in self.locked]
        code = 3 if errors else 0
        return proc.Done(code, json.dumps(summary), "\n".join(errors))


@pytest.fixture
def backup(tmp_path, monkeypatch):
    """Call with the fake's lists; gives (result, fake, the waits)."""

    def run(roots, **fake_args):
        fake = FakeRestic(**fake_args)
        monkeypatch.setattr(proc, "run_program", fake)
        waits: list[float] = []
        engine = Restic(Path("restic"), tmp_path / "repo", tmp_path / "key", sleep=waits.append)
        (tmp_path / "exclude.txt").write_text("", encoding="utf-8")
        return engine.backup(roots, tmp_path / "exclude.txt", "pc", 7), fake, waits

    return run


def test_vanished_file_is_not_missed(tmp_path, backup):
    kept = tmp_path / "kept"
    kept.write_text("k", encoding="utf-8")
    gone = [tmp_path / "vanished", tmp_path / "also-vanished"]

    result, _, waits = backup([kept, gone[0]], held=[kept], locked=[gone[1]], gone=[gone[0]])

    assert result.missing == () and waits == []


def test_error_without_a_path_is_not_hidden_by_a_vanished_file(tmp_path, backup, monkeypatch):
    kept = tmp_path / "kept"
    kept.write_text("k", encoding="utf-8")
    answer = FakeRestic.__call__

    def with_unnamed_error(fake, argv, **options):
        done = answer(fake, argv, **options)
        if argv[3] != "backup":
            return done
        extra = json.dumps({"message_type": "error", "error": {"message": "read failed"}})
        return proc.Done(done.code, done.out, f"{done.err}\n{extra}")

    monkeypatch.setattr(FakeRestic, "__call__", with_unnamed_error)

    result, _, _ = backup([kept], held=[kept], locked=[], gone=[tmp_path / "vanished"])

    assert result.missing == ("a file restic didn't name",)


@pytest.mark.parametrize("code, error", [(1, LocalDamage), (11, NotFinished), (-9, BackupError)])
def test_only_what_check_finds_counts_as_damage(tmp_path, monkeypatch, code, error):
    monkeypatch.setattr(proc, "run_program", lambda argv, **options: proc.Done(code, "", "boom"))

    with pytest.raises(error) as raised:
        Restic(Path("restic"), tmp_path, tmp_path).check()

    assert type(raised.value) is error


def test_locked_file_is_retried_then_named(tmp_path, backup):
    kept, locked = tmp_path / "kept", tmp_path / "locked"
    for path in (kept, locked):
        path.write_text("x", encoding="utf-8")

    result, fake, waits = backup([kept, locked], held=[kept], locked=[locked], gone=[])

    assert result.missing == (str(locked),)
    assert waits == [60.0]
    assert result.snapshot_id == "id2" and ["forget", "id1"] in fake.calls
    assert [c.count("seq-7") for c in fake.calls if c[0] == "backup"] == [1, 1]
