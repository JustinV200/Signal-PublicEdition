"""recover: what a daemon start does about the runs a previous daemon left behind.

Part of daemon/rooms/store. Runs before any op is served. On Windows the runs' job objects closed
with the old daemon; elsewhere their processes are found by their marker and killed. A run
never starts again by itself (that could repeat something that can't be undone), so what
was working reads as interrupted.
"""

import logging
import os
from pathlib import Path
from typing import TYPE_CHECKING

from claude_sessions.daemon.rooms.run_launch import REQUEST_FOLDERS, remove_fresh_folder
from claude_sessions.daemon.rooms.run_spec import FAILED, INTERRUPTED_WORDS, WORKING
from claude_sessions.daemon.rooms.store.run_store import RunStore
from claude_sessions.daemon.session import AgentRole
from claude_sessions.processes import kill_marked

if TYPE_CHECKING:
    from claude_sessions.daemon.manager import SessionManager

logger = logging.getLogger(__name__)


def recover(manager: "SessionManager", store: RunStore, state_dir: Path) -> None:
    """Kill leftover processes, fail the runs that were working and drop their leftovers."""
    ids = store.ids()
    # Only this state folder's ids: another daemon's runs are none of ours.
    if os.name != "nt" and ids and not kill_marked(set(ids)):
        logger.warning("Some processes of earlier room runs couldn't be killed")
    for run in ids:
        record = store.read(run)
        if record is not None and record["state"] == WORKING:
            store.write(run, {**record, "state": FAILED, "error": INTERRUPTED_WORDS})
    for session in manager.all_sessions():
        if session.record.role is AgentRole.ROOM_AGENT:
            manager.forget(session.record.id)
    folders = state_dir / REQUEST_FOLDERS
    if folders.is_dir():
        for folder in folders.iterdir():
            remove_fresh_folder(state_dir, folder.name)
