"""The key is shown only in a terminal, checked whole, and never replaced under a repo."""

import io
import json

import pytest

from signal_backup.cli import main
from signal_backup.errors import KeyMissing
from signal_backup.key import ensure_key, format_key, read_key, save_key


class Terminal(io.StringIO):
    def isatty(self) -> bool:
        return True

    def reconfigure(self, **options) -> None:
        pass


def test_key_is_never_replaced_while_a_repo_exists(paths):
    first = ensure_key(paths).read_text(encoding="ascii")
    assert len(first) == 32 and ensure_key(paths).read_text(encoding="ascii") == first
    paths.key_file.unlink()
    paths.repo.mkdir()
    (paths.repo / "config").write_bytes(b"x")

    with pytest.raises(KeyMissing):
        ensure_key(paths)

    assert not paths.key_file.exists()


def test_key_show_refuses_without_a_terminal(paths, capsys):
    save_key(paths, "A" * 32)

    assert main(["key", "show"]) == 2

    assert "AAAA" not in "".join(capsys.readouterr())


@pytest.mark.parametrize("typed, code", [("abcd" * 8, 0), ("abcd-" * 7 + "abc", 1)])
def test_key_copy_needs_the_whole_key(paths, monkeypatch, typed, code):
    save_key(paths, "ABCD" * 8)
    paths.status_file.write_text(json.dumps({"v": 1, "key_copied": False}), encoding="utf-8")
    screen = Terminal()
    for stream in ("stdin", "stdout"):
        monkeypatch.setattr(f"sys.{stream}", screen)
    monkeypatch.setattr("os.system", lambda command: 0)
    answers = iter(["", typed])
    monkeypatch.setattr("builtins.input", lambda prompt: next(answers))

    assert main(["key", "show"]) == code

    assert format_key(read_key(paths)) in screen.getvalue()
    status = json.loads(paths.status_file.read_text(encoding="utf-8"))
    assert status["key_copied"] is (code == 0)


@pytest.mark.needs_restic
def test_key_enter_saves_only_a_key_that_opens_the_repo(paths, restic, restic_binary, monkeypatch):
    paths.bin_dir.mkdir()
    monkeypatch.setattr("signal_backup.key.commands.program_path", lambda p, n: restic_binary)
    paths.key_file.unlink()
    for stream in ("stdin", "stdout"):
        monkeypatch.setattr(f"sys.{stream}", Terminal())
    typed = iter(["B" * 32, "a" * 32])
    monkeypatch.setattr("getpass.getpass", lambda prompt: next(typed))

    assert main(["key", "enter"]) == 1 and not paths.key_file.exists()
    assert main(["key", "enter"]) == 0 and read_key(paths) == "A" * 32
