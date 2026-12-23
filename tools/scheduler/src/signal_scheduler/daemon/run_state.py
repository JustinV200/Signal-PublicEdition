"""RunState: the daemon's memory of runs, in `.state/runs.json` (only the daemon writes it).

Per item: the time up to which its slots are handled ("slot"), when it last ran, how many
times it has run, its runs in the last hour, the "done for good" skip already logged
("finished") and, for an event item, its watch memory ("watch": last poll, the poll's
memory, the event keys already seen), how many runs in a row failed ("failures") and
whether the heads-up about that was delivered ("failures_told"); plus every run in the
last hour across items, for the global cap. Only the single running daemon (it holds
`daemon.lock`) reads or writes the file, so it needs no lock of its own.

  {"items": {"s-1a2b3c4d": {"slot": ISO, "last_ran": ISO, "runs": 3, "recent": [ISO]}},
   "recent": [ISO, ...]}
"""

import json
import logging
from datetime import datetime, timedelta
from pathlib import Path

from signal_scheduler.guards import RunCounts
from signal_scheduler.store import write_atomic

log = logging.getLogger(__name__)

RUNS_FILE_NAME = "runs.json"
CAP_WINDOW = timedelta(hours=1)


class RunState:
    """The daemon's run memory, loaded once and saved after each change."""

    def __init__(self, state_dir: Path) -> None:
        """Load `.state/runs.json`; a missing or unreadable file starts empty (logged)."""
        self._file = state_dir / RUNS_FILE_NAME
        self._items: dict[str, dict] = {}
        self._recent: list[str] = []
        self._load()

    def slot(self, item_id: str) -> datetime | None:
        """The time up to which this item's slots are handled, or None if never."""
        return _parse(self._items.get(item_id, {}).get("slot"))

    def set_slot(self, item_id: str, when: datetime) -> None:
        """Mark every slot of this item up to `when` handled."""
        self._items.setdefault(item_id, {})["slot"] = when.isoformat()

    def finished(self, item_id: str) -> str | None:
        """The "done for good" skip already logged for this item, or None."""
        return self._items.get(item_id, {}).get("finished")

    def set_finished(self, item_id: str, reason: str) -> None:
        """Remember that this item's "done for good" skip was logged."""
        self._items.setdefault(item_id, {})["finished"] = reason

    def watch(self, item_id: str) -> dict:
        """This event item's watch memory: {"checked_at": ISO, "memory": {...} (its last
        poll's), "seen": [event keys, newest last]}; {} if it has none yet."""
        found = self._items.get(item_id, {}).get("watch")
        return found if isinstance(found, dict) else {}

    def set_watch(self, item_id: str, watch: dict) -> None:
        """Replace this event item's watch memory (JSON-able)."""
        self._items.setdefault(item_id, {})["watch"] = watch

    def record_end(self, item_id: str, is_ok: bool) -> int:
        """Note how a run ended.

        Returns:
            The failed runs in a row, this one included; 0 after a success, which also
            forgets that a heads-up was sent.
        """
        entry = self._items.setdefault(item_id, {})
        if is_ok:
            entry.pop("failures", None)
            entry.pop("failures_told", None)
            return 0
        entry["failures"] = entry.get("failures", 0) + 1
        return entry["failures"]

    def is_failure_told(self, item_id: str) -> bool:
        """True when this run of failures already reached the owner."""
        return bool(self._items.get(item_id, {}).get("failures_told"))

    def set_failure_told(self, item_id: str) -> None:
        """Remember that this run of failures reached the owner."""
        self._items.setdefault(item_id, {})["failures_told"] = True

    def record_run(self, item_id: str | None, now: datetime) -> None:
        """Count one run at `now` (item_id None: a test run, counted only globally)."""
        self._recent = _within_hour([*self._recent, now.isoformat()], now)
        if item_id is None:
            return
        entry = self._items.setdefault(item_id, {})
        entry["last_ran"] = now.isoformat()
        entry["runs"] = entry.get("runs", 0) + 1
        entry["recent"] = _within_hour([*entry.get("recent", []), now.isoformat()], now)

    def counts(self, item_id: str | None, now: datetime) -> RunCounts:
        """What the guards need about past runs, as of `now`."""
        entry = self._items.get(item_id, {}) if item_id else {}
        return RunCounts(
            item_last_hour=len(_within_hour(entry.get("recent", []), now)),
            all_last_hour=len(_within_hour(self._recent, now)),
            last_ran=_parse(entry.get("last_ran")),
            total=entry.get("runs", 0),
        )

    def keep_only(self, item_ids: set[str]) -> None:
        """Forget items that are no longer in the store."""
        self._items = {key: value for key, value in self._items.items() if key in item_ids}

    def save(self) -> None:
        """Write the memory atomically.

        Raises:
            OSError: The file couldn't be written.
        """
        write_atomic(self._file, json.dumps({"items": self._items, "recent": self._recent}))

    def _load(self) -> None:
        try:
            data = json.loads(self._file.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return
        except (OSError, ValueError) as error:
            log.warning("starting with no run memory: %s is unreadable (%s)", self._file, error)
            return
        is_usable = (
            isinstance(data, dict)
            and isinstance(data.get("items"), dict)
            and isinstance(data.get("recent"), list)
        )
        if not is_usable:
            log.warning("starting with no run memory: %s has the wrong shape", self._file)
            return
        items = data["items"].items()
        self._items = {key: value for key, value in items if isinstance(value, dict)}
        self._recent = [stamp for stamp in data["recent"] if isinstance(stamp, str)]


def _within_hour(stamps: list[str], now: datetime) -> list[str]:
    """The stamps less than an hour before `now` (unreadable ones dropped)."""
    kept = []
    for stamp in stamps:
        moment = _parse(stamp)
        if moment is not None and now - moment < CAP_WINDOW:
            kept.append(stamp)
    return kept


def _parse(stamp: object) -> datetime | None:
    if not isinstance(stamp, str):
        return None
    try:
        return datetime.fromisoformat(stamp)
    except ValueError:
        return None
