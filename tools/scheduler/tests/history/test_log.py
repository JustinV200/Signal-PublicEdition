"""The run history is trimmed by age and by size."""

import json
from datetime import datetime, timedelta
from pathlib import Path

from signal_scheduler.config import Settings
from signal_scheduler.history import append_run, event_part, read_runs, trim_history

NOW = datetime(2026, 12, 15, 12, 0).astimezone()


def _record(days_ago: int, index: int) -> dict:
    at = (NOW - timedelta(days=days_ago)).isoformat()
    return {"at": at, "item_id": f"s-{index}", "result": "ran", "reason": "on time"}


def test_trim_drops_old_runs_then_the_oldest_past_the_size_cap(tmp_path: Path) -> None:
    roomy = Settings(history_max_age_days=30, history_max_bytes=1_000_000)
    for index, days_ago in enumerate([40, 10, 5, 1]):
        append_run(tmp_path, _record(days_ago, index), roomy, NOW)

    trim_history(tmp_path, roomy, NOW)
    assert [run["item_id"] for run in read_runs(tmp_path)] == ["s-1", "s-2", "s-3"]

    # Room for two records: appending past the cap trims the oldest.
    line_bytes = len(json.dumps(_record(1, 9))) + 1
    tight = Settings(history_max_age_days=30, history_max_bytes=line_bytes * 2)
    append_run(tmp_path, _record(0, 4), tight, NOW)
    assert [run["item_id"] for run in read_runs(tmp_path)] == ["s-3", "s-4"]


def test_event_part_cuts_a_long_title_and_payload() -> None:
    event = event_part("t" * 200, "p" * 5000)
    assert len(event["title"]) == 80 and len(event["payload"]) == 4000 and event["cut"] is True
