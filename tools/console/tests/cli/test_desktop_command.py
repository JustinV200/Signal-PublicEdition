"""`console desktop` turns the desktop key on and off, and `console open` can name an agent."""

import pytest

from signal_console.cli import desktop_command, main
from signal_console.cli.open_command import OpenAt, page_fragment
from signal_console.desktop import DesktopKey


def test_enable_makes_a_key_it_never_prints_and_disable_removes_it(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(desktop_command, "STATE_DIR", tmp_path)
    key = DesktopKey(tmp_path)

    assert main(["desktop", "enable"]) == 0
    first = key.path.read_text(encoding="ascii")
    assert key.matches(first)
    assert first not in capsys.readouterr().out

    assert main(["desktop", "disable"]) == 0
    assert not key.is_on
    assert not key.matches(first)


def test_a_new_key_ends_the_old_one(tmp_path):
    key = DesktopKey(tmp_path)
    key.enable()
    old = key.path.read_text(encoding="ascii")
    key.disable()
    key.enable()
    assert not key.matches(old)


def test_open_names_the_agent_and_refuses_a_malformed_one():
    assert page_fragment("key", OpenAt(agent="docs-1")) == "k=key&a=docs-1"
    with pytest.raises(ValueError, match="agent"):
        page_fragment("key", OpenAt(agent="x&v=setup"))
