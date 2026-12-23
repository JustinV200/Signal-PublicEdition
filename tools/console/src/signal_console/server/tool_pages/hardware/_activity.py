"""Writes the activity rows the hardware pages (audiohub, whiteboard, sleepmode) get from the feed.

`HardwareActivity.observe` is an EventHub observer (like the frame's ActivityRecorder): it sees
every published event and is no listener. It covers what the feed shows:

- a console button (`message` with a `tool`, then its `delivery` done or failed): `action`;
- a heard phrase main answered (`voice` heard, then said): `heard`; a hub `error: ...`: `error`;
- the board's view changing, a save appearing or going: `view`, `saved`, `deleted`
  (a save name quoted with quote_name, as the action words are, so hidden characters show escaped).

The first `state` event is a baseline, and saves are diffed only while the whiteboard was and
is online, so going off never logs every save as deleted. The sleepmode rows come from its
provider's reads (a later part). `observe` runs inside `publish` on the event loop; one small
row each, never raises.
"""

import logging
from typing import Any

from signal_console.actions import quote_name
from signal_console.server.tool_pages.frame import ActivityLog, BoundedMemory
from signal_console.status import VIEW_WORDS

AUDIOHUB = "audiohub"
WHITEBOARD = "whiteboard"
MAX_QUOTED_CHARS = 120
ERROR_PREFIX = "error: "

log = logging.getLogger(__name__)


def _cut(text: Any) -> str:
    return str(text or "")[:MAX_QUOTED_CHARS]


class HardwareActivity:
    """Turns feed events into the hardware tools' activity rows."""

    def __init__(self, activity_log: ActivityLog) -> None:
        """`activity_log` is where rows go (the frame's, shared with the recorder)."""
        self._log = activity_log
        self._actions = BoundedMemory()  # action message id -> (tool, display text)
        self._heard: str | None = None  # a heard phrase still waiting for its `said`
        self._board: dict[str, Any] | None = None  # the last `state`'s board; None before it

    def observe(self, name: str, data: dict[str, Any]) -> None:
        """Handle one published event (EventHub's observer signature). Never raises."""
        handler = {
            "message": self._message,
            "delivery": self._delivery,
            "voice": self._voice,
            "state": self._state,
        }.get(name)
        if handler is None:
            return
        try:
            handler(data)
        except Exception:
            log.exception("hardware activity couldn't handle a %s event", name)

    def _message(self, data: dict[str, Any]) -> None:
        tool = data.get("tool")
        if data.get("kind") == "action" and isinstance(tool, str):
            self._actions.remember(str(data.get("id")), (tool, str(data.get("text") or "")))

    def _delivery(self, data: dict[str, Any]) -> None:
        status = data.get("status")
        action = self._actions.get(str(data.get("messageId")))
        if action is None or status not in ("done", "failed"):
            return
        tool, text = action
        outcome = (
            f"done: {data.get('result') or ''}"
            if status == "done"
            else (f"failed: {data.get('error') or ''}")
        )
        self._log.append(tool, "action", f"{text} · {outcome}")

    def _voice(self, data: dict[str, Any]) -> None:
        kind, text = data.get("kind"), str(data.get("text") or "")
        heard, self._heard = self._heard, None
        if kind == "heard":
            self._heard = text
        elif kind == "said" and heard is not None:
            self._log.append(AUDIOHUB, "heard", f'"{_cut(heard)}" · answered')
        elif kind == "note" and text.startswith(ERROR_PREFIX):
            self._log.append(AUDIOHUB, "error", _cut(text.removeprefix(ERROR_PREFIX)))

    def _state(self, data: dict[str, Any]) -> None:
        board = data.get("board")
        old, self._board = self._board, board if isinstance(board, dict) else None
        if old is None or self._board is None:
            return
        # An erroring board reports no saves (not "all deleted"), so skip it, and the read after.
        if any(b.get("error") or not b.get("online") for b in (old, self._board)):
            return
        new_view, old_view = self._board.get("view"), old.get("view")
        if new_view is not None and old_view is not None and new_view != old_view:
            words = VIEW_WORDS.get(new_view, new_view)
            self._log.append(
                WHITEBOARD, "view", f"{words} (was {VIEW_WORDS.get(old_view, old_view)})"
            )
        before, after = _names(old), _names(self._board)
        for name in after - before:
            self._log.append(WHITEBOARD, "saved", quote_name(name))
        for name in before - after:
            self._log.append(WHITEBOARD, "deleted", quote_name(name))


def _names(board: dict[str, Any]) -> set[str]:
    saves = board.get("saves")
    if not isinstance(saves, list):
        return set()
    return {s["name"] for s in saves if isinstance(s, dict) and isinstance(s.get("name"), str)}
