"""migrate_sessions_file: moves an old sessions.json to agents.json, once."""

import logging
import os
from pathlib import Path

from claude_sessions.daemon.session.store import SessionStore

logger = logging.getLogger(__name__)

MIGRATED_SUFFIX = ".migrated"


def migrate_sessions_file(agents_path: Path, legacy_path: Path) -> None:
    """Move an old sessions.json to agents.json, once, before the daemon loads its records.

    Does nothing when agents.json already exists or there's no old file. The
    old file is rewritten in the new format, then renamed with MIGRATED_SUFFIX
    (kept for inspection, never deleted). A crash between the two steps is
    safe: agents.json then exists and the next start skips this.

    Args:
        agents_path: The new file, normally config.agents_file(state_dir).
        legacy_path: The old file, normally config.sessions_file(state_dir).

    Raises:
        OSError: A file couldn't be written or renamed.
    """
    if agents_path.exists() or not legacy_path.exists():
        return
    records = SessionStore(legacy_path).load()
    SessionStore(agents_path).save(records)
    if legacy_path.exists():  # load() moves an unreadable file aside itself.
        os.replace(legacy_path, legacy_path.with_name(legacy_path.name + MIGRATED_SUFFIX))
    logger.info("Migrated %d records from %s to %s", len(records), legacy_path, agents_path)
