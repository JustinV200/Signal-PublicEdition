"""Poll the voice hub and the whiteboard; publish `state` on change.

The state carries the owner's `away` block too (signal_console.away: here,
away or asleep; null while the brief's state can't be read), for the title
row, and the model strip's files (signal_console.models): the settings'
next-session pick and voice's pick. Main and the agents' state come from the
sessions daemon's tree instead (agents.bridge). The state also carries
`openCommand` (open_hint), which the page shows while the server is down, and
`appearance`, the PC page's saved look, so an open page follows a change made elsewhere.

Also tails the hub's log every POLL_S for its phase and the voice feed (see
hub_feed). With no page listening, the rest is re-read only every IDLE_POLL_S
(a page that connects gets a fresh snapshot anyway). A hub process that is
alive but not listening yet reads as running in phase "starting", so Stop
works while it loads (or if it hangs). The whiteboard daemon
logs every request, so it's only polled while a page is listening, every
BOARD_POLL_S, and when /api/state or a board action needs fresh saves.
"""

import asyncio
import logging
import math
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import aiohttp
from signal_brief import BriefLogError, BriefPaths

from signal_console.appearance import APPEARANCE_FILE, load_appearance
from signal_console.away import away_payload
from signal_console.hub import find_console_hub, find_hub
from signal_console.models import ModelFiles, models_state
from signal_console.open_hint import open_command
from signal_console.server.events import EventHub
from signal_console.server.hub_feed import HubFeed
from signal_console.status import BoardStatus, is_hub_listening, read_board_status

POLL_S = 1.0
IDLE_POLL_S = 5.0
STARTING_PHASE = "starting"
BOARD_POLL_S = 10.0

log = logging.getLogger(__name__)


class StatusWatcher:
    """Keeps the console's /api/state current and feeds hub output into the event feed."""

    def __init__(
        self,
        events: EventHub,
        state_dir: Path,
        session: aiohttp.ClientSession,
        *,
        model_files: ModelFiles,
        brief_paths: BriefPaths,
    ) -> None:
        """Set up; nothing is read until refresh() or run(). Tests pass their own file paths."""
        self._events = events
        self._model_files = model_files
        self._brief_paths = brief_paths
        # The owner's away block, re-read each refresh; None until then or while unreadable.
        self._away: dict[str, Any] | None = None
        self._state_dir = state_dir
        self._session = session
        self._feed = HubFeed(events, state_dir)
        self._refreshed_at = -math.inf
        self._voice: dict[str, Any] = {"running": False, "phase": "off", "startedBy": None}
        self._boards = BoardStatus()
        self._boards_read_at = -math.inf
        self._last_state: dict[str, Any] | None = None

    async def run(self) -> None:
        """Poll forever (until cancelled), logging and riding out any failed round."""
        while True:
            try:
                is_watched = self._events.listener_count > 0
                if is_watched or time.monotonic() - self._refreshed_at >= IDLE_POLL_S:
                    await self.refresh(read_boards=is_watched)
                else:
                    self._feed.read()  # The voice history stays complete with no page open.
            except Exception:
                log.exception("console status poll failed")
            await asyncio.sleep(POLL_S)

    async def refresh(self, *, read_boards: bool) -> None:
        """Re-read everything (the boards only if asked and due) and publish any change."""
        self._refreshed_at = time.monotonic()
        self._feed.read()
        self._voice = await self._read_voice()
        # In a thread: an expired away mode is ended under the brief's lock (up to 2 s).
        self._away = await asyncio.to_thread(self._read_away)
        if read_boards and time.monotonic() - self._boards_read_at >= BOARD_POLL_S:
            await self._read_boards()
        self._publish_if_changed()

    async def snapshot(self) -> dict[str, Any]:
        """The current state, freshly read (the /api/state body)."""
        await self.refresh(read_boards=True)
        return self._build_state()

    async def saves(self) -> dict[str, str | None]:
        """The whiteboard saves that exist now (read fresh), each name mapped to its refresher."""
        await self._read_boards()
        self._publish_if_changed()
        return {str(save["name"]): save.get("refresher") for save in self._boards.saves}

    def voice_status(self) -> dict[str, Any]:
        """The voice hub's state (IDLE_POLL_S old at most, POLL_S if watched)."""
        return dict(self._voice)

    def _build_state(self) -> dict[str, Any]:
        board = {
            "saves": self._boards.saves,
            "view": self._boards.view,
            "itemCount": self._boards.item_count,
            "online": self._boards.online,
            "pagesConnected": self._boards.pages_connected,
            "camera": self._boards.camera,
            "calibrated": self._boards.calibrated,
            "fitted": self._boards.fitted,
            "stage": self._boards.stage,
            "error": self._boards.error,
        }
        return {
            "voice": self._voice,
            "board": board,
            "models": models_state(self._model_files),
            "away": self._away,
            # The page caches it to show while the server is down (no secret in it).
            "openCommand": open_command(),
            "appearance": load_appearance(self._state_dir / APPEARANCE_FILE),
        }

    def _publish_if_changed(self) -> None:
        state = self._build_state()
        if state != self._last_state:
            self._last_state = state
            self._events.publish("state", state)

    async def _read_voice(self) -> dict[str, Any]:
        is_listening = await is_hub_listening()
        if find_console_hub(self._state_dir) is not None:
            phase = self._feed.phase if is_listening else STARTING_PHASE
            return {"running": True, "phase": phase, "startedBy": "console"}
        if is_listening:
            # Started some other way: its output isn't ours to read.
            return {"running": True, "phase": None, "startedBy": "external"}
        if find_hub() is not None:
            return {"running": True, "phase": STARTING_PHASE, "startedBy": "external"}
        return {"running": False, "phase": "off", "startedBy": None}

    def _read_away(self) -> dict[str, Any] | None:
        try:
            return away_payload(self._brief_paths, datetime.now().astimezone())
        except BriefLogError as error:
            # The page words a null block as "can't tell"; the next refresh tries again.
            log.debug("away state unreadable: %s", error)
            return None

    async def _read_boards(self) -> None:
        self._boards = await read_board_status(self._session)
        self._boards_read_at = time.monotonic()
