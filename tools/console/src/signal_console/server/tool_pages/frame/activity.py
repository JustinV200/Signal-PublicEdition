"""A tool page's Recent activity: one small JSON-lines file per tool under .state/activity/.

Each row is `{at, kind, text, tags?}`; `tags` are short labels a page may filter by.
The log keeps the newest KEEP_ROWS rows, pages back by time, and is safe to feed text from
tools and agents: the tool id must be a registry id (no path tricks), and the text has
control and bidirectional characters stripped and is cut short. A write that fails is
logged, never raised: activity is a nicety.
"""

import json
import logging
import os
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from signal_console.setup_cli import check_registry_id

ACTIVITY_DIR = "activity"
KEEP_ROWS = 200
MAX_TEXT_CHARS = 300
MAX_TAG_CHARS = 80
PAGE_ROWS = 20
# Rewrite the file down to KEEP_ROWS once it reaches this many lines.
COMPACT_AT_LINES = 2 * KEEP_ROWS
# C0, DEL and C1 controls, and the bidirectional marks and overrides that can reorder text.
_UNSAFE = re.compile(r"[\x00-\x1f\x7f-\x9f‎‏‪-‮⁦-⁩؜]")

log = logging.getLogger(__name__)


def now_iso() -> str:
    """The current UTC time as a row's `at` (fixed width, so rows sort as text)."""
    return _iso(datetime.now(UTC))


def _iso(moment: datetime) -> str:
    return moment.isoformat(timespec="milliseconds")


def _row(at: str, kind: str, text: str) -> dict[str, Any]:
    return {"at": at, "kind": kind, "text": clean_text(text)}


class ActivityLog:
    """The activity files in one folder."""

    def __init__(self, folder: Path) -> None:
        """`folder` is .state/activity; it is made on the first write."""
        self._folder = folder

    def append(
        self,
        tool: str,
        kind: str,
        text: str,
        at: str | None = None,
        tags: dict[str, str] | None = None,
    ) -> None:
        """Add a row for `tool`.

        Args:
            tool: A registry tool id.
            kind: The row's short label (`saved`, `sent`, ...).
            text: What happened; cleaned and cut here.
            at: The row's ISO time; now when omitted.
            tags: Short labels a page may filter rows by, e.g.
                `{"account": "personal", "direction": "in"}`; cleaned like the text.

        Raises:
            ValueError: `tool` isn't a registry tool id.
        """
        path = self._path(tool)
        row = _row(at or now_iso(), kind, text)
        clean_tags = {
            key: clean_text(value, MAX_TAG_CHARS)
            for key, value in (tags or {}).items()
            if isinstance(value, str)
        }
        if clean_tags:
            row["tags"] = clean_tags
        self._add(tool, path, [row])

    def append_many(self, tool: str, entries: list[tuple[str, str]]) -> None:
        """Add a (kind, text) row per entry for `tool`, in one write.

        Each row gets its own millisecond, the last one now, so a batch reads in its own order.

        Raises:
            ValueError: `tool` isn't a registry tool id.
        """
        path = self._path(tool)
        if not entries:
            return
        first = datetime.now(UTC) - timedelta(milliseconds=len(entries) - 1)
        rows = [
            _row(_iso(first + timedelta(milliseconds=index)), kind, text)
            for index, (kind, text) in enumerate(entries)
        ]
        self._add(tool, path, rows)

    def _add(self, tool: str, path: Path, added: list[dict[str, Any]]) -> None:
        """Write `added` after the file's rows; a failure is logged, never raised."""
        try:
            self._folder.mkdir(parents=True, exist_ok=True)
            # Counted from the file each time (a few hundred small lines at most), so
            # several ActivityLog objects on one folder agree.
            rows = self._rows(path)
            if len(rows) + len(added) >= COMPACT_AT_LINES:
                self._rewrite(path, [*rows, *added][-KEEP_ROWS:])
            else:
                with path.open("a", encoding="utf-8") as handle:
                    handle.write("".join(json.dumps(row) + "\n" for row in added))
        except OSError as error:
            log.warning("couldn't save activity for %s: %s", tool, error)

    def read(
        self, tool: str, before: str | None = None, limit: int = PAGE_ROWS
    ) -> tuple[list[dict[str, Any]], bool]:
        """The newest rows first (by `at`), strictly older than `before` when given.

        A page also takes every further row with the same `at` as its last one, so it can
        be longer than `limit`, and paging by that `at` never skips a row.

        Returns:
            (the page's rows, whether older rows remain).

        Raises:
            ValueError: `tool` isn't a registry tool id.
        """
        # By time, not file order: a batch's stamps can reach back past an earlier row.
        newest_first = reversed(sorted(self._rows(self._path(tool)), key=lambda row: row["at"]))
        rows = [row for row in newest_first if before is None or row["at"] < before]
        end = limit
        while 0 < end < len(rows) and rows[end]["at"] == rows[end - 1]["at"]:
            end += 1
        return rows[:end], len(rows) > end

    def _path(self, tool: str) -> Path:
        """The tool's file; the id is checked first so it can't leave the folder."""
        check_registry_id({"tool": tool}, "tool")  # SetupRequestError is a ValueError
        return self._folder / f"{tool}.jsonl"

    @staticmethod
    def _rows(path: Path) -> list[dict[str, Any]]:
        """The file's rows, oldest first; a missing file is empty, a bad line is skipped."""
        try:
            # A damaged byte spoils its own line, never the whole log.
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except FileNotFoundError:
            return []
        rows = []
        for line in lines:
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict) and isinstance(row.get("at"), str):
                rows.append(row)
        return rows

    @staticmethod
    def _rewrite(path: Path, rows: list[dict[str, Any]]) -> None:
        """Replace the file with `rows` (a temp file, then os.replace, so it never half-writes)."""
        temp = path.with_suffix(".tmp")
        temp.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
        os.replace(temp, path)


class ToolActivity:
    """One tool's log, as a provider sees it: it can only add rows for its own tool."""

    def __init__(self, activity_log: ActivityLog, tool: str) -> None:
        self._log, self._tool = activity_log, tool

    def record(self, kind: str, text: str, tags: dict[str, str] | None = None) -> None:
        """Add a row for this tool, stamped now; `tags` as in `ActivityLog.append`."""
        self._log.append(self._tool, kind, text, tags=tags)

    def record_many(self, entries: list[tuple[str, str]]) -> None:
        """Add a (kind, text) row per entry for this tool, as `ActivityLog.append_many`."""
        self._log.append_many(self._tool, entries)


def clean_text(text: str, limit: int = MAX_TEXT_CHARS) -> str:
    """`text` without control or bidirectional characters, cut to `limit` characters."""
    return _UNSAFE.sub("", text)[:limit]
