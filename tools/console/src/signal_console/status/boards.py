"""Read the whiteboard's saved boards, current view and item count from its daemon (read-only).

Finding the daemon and its token is whiteboard_api.py's job. The console never
starts the daemon: when it's down, there are no saves and no view. The daemon
logs every request, so callers poll this sparingly.
"""

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import aiohttp

from signal_console.paths import WHITEBOARD_STATE_DIR
from signal_console.status.whiteboard_api import find_whiteboard, get_whiteboard_json

# What the page says when the daemon answers with an error or something that isn't its status.
ANSWERED_BADLY = "its daemon answered, but not with its status"
# The refreshers a save may name (tools/whiteboard's saves/meta.py); anything else reads as none.
REFRESHERS = frozenset({"tasks", "todo"})

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class BoardStatus:
    """The whiteboard as the console shows it.

    Attributes:
        saves: [{name, updatedAt, description, refresher}], newest first (the daemon's
            order). description is None when the save has none (an empty one counts as
            none); refresher is "tasks", "todo" or None (no `Show live version` button).
        view: The projected view as the daemon names it, passed through as-is ("items",
            "todo", "idle" or "night" today), or None if the daemon is down or reports no view.
        online: True when the daemon answered, so view None then means "no view field".
        pages_connected: How many projector pages are connected, or None (off, or not sent).
        camera: The camera's words from the daemon (e.g. "1920x1080 via msmf"), or None.
        calibrated: Whether the camera is calibrated, or None when unknown.
        fitted: Whether the board is fitted to the projector (`board_fitted`), or None.
        stage: {width, height} of the board in board pixels, or None.
        error: Words when the daemon answered but not with its status; None otherwise.
        item_count: How many items the board holds (the daemon's `item_count`), or None when
            it is down or an older build sends none. 0 means an "items" view is empty, so the
            page loads a save over it without asking.
    """

    saves: list[dict[str, str | None]] = field(default_factory=list)
    view: str | None = None
    online: bool = False
    item_count: int | None = None
    pages_connected: int | None = None
    camera: str | None = None
    calibrated: bool | None = None
    fitted: bool | None = None
    stage: dict[str, int] | None = None
    error: str | None = None


async def read_board_status(
    session: aiohttp.ClientSession, state_dir: Path = WHITEBOARD_STATE_DIR
) -> BoardStatus:
    """Ask the whiteboard daemon for its saves and view; empty if it's down or erroring."""
    target = find_whiteboard(state_dir)
    if target is None:
        return BoardStatus()
    try:
        saves = await get_whiteboard_json(session, target, "/api/saves")
        status = await get_whiteboard_json(session, target, "/api/status")
    except (aiohttp.ClientResponseError, ValueError) as error:
        # It is up, but the answer is an HTTP error or not a JSON object: an error, not "off".
        log.warning("whiteboard daemon answered badly: %s", error)
        return BoardStatus(online=True, error=ANSWERED_BADLY)
    except (aiohttp.ClientError, TimeoutError) as error:
        log.debug("whiteboard daemon not answering: %s", error)
        return BoardStatus()
    view = status.get("view")
    return BoardStatus(
        _save_list(saves.get("saves")),
        view if isinstance(view, str) else None,
        online=True,
        item_count=_count(status.get("item_count")),
        pages_connected=_count(status.get("pages_connected")),
        camera=status.get("camera") if isinstance(status.get("camera"), str) else None,
        calibrated=_flag(status.get("calibrated")),
        fitted=_flag(status.get("board_fitted")),
        stage=_stage(status.get("stage")),
    )


def _count(value: Any) -> int | None:
    # A count is a non-negative int; anything else (a missing field, a bool, junk) is unknown.
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value
    return None


def _flag(value: Any) -> bool | None:
    return value if isinstance(value, bool) else None


def _stage(value: Any) -> dict[str, int] | None:
    # Both sides must be positive ints, else the size is unknown.
    if not isinstance(value, dict):
        return None
    width, height = value.get("width"), value.get("height")
    if all(_count(side) for side in (width, height)):
        return {"width": width, "height": height}
    return None


def _save_list(metas: Any) -> list[dict[str, str | None]]:
    # Each save's meta has name and created_at (UTC ISO); newer saves may add updated_at.
    if not isinstance(metas, list):
        return []
    saves = []
    for meta in metas:
        if isinstance(meta, dict) and isinstance(meta.get("name"), str):
            updated = meta.get("updated_at") or meta.get("created_at")
            # "" means no description was saved; the UI then says so.
            description = meta.get("description") or None
            refresher = meta.get("refresher")
            saves.append(
                {
                    "name": meta["name"],
                    "updatedAt": updated if isinstance(updated, str) else None,
                    "description": description if isinstance(description, str) else None,
                    "refresher": refresher if refresher in REFRESHERS else None,
                }
            )
    return saves
