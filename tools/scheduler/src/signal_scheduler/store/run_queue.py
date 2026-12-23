"""The run queue: `.state/run-requests/`, one JSON file per "run now" or test run.

The CLI never runs an item itself. It queues a request and the daemon takes it, so every
run goes through the daemon's guards.
"""

import json
import logging
import secrets
from datetime import datetime
from pathlib import Path

from signal_scheduler.store.atomic import write_atomic

log = logging.getLogger(__name__)

QUEUE_DIR_NAME = "run-requests"
REQUEST_HEX_BYTES = 6


def queue_run(state_dir: Path, request: dict, creator: str, now: datetime) -> dict:
    """Queue a run request for the daemon.

    Args:
        request: {"item_id": id} to run a saved item, or {"item": fields} for a test run
            of an unsaved, already-validated item.
        creator: Who asked ("page", "main" or "agent:<id>").

    Returns:
        The request as queued, with its id.

    Raises:
        OSError: The request couldn't be written.
    """
    queued = {
        "request_id": f"r-{secrets.token_hex(REQUEST_HEX_BYTES)}",
        **request,
        "creator": creator,
        "queued_at": now.isoformat(),
    }
    # The timestamp prefix lets the daemon take requests in order by file name.
    name = f"{now:%Y%m%dT%H%M%S%f}-{queued['request_id']}.json"
    write_atomic(state_dir / QUEUE_DIR_NAME / name, json.dumps(queued, indent=2))
    return queued


def take_queued_runs(state_dir: Path) -> list[dict]:
    """Take every queued request, oldest first, removing each file as it's read.

    A request is removed before it runs, so a crash mid-run never runs it twice. A file
    that can't be read or isn't a JSON object is dropped (logged).
    """
    taken = []
    # Temp files of a write in progress end in .tmp, so they're never picked up half-written.
    for path in sorted((state_dir / QUEUE_DIR_NAME).glob("*.json")):
        try:
            text = path.read_text(encoding="utf-8")
            path.unlink()
        except OSError as error:
            log.warning("couldn't take the run request %s: %s", path.name, error)
            continue
        try:
            request = json.loads(text)
        except ValueError:
            request = None
        if isinstance(request, dict):
            taken.append(request)
        else:
            log.warning("dropped the run request %s: it isn't a JSON object", path.name)
    return taken
