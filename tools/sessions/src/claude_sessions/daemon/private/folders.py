"""A private agent's folders: its data folder, and keeping others out of its worktree."""

import logging
import shutil
from pathlib import Path

from claude_sessions.daemon.private.hide import PRIVATE_WORDS
from claude_sessions.daemon.session import SessionError, SessionRecord
from claude_sessions.repos.worktrees import is_private_folder

logger = logging.getLogger(__name__)


def refuse_private_folder(*folders: str | Path | None) -> None:
    """Refuse to run an ordinary agent in a private job's worktree.

    Raises:
        SessionError: One of the folders is in one.
    """
    if any(folder and is_private_folder(folder) for folder in folders):
        raise SessionError(PRIVATE_WORDS)


def discard_data(private_root: Path | None, record: SessionRecord) -> None:
    """Delete a removed private agent's data folder: what its CLI wrote down."""
    if record.private is None or private_root is None:
        return
    folder = private_root / record.id
    try:
        shutil.rmtree(folder)
    except FileNotFoundError:
        pass  # It never started.
    except OSError as error:
        logger.error("Couldn't delete private folder %s (%s)", folder, type(error).__name__)
