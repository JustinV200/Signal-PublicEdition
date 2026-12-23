"""Direct message cards waiting for our answer: `<state_dir>/dm_requests.json`, owner only.

Part of dm/. A request is `{room, create, author, node, via_room, at}`: the newest per author, at
most 50, gone after 14 days without a new card. It is only an offer: a person's click signs.
"""

import json
import logging
import threading
from pathlib import Path
from typing import Any

from signal_rooms.membership.join import JoinError
from signal_rooms.owner_only import read_text, write_json_atomic

log = logging.getLogger(__name__)
FILE_NAME = "dm_requests.json"
VERSION = 1
MAX_REQUESTS = 50
KEEP_S = 14 * 86400
_lock = threading.Lock()  # the rpc inbox thread, the routes and the worker all change the file


def load_requests(state_dir: Path, now: float) -> list[dict[str, Any]]:
    """The requests that haven't run out, oldest first.

    Raises:
        JoinError: the file is unreadable or damaged.
    """
    try:
        data = json.loads(read_text(state_dir / FILE_NAME))
        rows = data["requests"]
        if data["v"] != VERSION or not isinstance(rows, list):
            raise ValueError("unknown version")
    except FileNotFoundError:
        return []
    except (OSError, ValueError, KeyError, TypeError) as error:
        log.warning("dm: can't read the message requests: %s", error)
        # A card's sender sees this text, so no local path in it.
        raise JoinError("Can't read the message requests.") from error
    return [row for row in rows if now - row["at"] < KEEP_S]


def save_request(state_dir: Path, request: dict[str, Any]) -> None:
    """Keep `request`, replacing the same author's earlier one; the oldest go past the cap."""
    with _lock:
        rows = load_requests(state_dir, request["at"])
        kept = [row for row in rows if row["author"] != request["author"]]
        _save(state_dir, [*kept, request])


def drop_request(state_dir: Path, room_id: str, now: float) -> None:
    """Forget the request for `room_id`, if there is one."""
    with _lock:
        rows = load_requests(state_dir, now)
        kept = [row for row in rows if row["room"] != room_id]
        if len(kept) != len(rows):
            _save(state_dir, kept)


def _save(state_dir: Path, rows: list[dict[str, Any]]) -> None:
    data = {"v": VERSION, "requests": rows[-MAX_REQUESTS:]}
    write_json_atomic(state_dir / FILE_NAME, data)
