"""mirror_source swaps one source's rows and keeps every other row."""

from datetime import datetime

from signal_tasks import TaskChange, mirror_source, read_tasks, set_task

NOW = datetime.fromisoformat("2026-12-15T10:00:00+00:00")


def _row(task_id, **fields):
    return {"id": task_id, "name": task_id, "pct": 10, "status": "building", **fields}


def test_agent_rows_replace_agent_rows_and_others_are_kept(tmp_path):
    path = tmp_path / "tasks.json"
    set_task(path, "chamber-1", TaskChange(name="Chamber", status="review"), NOW)
    mirror_source(path, "agents", [_row("a1"), _row("a2")], NOW)

    mirror_source(path, "agents", [_row("a2", pct=70)], NOW)  # a1 gone, a2 updated

    tasks = {task.id: task for task in read_tasks(path).tasks}
    assert set(tasks) == {"chamber-1", "a2"}
    assert tasks["a2"].source == "agents" and tasks["a2"].pct == 70
    assert tasks["chamber-1"].source == ""


def test_empty_reply_clears_agent_rows_and_bad_or_clashing_rows_are_skipped(tmp_path):
    path = tmp_path / "tasks.json"
    set_task(path, "mine", TaskChange(name="Mine"), NOW)
    rows = [_row("mine"), _row("BAD ID"), _row("ok", status="needs_you"), _row("fine")]
    assert mirror_source(path, "agents", rows, NOW) == 1  # clash, bad id, needs_you without you

    assert mirror_source(path, "agents", [], NOW) == 0
    assert [task.id for task in read_tasks(path).tasks] == ["mine"]


def test_mirroring_an_old_done_row_again_does_not_rewrite_the_file(tmp_path):
    path = tmp_path / "tasks.json"
    old = _row("old", status="done", pct=100, updated_at="2026-12-01T10:00:00+00:00")
    mirror_source(path, "agents", [old], NOW)  # pruned on write
    set_task(path, "mine", TaskChange(name="Mine"), NOW)
    before = read_tasks(path).updated_at

    mirror_source(path, "agents", [old], datetime.fromisoformat("2026-12-15T11:00:00+00:00"))

    assert read_tasks(path).updated_at == before
