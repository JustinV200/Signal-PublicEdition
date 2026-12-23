"""`console tasks show` prints tasks.json; set, done and rm are gone (m2 D6)."""

from datetime import datetime

import pytest
from signal_tasks import TaskChange, set_task

from signal_console.cli import main, tasks_command


def test_show_prints_the_tasks_and_set_is_gone(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(tasks_command, "STATE_DIR", tmp_path)
    now = datetime.now().astimezone()
    set_task(
        tmp_path / "tasks.json", "t1", TaskChange(name="A task", pct=40, status="building"), now
    )

    assert main(["tasks", "show"]) == 0
    # rcs's status reply parses this format (fast/summaries.py).
    assert "[2 building] t1  A task  40%" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        main(["tasks", "set", "t2", "--name", "B"])
