"""Mirror the sessions daemon's manager tasks into tasks.json (plan D3).

The daemon's `tasks` op has no event, so this polls it. Each good reply replaces
the rows tagged source "agents" (signal_tasks.mirror_source). TasksFeed then
sees the file change and publishes it, and the whiteboard grid reads the same
file. Every row goes through `task_marks.board_row` first, so a room-marked
agent's text never reaches the file.

At start, run() once drops the stored "agents" rows, which an older console may
have written without looking at the mark, and the rows the removed
`console tasks set` left (source ""), so tasks.json is only the daemon's mirror
(m2 D6). A failed poll later on keeps the rows this console stored itself, as
those were already checked, so a daemon restart doesn't blank the page.
"""

import asyncio
import logging
from datetime import datetime
from pathlib import Path
from typing import Any

from signal_tasks import mirror_source

from signal_console.agents.client import DaemonClient, DaemonError
from signal_console.server.routes.controls.agents import AGENT_ID_PATTERN
from signal_console.server.task_marks import board_row

SOURCE = "agents"
MANUAL_SOURCE = ""  # rows the removed `console tasks set` wrote
POLL_S = 12.0
# The daemon's lists, in the order they are mirrored.
_GROUPS = ("active", "queued", "done")

log = logging.getLogger(__name__)


class AgentTasksMirror:
    """Polls the daemon's `tasks` op and mirrors the result into tasks.json."""

    def __init__(self, client: DaemonClient, tasks_path: Path) -> None:
        """Set up; nothing is polled until run() or poll_once()."""
        self._client = client
        self._tasks_path = tasks_path

    async def run(self) -> None:
        """Drop the rows stored before this start, then poll forever; no failure ends the loop."""
        try:
            await self.drop_stale_rows()
        except Exception:
            log.exception("couldn't drop old tasks")
        while True:
            try:
                await self.poll_once()
            except DaemonError as error:
                log.info("agent tasks not updated: %s", error.public_text())
            except Exception:
                log.exception("agent tasks poll failed")
            await asyncio.sleep(POLL_S)

    async def drop_stale_rows(self) -> None:
        """Remove the stored agent rows and hand-set rows (source ""); other sources' rows stay.

        Only for the start: a failed poll must not do this.

        Raises:
            StateFileError: tasks.json couldn't be locked, read or written.
        """
        now = datetime.now().astimezone()
        for source in (SOURCE, MANUAL_SOURCE):
            await asyncio.to_thread(mirror_source, self._tasks_path, source, [], now)

    async def poll_once(self) -> None:
        """Ask the daemon once and replace the agent rows.

        Raises:
            DaemonError: The daemon couldn't be reached (the old rows stay).
        """
        reply = await self._client.call("tasks")
        rows = _rows(reply)
        now = datetime.now().astimezone()
        # File I/O under a lock: off the event loop.
        await asyncio.to_thread(mirror_source, self._tasks_path, SOURCE, rows, now)


def _rows(reply: Any) -> list[dict[str, Any]]:
    """The reply's tasks as the rows tasks.json may hold (task_marks.board_row).

    A task without a well-formed agent id is dropped: its id is shown as its name.
    """
    if not isinstance(reply, dict):
        raise DaemonError("the sessions daemon sent a bad tasks reply")
    rows = []
    for group in _GROUPS:
        for task in reply.get(group) or []:
            agent_id = task.get("id") if isinstance(task, dict) else None
            if isinstance(agent_id, str) and AGENT_ID_PATTERN.fullmatch(agent_id):
                rows.append(board_row(task))
    return rows
