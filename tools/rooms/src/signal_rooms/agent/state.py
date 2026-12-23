"""`<state_dir>/rooms/<id>/agent.json`: the asks this PC took, its run ids and the hourly spends.

Part of agent/. Every change is on disk before the method returns, so a crash can't lose a run id.
Rows are never pruned, so no clock or log change can run an ask twice. A damaged file is never
overwritten: that room runs nothing until a person looks.
"""

import contextlib
import json
import logging
import threading
import uuid
from collections.abc import Mapping
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

from signal_rooms.agent.rules import HOUR_S, Spend
from signal_rooms.checks import is_hex, is_int
from signal_rooms.owner_only import read_text, write_json_atomic
from signal_rooms.paths import room_state_dir

logger = logging.getLogger(__name__)

AGENT_FILE_NAME = "agent.json"
VERSION = 1
RUN_ID_CHARS = 32
ROW_STATES = ("waiting", "running", "stopping", "done")
_FILE_KEYS = {"v", "asks", "spent", "thread_pct", "last_error"}
_ROW_KEYS = {"asker", "at", "run", "state", "policy"}


@dataclass(frozen=True)
class Row:
    """One ask this PC took: who asked, when we took it, our run id and where the run is."""

    asker: str
    at: int
    run: str
    state: str
    policy: Mapping[str, Any] | None = None


@dataclass(frozen=True)
class _Data:
    asks: Mapping[str, Row]
    spent: tuple[Spend, ...] = ()
    thread_pct: int | None = None
    last_error: str | None = None


def _parse(data: Any) -> _Data:
    """The file's content.

    Raises:
        ValueError: any part has the wrong shape.
    """
    if not isinstance(data, dict) or set(data) != _FILE_KEYS or data["v"] != VERSION:
        raise ValueError("wrong keys or version")
    rows, spent = {}, []
    if not isinstance(data["asks"], dict) or not isinstance(data["spent"], list):
        raise ValueError("asks and spent have the wrong type")
    for ask, row in data["asks"].items():
        if not is_hex(ask) or not isinstance(row, dict) or set(row) != _ROW_KEYS:
            raise ValueError("a bad row")
        if not (
            is_hex(row["asker"])
            and is_int(row["at"])
            and is_hex(row["run"], RUN_ID_CHARS)
            and row["state"] in ROW_STATES
            and (row["policy"] is None or isinstance(row["policy"], dict))
        ):
            raise ValueError("a bad row value")
        rows[ask] = Row(**row)
    for spend in data["spent"]:
        if not isinstance(spend, dict) or set(spend) != {"asker", "at"}:
            raise ValueError("a bad spend")
        if not is_hex(spend["asker"]) or not is_int(spend["at"]):
            raise ValueError("a bad spend value")
        spent.append(Spend(**spend))
    pct, error = data["thread_pct"], data["last_error"]
    if not (pct is None or is_int(pct)) or not (error is None or isinstance(error, str)):
        raise ValueError("a bad thread_pct or last_error")
    return _Data(rows, tuple(spent), pct, error)


class AgentState:
    """One room's agent file, in memory and on disk. One lock guards it."""

    def __init__(self, state_dir: Path, room_id: str) -> None:
        """Read the file; missing means empty. An unreadable one sets `broken`."""
        self._path = room_state_dir(state_dir, room_id) / AGENT_FILE_NAME
        self._lock = threading.Lock()
        self._data = _Data({})
        self.broken = False
        try:
            self._data = _parse(json.loads(read_text(self._path)))
        except FileNotFoundError:
            pass
        except (OSError, ValueError) as error:
            logger.warning("agent: can't read %s: %s", self._path, error)
            self.broken = True

    def _save(self, data: _Data) -> None:
        """Write `data`, then keep it. A failed write changes nothing and raises. The caller
        holds the lock."""
        if self.broken:
            raise OSError("the room's agent file is damaged; it is never overwritten")
        # shortcut: about 150 bytes per ask, rewritten whole; move done rows to an append-only
        # file past ~10,000.
        write_json_atomic(
            self._path,
            {
                "v": VERSION,
                "asks": {ask: asdict(row) for ask, row in data.asks.items()},
                "spent": [asdict(s) for s in data.spent],
                "thread_pct": data.thread_pct,
                "last_error": data.last_error,
            },
        )
        self._data = data

    def take(self, ask: str, asker: str, now: int, spend: bool) -> None:
        """Save a new waiting row with a fresh run id and, for another member, its spend."""
        with self._lock:
            row = Row(asker, now, uuid.uuid4().hex, "waiting")
            spent = self._data.spent + ((Spend(asker, now),) if spend else ())
            self._save(replace(self._data, asks={**self._data.asks, ask: row}, spent=spent))

    def set(self, ask: str, **changes: Any) -> None:
        """Change a row's `state` or `policy`."""
        with self._lock:
            row = replace(self._data.asks[ask], **changes)
            self._save(replace(self._data, asks={**self._data.asks, ask: row}))

    def spend(self, asker: str, now: int) -> None:
        """Count a run that has no row (run_read_only)."""
        with self._lock:
            self._save(replace(self._data, spent=self._data.spent + (Spend(asker, now),)))

    def clamp(self, now: int) -> None:
        """Move spends dated ahead to `now` and drop those over an hour old."""
        with self._lock:
            spent = tuple(
                Spend(s.asker, min(s.at, now))
                for s in self._data.spent
                if min(s.at, now) > now - HOUR_S
            )
            if spent != self._data.spent:
                self._save(replace(self._data, spent=spent))

    def note(self, *, thread_pct: int | None = None, error: str | None = None) -> None:
        """Keep the last run's thread use and the last error ("" clears it). None leaves a
        value as it is."""
        with self._lock:
            new = self._data
            if thread_pct is not None:
                new = replace(new, thread_pct=thread_pct)
            if error is not None:
                new = replace(new, last_error=error or None)
            if new != self._data:
                self._save(new)

    def retire(self) -> None:
        """The room was forgotten: empty the file and never write it again."""
        with self._lock:
            if not self.broken:
                with contextlib.suppress(OSError):
                    self._save(_Data({}))
            self.broken = True
            self._data = _Data({})

    def rows(self) -> dict[str, Row]:
        """Every row, oldest first."""
        with self._lock:
            return dict(self._data.asks)

    def unfinished(self) -> tuple[str, ...]:
        """The asker of each row that isn't done."""
        with self._lock:
            return tuple(r.asker for r in self._data.asks.values() if r.state != "done")

    def spent(self) -> tuple[Spend, ...]:
        """The recorded spends."""
        with self._lock:
            return self._data.spent

    @property
    def thread_pct(self) -> int | None:
        return self._data.thread_pct

    @property
    def last_error(self) -> str | None:
        return self._data.last_error
