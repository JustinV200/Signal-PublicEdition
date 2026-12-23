"""refuse_unreadable_owner_settings: the check before a room starts anything on this PC.

Part of daemon/rooms. A room session carries the owner's own guards over from their Claude
settings, so it doesn't start while that file can't be read. Checked before a record or folder
is made; build_options checks again at launch.
"""

import logging

from claude_sessions.agents.claude import OwnerSettings, read_owner_settings
from claude_sessions.daemon.session import SessionError

logger = logging.getLogger(__name__)

# The caller may pass this on to the room, so it names no path; the log has the details.
UNREADABLE_WORDS = (
    "Room agents can't start on this PC: its owner's Claude settings file (settings.json) "
    "can't be read, so their safety rules are unknown. The owner has to fix that file first."
)


def refuse_unreadable_owner_settings() -> OwnerSettings:
    """The owner's guards; refuses while their Claude settings are unreadable or malformed.

    Raises:
        SessionError: UNREADABLE_WORDS.
    """
    try:
        return read_owner_settings()
    except ValueError as error:
        logger.warning("Refused a room agent: %s", error)
        raise SessionError(UNREADABLE_WORDS) from error
