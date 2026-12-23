"""The run history: `.state/history.jsonl`, one JSON run record per line, oldest first.

A record is {"at": ISO time, "item_id", "trigger": words, "result": "ran" | "skipped" |
"failed" | "missed", "reason": words}, plus "link": {"kind": "agent", "id", "name"?} when the
run reached or started an agent (the page's Open in Home), and "event": {"title", "payload",
"cut"} on a run of a fired event (the payload cut to MAX_EVENT_PAYLOAD_CHARS). The file is
trimmed by age and size so it can't grow without bound.
"""

import json
from datetime import datetime, timedelta
from pathlib import Path

from signal_scheduler.config import Settings
from signal_scheduler.store import file_lock, write_atomic

HISTORY_FILE_NAME = "history.jsonl"
DEFAULT_READ_LIMIT = 50
MAX_EVENT_PAYLOAD_CHARS = 4000
MAX_EVENT_TITLE_CHARS = 80  # history titles are cut to this length (no ellipsis), not cleaned


def event_part(title: str | None, payload: str | None) -> dict | None:
    """The run record's "event" for a fired event, or None when it had no title or payload."""
    if title is None and payload is None:
        return None
    text = payload or ""
    return {
        "title": (title or "")[:MAX_EVENT_TITLE_CHARS],
        "payload": text[:MAX_EVENT_PAYLOAD_CHARS] or None,
        "cut": len(text) > MAX_EVENT_PAYLOAD_CHARS,
    }


def append_run(state_dir: Path, record: dict, settings: Settings, now: datetime) -> None:
    """Add one run record, trimming the file if it has grown past its size cap.

    Raises:
        LockTimeoutError: Another writer held the history lock too long.
        OSError: The file couldn't be written.
    """
    history_file = state_dir / HISTORY_FILE_NAME
    with file_lock(_lock_file(state_dir)):
        with open(history_file, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(record) + "\n")
        if history_file.stat().st_size > settings.history_max_bytes:
            _trim_locked(history_file, settings, now)


def trim_history(state_dir: Path, settings: Settings, now: datetime) -> None:
    """Drop records older than the age cap, then the oldest until under the size cap.

    Raises:
        LockTimeoutError: Another writer held the history lock too long.
        OSError: The file couldn't be rewritten.
    """
    history_file = state_dir / HISTORY_FILE_NAME
    if not history_file.exists():
        return
    with file_lock(_lock_file(state_dir)):
        _trim_locked(history_file, settings, now)


def read_runs(
    state_dir: Path, item_id: str | None = None, limit: int = DEFAULT_READ_LIMIT
) -> list[dict]:
    """The latest `limit` run records, oldest first, optionally for one item.

    A line that isn't a JSON object (a torn write after a crash) is skipped.
    """
    records = [
        record
        for record in _read_records(state_dir / HISTORY_FILE_NAME)
        if item_id is None or record.get("item_id") == item_id
    ]
    return records[-limit:] if limit > 0 else []


def _trim_locked(history_file: Path, settings: Settings, now: datetime) -> None:
    cutoff = now - timedelta(days=settings.history_max_age_days)
    lines = [
        json.dumps(record)
        for record in _read_records(history_file)
        if not _is_older(record, cutoff)
    ]
    # Drop the oldest lines until the rest (each plus its newline) fits the size cap.
    size = sum(len(line.encode("utf-8")) + 1 for line in lines)
    start = 0
    while start < len(lines) and size > settings.history_max_bytes:
        size -= len(lines[start].encode("utf-8")) + 1
        start += 1
    write_atomic(history_file, "".join(line + "\n" for line in lines[start:]))


def _is_older(record: dict, cutoff: datetime) -> bool:
    try:
        return datetime.fromisoformat(record["at"]) < cutoff
    except (KeyError, TypeError, ValueError):
        return True  # A record without a readable time can't be aged; drop it.


def _read_records(history_file: Path) -> list[dict]:
    try:
        text = history_file.read_text(encoding="utf-8")
    except FileNotFoundError:
        return []
    records = []
    for line in text.splitlines():
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if isinstance(record, dict):
            records.append(record)
    return records


def _lock_file(state_dir: Path) -> Path:
    return state_dir / f"{HISTORY_FILE_NAME}.lock"
