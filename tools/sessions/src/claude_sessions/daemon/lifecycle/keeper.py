"""MainKeeper: keeps main up while the daemon runs, restarting it when its CLI dies (spec 7.1).

The main_keeper background service (daemon/background/main_keeper.py) feeds it
every bus event and installs it, so the ensure_main and restart ops can reset
its count.
- When main's CLI dies (an `error` state, then the agent closed), main is
  restarted (restart.py) and a "main restarted" note is published.
- After Settings.main_restart_limit restarts within main_restart_window_s it
  gives up: main is set `stopped`, with a note, until ensure_main starts it.
- At daemon start, a main left stopped by the last daemon is started again.
- Only main is kept. Managers show `error` until the `restart` op, and an
  adopted session still open elsewhere is never restarted here.
"""

import asyncio
import logging
import time
from collections import deque
from typing import TYPE_CHECKING, Any

from claude_sessions.config import Settings
from claude_sessions.daemon.events import EventBus
from claude_sessions.daemon.lifecycle.restart import restart_agent
from claude_sessions.daemon.session import AgentRole, SessionError, SessionState
from claude_sessions.models import ModelRefused

if TYPE_CHECKING:
    from claude_sessions.daemon.manager import SessionManager

logger = logging.getLogger(__name__)

NOTE_PRIORITY = "normal"
RESTARTED_NOTE = "Main restarted after its process exited."
STARTED_NOTE = "Main started again with the daemon."
_running: "MainKeeper | None" = None


class MainKeeper:
    """Restarts one daemon's main when it crashes, up to the restart limit."""

    def __init__(self, bus: EventBus, manager: "SessionManager", settings: Settings) -> None:
        """Keep manager's main up.

        Args:
            bus: The event bus (notes are published on it).
            manager: The daemon's agents.
            settings: The restart limit and its window.
        """
        self._bus = bus
        self._manager = manager
        self._settings = settings
        # When each recent restart was made (time.monotonic), oldest first.
        self._restarts: deque[float] = deque()
        self._is_recovering = False
        self._tasks: set[asyncio.Task[None]] = set()

    def handle(self, event: dict[str, Any]) -> None:
        """React to one bus event: main entering `error` may mean its CLI died.

        Args:
            event: A bus event, as EventBus.publish stamped it.
        """
        if event["type"] != "state" or event["state"] != SessionState.ERROR.value:
            return
        if self._is_recovering or self._main_id() != event["agent"]:
            return
        self._is_recovering = True
        self._spawn(self._recover(event["agent"]))

    def start_main_if_down(self) -> None:
        """Start main again when the daemon starts with main stopped (it was live before)."""
        main_id = self._main_id()
        if main_id is not None and not self._manager.session(main_id).is_live:
            self._spawn(self._start_at_boot(main_id))

    def reset(self) -> None:
        """Forget past restarts, so a given-up main gets the full limit again (ensure_main)."""
        self._restarts.clear()

    async def _recover(self, main_id: str) -> None:
        """Restart main once its CLI is closed, or give up when the limit is reached."""
        try:
            session = self._manager.session(main_id)
            await session.wait_closed()
            # Still live: a failed turn, not a dead CLI. Stopped: someone stopped it on purpose.
            while not session.is_live and session.record.state is SessionState.ERROR:
                if self._is_spent():
                    self._give_up(main_id)
                    return
                self._restarts.append(time.monotonic())
                if await self._try_restart(main_id, RESTARTED_NOTE):
                    return
        finally:
            self._is_recovering = False

    async def _start_at_boot(self, main_id: str) -> None:
        """Start a main the last daemon left running; failures are logged and noted."""
        await self._try_restart(main_id, STARTED_NOTE)

    async def _try_restart(self, main_id: str, note: str) -> bool:
        """Restart main and publish note; False when a failure is worth another try."""
        try:
            await restart_agent(self._manager, main_id)
        except SessionError as error:
            if self._manager.session(main_id).is_live:
                return True  # ensure_main or the restart op got there first.
            if isinstance(error.__cause__, ModelRefused):
                self._stop_refused(main_id, error)
                return True  # Retrying can't change the owner's settings.
            logger.error("Couldn't restart main %s: %s", main_id, error)
            self._note(main_id, f"Couldn't restart main: {error}")
            return False
        logger.info("Restarted main %s", main_id)
        self._note(main_id, note)
        return True

    def _stop_refused(self, main_id: str, error: SessionError) -> None:
        """Leave main stopped because the rules refuse its model, and say why."""
        logger.error("Couldn't restart main %s: %s", main_id, error)
        self._manager.session(main_id).set_state(SessionState.STOPPED)
        self._note(main_id, f"Main stopped: {error} Press Start or send a message to try again.")

    def _is_spent(self) -> bool:
        """True when the restarts within the window have reached the limit."""
        cutoff = time.monotonic() - self._settings.main_restart_window_s
        while self._restarts and self._restarts[0] < cutoff:
            self._restarts.popleft()
        return len(self._restarts) >= self._settings.main_restart_limit

    def _give_up(self, main_id: str) -> None:
        """Leave main stopped and say so; ensure_main (the Start button) tries again."""
        settings = self._settings
        logger.error("Main %s keeps crashing; the keeper gave up", main_id)
        self._manager.session(main_id).set_state(SessionState.STOPPED)
        minutes = settings.main_restart_window_s / 60
        self._note(
            main_id,
            f"Main stopped: it crashed after {settings.main_restart_limit} restarts in "
            f"{minutes:g} minutes. Press Start or send a message to try again.",
        )

    def _main_id(self) -> str | None:
        """Main's agent id, or None before it exists."""
        roles = ((s["id"], s["role"]) for s in self._manager.list())
        return next((agent_id for agent_id, role in roles if role == AgentRole.MAIN.value), None)

    def _note(self, main_id: str, text: str) -> None:
        """Publish a chat note on main."""
        self._bus.publish(main_id, None, "note", {"text": text, "priority": NOTE_PRIORITY})

    def _spawn(self, work: Any) -> None:
        """Run work in the background, keeping a reference until it ends."""
        task = asyncio.create_task(work, name="main-keeper")
        self._tasks.add(task)
        task.add_done_callback(self._finish)

    def _finish(self, task: asyncio.Task[None]) -> None:
        """Forget a finished task; an unexpected failure is logged, never swallowed."""
        self._tasks.discard(task)
        if not task.cancelled() and task.exception() is not None:
            logger.error("Main's keeper failed", exc_info=task.exception())


def install_main_keeper(keeper: MainKeeper | None) -> None:
    """Make keeper the one ensure_main and restart reset (None: the keeper stopped).

    Args:
        keeper: The running keeper, or None.
    """
    global _running
    _running = keeper


def reset_main_restarts() -> None:
    """Reset the running keeper's restart count; does nothing when no keeper runs."""
    if _running is not None:
        _running.reset()
