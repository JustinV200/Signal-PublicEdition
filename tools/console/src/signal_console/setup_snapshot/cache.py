"""The console's one cache of setup's status, task list and tool list (one per setup runner).

Readers never spawn a process while a snapshot is held (in memory or loaded from the saved
file). A read happens only when nothing is held, when a write left tools needing a re-read,
or in the background (timer, after a switch, Check again). One refresh runs at a time.
"""

import asyncio
import logging
import time
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

from signal_console.setup_cli import SetupRunner
from signal_console.setup_snapshot.bookkeeping import Bookkeeping
from signal_console.setup_snapshot.fold import fold_read
from signal_console.setup_snapshot.model import StatusSnapshot
from signal_console.setup_snapshot.persist import load_snapshot, save_snapshot
from signal_console.setup_snapshot.reads import (
    BACKGROUND_JOBS,
    FORCED_JOBS,
    read_list,
    read_snapshot,
)
from signal_console.setup_snapshot.rows import with_active
from signal_console.tool_switches import SetupFailed

LIST_FRESH_S = 60.0
# A reader re-reads at most this many times for writes that land while it waits.
MAX_READS = 3

log = logging.getLogger(__name__)


class StatusCache:
    """Holds the snapshot, applies the write-versus-read rules and saves it to a file."""

    def __init__(self, runner: SetupRunner) -> None:
        self._runner = runner
        self._snapshot: StatusSnapshot | None = None
        self._file: Path | None = None
        self._last_error: str | None = None
        self._book = Bookkeeping()
        self._refresh_lock = asyncio.Lock()
        self._tasks: set[asyncio.Task[None]] = set()  # strong refs: a task nobody holds can vanish
        self._list: tuple[float, list[dict[str, Any]]] | None = None
        self.switch_lock = asyncio.Lock()  # serializes Active switches

    def attach_file(self, path: Path) -> None:
        """Save to `path` from now on, and load what it holds when nothing is held yet."""
        self._file = path
        if self._snapshot is None:
            self._snapshot = load_snapshot(path)

    def peek(self) -> StatusSnapshot | None:
        """The held snapshot (never reads), or None."""
        return self._snapshot

    @property
    def last_error(self) -> str | None:
        """Why the last refresh failed, or None when it worked."""
        return self._last_error

    @property
    def is_refreshing(self) -> bool:
        """Whether a refresh is running now."""
        return self._refresh_lock.locked()

    async def snapshot(
        self, *, force: bool = False, tools: Sequence[str] | None = None
    ) -> StatusSnapshot:
        """The held snapshot; reads first only when forced, empty, or a write left tools dirty.

        Raises:
            SetupFailed: A forced read failed, or nothing is held and the read failed.
        """
        if force:
            return await self.refresh(tools, jobs=FORCED_JOBS)
        for _ in range(MAX_READS):
            if not self._pending()[0]:
                break
            try:
                await self.refresh(None, jobs=FORCED_JOBS, if_needed=True)
            except SetupFailed:
                if self._snapshot is None:
                    raise
                break  # a failed re-read keeps what is held (last_error says so)
        if self._snapshot is None:
            raise SetupFailed(self._last_error or "setup status can't be read")
        return self._snapshot

    def _pending(self) -> tuple[bool, list[str] | None]:
        """(a read is needed, which tools: None for all)."""
        if self._snapshot is None or self._book.all_dirty is not None:
            return True, None
        return bool(self._book.dirty), list(self._book.dirty)

    def invalidate(self, tools: Iterable[str] | None = None) -> None:
        """A write changed `tools` (None: any): readers wait for a re-read, and one starts."""
        named = list(tools) if tools else None
        self._book.touch(named, is_dirty=True)
        self._list = None
        self.refresh_soon(named)

    def patch_active(self, tools: Sequence[str], is_active: bool) -> StatusSnapshot | None:
        """Show `tools` as Active or not at once (a switch did it); None when nothing is held."""
        self._book.touch(tools, is_dirty=False)
        if self._snapshot is None:
            return None
        held = self._snapshot
        rows = with_active(held.rows, tools, is_active)
        self._snapshot = StatusSnapshot(rows, held.autostart, held.autostart_error, held.checked_at)
        self._save()
        return self._snapshot

    def refresh_soon(self, tools: Sequence[str] | None) -> None:
        """Refresh `tools` (None: all) in the background without waiting."""
        task = asyncio.create_task(self.refresh_quietly(tools))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def settled(self) -> None:
        """Wait for the background refreshes now running (for tests and a clean stop)."""
        await asyncio.gather(*self._tasks, return_exceptions=True)

    async def aclose(self) -> None:
        """Cancel the background refreshes and wait for them to end."""
        tasks = list(self._tasks)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    async def refresh_quietly(self, tools: Sequence[str] | None) -> None:
        """A background refresh: a failure is logged and kept in `last_error`, not raised."""
        try:
            await self.refresh(tools)
        except SetupFailed as error:
            log.warning("setup status refresh failed: %s", error)
        except Exception:  # e.g. OSError spawning uv: a background task must never end unhandled
            log.exception("setup status refresh crashed")

    async def refresh(
        self,
        tools: Sequence[str] | None = None,
        *,
        jobs: int = BACKGROUND_JOBS,
        if_needed: bool = False,
    ) -> StatusSnapshot:
        """Read status (all tools, or just `tools`) and fold it into the snapshot.

        One at a time. A write made while the read ran wins over the read (see bookkeeping).
        With `if_needed`, a read another caller already made is not repeated.

        Raises:
            SetupFailed: The read failed (the held snapshot, if any, is kept).
        """
        async with self._refresh_lock:
            if if_needed:
                needed, tools = self._pending()
                if not needed and self._snapshot is not None:
                    return self._snapshot
            if self._snapshot is None:
                tools = None  # a one-tool read must never become the whole snapshot
            started_at = self._book.generation
            try:
                fresh = await read_snapshot(self._runner, tools, jobs)
            except SetupFailed as error:
                self._last_error = str(error)
                raise
            self._last_error = None
            self._store(fresh, tools, started_at)
            assert self._snapshot is not None  # _store holds one when none was held
            return self._snapshot

    def _store(self, fresh: StatusSnapshot, tools: Sequence[str] | None, started_at: int) -> None:
        """Fold a read that began at generation `started_at` into the snapshot, and save."""
        folded = fold_read(self._snapshot, fresh, tools, started_at, self._book)
        if folded is not None:
            self._snapshot = folded
            self._book.clear_dirty(tools, started_at)
            self._save()

    def _save(self) -> None:
        if self._file is not None and self._snapshot is not None:
            save_snapshot(self._file, self._snapshot)

    async def list_rows(self, *, force: bool = False) -> list[dict[str, Any]]:
        """`setup list`'s rows, held for LIST_FRESH_S (only the setup wizard reads them).

        Raises:
            SetupFailed: setup list failed.
        """
        if not force and self._list and time.monotonic() - self._list[0] < LIST_FRESH_S:
            return self._list[1]
        rows = await read_list(self._runner)
        self._list = (time.monotonic(), rows)
        return rows
