"""PrivateStore: private agents' records, in `<state>/private-agents.json`.

A file of their own, so nothing that reads agents.json (an older daemon after a rollback,
`sessions land`) ever sees one. Written owner-only. An unreadable file is moved aside and
never merged with the other.
"""

import json
import logging
import os
import time
from collections.abc import Iterable
from dataclasses import asdict
from pathlib import Path

from claude_sessions.daemon.session.private.job import PrivateJob
from claude_sessions.daemon.session.record import SessionRecord
from claude_sessions.daemon.session.saved import needs_owner_key, replace_file, write_copy

logger = logging.getLogger(__name__)

FILE_VERSION = 1
OWNER_ONLY_FILE = 0o600
# Beside each agent's saved record: the NOT_SAVED fields a private one must keep.
_EXTRA_FIELDS = ("owner_request", "model_why", "needs_owner_at")


class PrivateStore:
    """Loads and saves every private record as one JSON file, however many there are."""

    def __init__(self, path: Path) -> None:
        """Use the file at path; its folder is created on the first save."""
        self._path = path

    def load(self, *, is_read_only: bool = False) -> list[SessionRecord]:
        """Every record; [] when there is no file or it can't be read (then moved aside)."""
        try:
            content = self._path.read_bytes()
        except FileNotFoundError:
            return []
        try:
            entries = json.loads(content.decode("utf-8"))["agents"]
            if not isinstance(entries, list):
                raise ValueError("no list of agents")
        except (ValueError, KeyError, TypeError):
            logger.error("Can't read the private agents file")
            if not is_read_only:
                aside = f"{self._path.name}.corrupt-{int(time.time())}"
                os.replace(self._path, self._path.with_name(aside))
            return []
        records = [record for entry in entries if (record := _record_or_none(entry)) is not None]
        if len(records) < len(entries) and not is_read_only:
            write_copy(self._path, content).chmod(OWNER_ONLY_FILE)
        return records

    def save(self, records: Iterable[SessionRecord]) -> None:
        """Replace the file. With no private record ever made, no file is made.

        Raises:
            OSError: The file couldn't be written.
        """
        records = list(records)
        if not records and not self._path.exists():
            return
        payload = {"version": FILE_VERSION, "agents": [_entry(record) for record in records]}
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = self._path.with_name(self._path.name + ".tmp")
        temp_path.unlink(missing_ok=True)
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
        with os.fdopen(os.open(temp_path, flags, OWNER_ONLY_FILE), "w", encoding="utf-8") as file:
            file.write(json.dumps(payload, separators=(",", ":"), ensure_ascii=True))
        replace_file(temp_path, self._path)


def _entry(record: SessionRecord) -> dict:
    extra = {name: getattr(record, name) for name in _EXTRA_FIELDS}
    return {**record.to_json(), **extra, "private": asdict(record.private)}


def _record_or_none(entry: object) -> SessionRecord | None:
    """One record, or None (with a warning that names nothing in it) when it is malformed."""
    try:
        data = dict(entry)
        job = PrivateJob.from_json(data.pop("private", None))
        raised_at = data.pop(needs_owner_key(data, "_at"), None)
        extra = {name: data.pop(name, None) for name in _EXTRA_FIELDS}
        extra["needs_owner_at"] = raised_at
        record = SessionRecord.from_json(data)
    except (ValueError, TypeError):
        logger.warning("Skipping a bad record in the private agents file")
        return None
    record.private = job
    for name, value in extra.items():
        setattr(record, name, value)
    return record
