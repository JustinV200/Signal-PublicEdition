"""The "first_prompts" map of agents.json: what managers waiting for their first turn were told.

A manager that throttled mode holds back before its first turn has no transcript yet, so its
job exists only here if the daemon stops. A map beside the records, as an older daemon would
drop an agent whose record has a new key.
"""

import logging
from typing import Any

from claude_sessions.daemon.session.record import SessionRecord

logger = logging.getLogger(__name__)

FIRST_PROMPTS_KEY = "first_prompts"


def first_prompts_map(records: list[SessionRecord]) -> dict[str, dict[str, Any]]:
    """The map to save: agent id to its prompts and whether the first is being sent."""
    return {
        r.id: {"prompts": r.first_prompts, "is_sending": r.is_sending_first}
        for r in records
        if r.first_prompts
    }


def load_first_prompts(records: list[SessionRecord], data: dict) -> None:
    """Put the saved prompts back on their records; a malformed entry is logged and dropped.

    Args:
        records: The loaded records; changed in place.
        data: The whole decoded file.
    """
    saved = data.get(FIRST_PROMPTS_KEY)
    if not isinstance(saved, dict):
        return
    for record in records:
        if record.id not in saved:
            continue
        entry = saved[record.id]
        prompts = entry.get("prompts") if isinstance(entry, dict) else None
        if not isinstance(prompts, list) or not all(isinstance(text, str) for text in prompts):
            logger.warning("Agent %s has malformed saved prompts; dropping them", record.id)
            continue
        record.first_prompts = prompts
        # Anything but a literal false might have been sent, so it is never sent again.
        record.is_sending_first = entry.get("is_sending") is not False
