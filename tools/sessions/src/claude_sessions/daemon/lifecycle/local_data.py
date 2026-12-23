"""A local agent's own folder: removed with the agent, kept while an auto-close can be undone.

The folder (`<state>/local-agents/<agent id>/`) holds the conversation. An auto-close keeps
it, with the record in closed.json, so resume_session on the conversation's id brings the
agent back under the same id, for UNDO_WINDOW_S; after that the folder is deleted. Only a
local conversation needs this: Claude keeps its transcripts itself.
"""

import asyncio
import json
import logging
import shutil
from collections.abc import Collection
from pathlib import Path

from claude_sessions.config import local_agent_dir, local_agents_dir
from claude_sessions.daemon.session.record import SessionRecord
from claude_sessions.models import Source, source_of

logger = logging.getLogger(__name__)

CLOSED_FILE_NAME = "closed.json"
# No agent id holds a ".", so a folder so named is no agent's.
PRUNING_SUFFIX = ".pruning"
UNDO_WINDOW_S = 14 * 24 * 3600


def forget_local_data(state_dir: Path, record: SessionRecord, *, can_undo: bool) -> None:
    """Deal with a removed agent's folder, if it has one.

    Args:
        state_dir: The daemon's state folder.
        record: The removed agent's record; its processes are gone.
        can_undo: An auto-close: keep the folder and note how to bring the agent back.

    A failure is logged: the agent is already removed.
    """
    folder = local_agent_dir(state_dir, record.id)
    if not folder.is_dir():
        return
    try:
        if can_undo and source_of(record.model) is Source.LOCAL:
            closed = folder / CLOSED_FILE_NAME
            closed.write_text(json.dumps(record.to_json()), encoding="utf-8")
        else:
            shutil.rmtree(folder)
    except OSError:
        logger.exception("Couldn't tidy the folder of agent %s", record.id)


def forget_closed(state_dir: Path, agent_id: str) -> None:
    """A reopened agent is running again: its folder is no auto-close's to prune or reopen.

    A failure is logged; the agent runs either way.
    """
    try:
        (local_agent_dir(state_dir, agent_id) / CLOSED_FILE_NAME).unlink(missing_ok=True)
    except OSError:
        logger.exception("Couldn't delete %s of agent %s", CLOSED_FILE_NAME, agent_id)


def closed_record(state_dir: Path, session_id: str) -> SessionRecord | None:
    """The record of an auto-closed local agent with this conversation, or None."""
    for path in local_agents_dir(state_dir).glob(f"*/{CLOSED_FILE_NAME}"):
        try:
            record = SessionRecord.from_json(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError, KeyError, TypeError):
            logger.warning("Can't read %s", path, exc_info=True)
            continue
        # The folder's name is the id: a file can't pose as another agent's.
        if record.claude_session_id == session_id and record.id == path.parent.name:
            return record
    return None


async def prune_closed(state_dir: Path, live_ids: Collection[str], now: float) -> None:
    """Delete the folders of auto-closed agents whose undo window is over.

    Args:
        state_dir: The daemon's state folder.
        live_ids: Every agent in the table; their folders stay whatever closed.json says.
        now: Seconds since the epoch.

    Only a folder directly in the agents' folder with a closed.json is ever deleted. The
    deleting is off the event loop; a folder it fails on is tried again next time.
    """
    # Claimed on the loop, so no resume can open a folder while it is being deleted.
    claimed = _claim_expired(local_agents_dir(state_dir), live_ids, now)
    await asyncio.to_thread(_delete, claimed)


def _claim_expired(agents: Path, live_ids: Collection[str], now: float) -> list[Path]:
    """Rename the expired folders out of closed_record's reach; with those left from before."""
    claimed = [f for f in agents.glob(f"*{PRUNING_SUFFIX}") if not _is_link(f)]
    for closed in agents.glob(f"*/{CLOSED_FILE_NAME}"):
        folder = closed.parent
        is_claimed = folder.name.endswith(PRUNING_SUFFIX)
        if is_claimed or folder.name in live_ids or _is_link(folder):
            continue
        try:
            if now - closed.stat().st_mtime >= UNDO_WINDOW_S:
                claimed.append(folder.rename(folder.with_name(folder.name + PRUNING_SUFFIX)))
        except OSError:
            logger.exception("Couldn't delete the old folder of agent %s", folder.name)
    return claimed


def _is_link(folder: Path) -> bool:
    return folder.is_symlink() or folder.is_junction()


def _delete(folders: list[Path]) -> None:
    for folder in folders:
        try:
            shutil.rmtree(folder)
        except OSError:
            logger.exception("Couldn't delete the old folder %s", folder.name)
