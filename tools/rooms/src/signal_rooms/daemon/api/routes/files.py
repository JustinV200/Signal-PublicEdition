"""The /files routes: list a room's files, open or show one, see its held deletes and answer them.

Anyone may look. Sending or restoring is CONSOLE_ONLY: a held delete removes files for every
member, so only the person says yes; agents and the CLI token can't. Open and Show are CONSOLE_ONLY
too: they start programs on this PC.
"""

import logging
from collections.abc import Callable
from typing import Any

from signal_rooms.checks import Check, CheckError, check_object, hex_field, int_field, text_field
from signal_rooms.daemon.api.route_types import CONSOLE_ONLY, Route
from signal_rooms.daemon.context import DaemonContext
from signal_rooms.daemon.service import SAVE_FAILED, ServiceError
from signal_rooms.files import FileSync
from signal_rooms.files.brake import HeldError, send_held
from signal_rooms.files.room_paths import MAX_PATH_CHARS
from signal_rooms.files.transfer.open_file import (
    OpenRefused,
    launch_open,
    launch_show,
    resolve_for_open,
)
from signal_rooms.store import StoreError
from signal_rooms.sync import ROOM_NOT_READY

log = logging.getLogger(__name__)
SAMPLE_PATHS = 20
NOT_A_MEMBER = "you aren't a member of that room"  # as the console matches it
UNREADABLE = "That folder can't be read right now."
_ROOM = {"room": hex_field(64)}
_SEND = {**_ROOM, "count": int_field(0), "digest": hex_field(64)}
_FILE = {**_ROOM, "path": text_field(MAX_PATH_CHARS)}

Action = Callable[[DaemonContext, FileSync, dict[str, Any]], dict[str, Any]]


def _handler(required: dict[str, Check], action: Action) -> Callable:
    """Check the body, find the room's FileSync, run `action` and word its refusals."""

    def handle(context: DaemonContext, body: dict[str, Any]) -> dict[str, Any]:
        try:
            data = check_object(body, required)
            sync = context.component("files").for_room(data["room"])
            if sync is None:
                raise ServiceError(NOT_A_MEMBER)
            return action(context, sync, data)
        except (HeldError, CheckError, StoreError, OpenRefused) as error:
            raise ServiceError(str(error)) from error
        except OSError as error:  # its text holds local paths: log it, don't send it
            log.warning("files: %s", error)
            raise ServiceError(SAVE_FAILED) from error

    return handle


def _held(context: DaemonContext, sync: FileSync, data: dict) -> dict[str, Any]:
    held = sync.brake.held  # one immutable value: no lock needed
    sample = [item.path for item in held.items[:SAMPLE_PATHS]]
    return {"held": len(held.items), "digest": held.digest, "sample": sample}


def _send(context: DaemonContext, sync: FileSync, data: dict) -> dict[str, Any]:
    content = context.component("room_content")
    return {"sent": send_held(sync, content, data["count"], data["digest"])}


def _restore(context: DaemonContext, sync: FileSync, data: dict) -> dict[str, Any]:
    """Forget we had the held files, so transfer fetches them again. Nothing is posted."""
    with sync.lock:
        scan = sync.look()
        if scan is None:
            raise ServiceError(UNREADABLE)
        keys = {
            item.key
            for item in sync.brake.held.items
            if sync.brake.is_held(item.key)
            and item.key not in scan.files
            and not scan.hides(item.key)
        }
        for key in keys:
            sync.state.drop(key)
        sync.brake.posted(keys)  # they are no longer held
        sync.state.brake = sync.brake.memo
        sync.state.save()
    return {"restored": len(keys)}


def _list(context: DaemonContext, sync: FileSync, data: dict) -> dict[str, Any]:
    """The room's files and how far ours are. Never waits for `sync.lock`."""
    if context.component("sync").rooms.get(data["room"]) is None:
        raise ServiceError(ROOM_NOT_READY)
    progress = context.component("transfer").progress
    rows = sync.rows(context.component("room_content"))
    synced = [row.synced_at for row in rows if row.synced_at is not None]
    return {
        "rows": [progress.describe(data["room"], row) for row in rows],
        "last_synced": max(synced) if synced else None,
    }


def _launch(context: DaemonContext, sync: FileSync, data: dict, *, show: bool) -> dict[str, Any]:
    content = context.component("room_content")
    path = resolve_for_open(sync, content, data["path"], show=show)
    try:
        (launch_show if show else launch_open)(path)
    except OSError as error:  # the console replaces these words: they may hold a local path
        raise ServiceError(f"couldn't launch that file: {error}") from error
    return {"shown" if show else "opened": data["path"]}  # never the local path


def _open(context: DaemonContext, sync: FileSync, data: dict) -> dict[str, Any]:
    return _launch(context, sync, data, show=False)


def _show(context: DaemonContext, sync: FileSync, data: dict) -> dict[str, Any]:
    return _launch(context, sync, data, show=True)


ROUTES = [
    Route("/files/list", _handler(_ROOM, _list)),
    Route("/files/open", _handler(_FILE, _open), CONSOLE_ONLY),
    Route("/files/show", _handler(_FILE, _show), CONSOLE_ONLY),
    Route("/files/deletes", _handler(_ROOM, _held)),
    Route("/files/deletes/send", _handler(_SEND, _send), CONSOLE_ONLY),
    Route("/files/deletes/restore", _handler(_ROOM, _restore), CONSOLE_ONLY),
]
