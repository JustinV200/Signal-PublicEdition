"""Which models had their refusals removed, what their settings say, and the version swap.

limits.py (what such a model may call) is imported by its own path: it uses roles, which
import models.
"""

from claude_sessions.models.abliterated.names import (
    HELPER_JOBS,
    HELPER_ROLE_NAMES,
    ROOM_ROLE_NAMES,
    has_telling_word,
    is_abliterated,
    needs_restart,
)
from claude_sessions.models.abliterated.settings import (
    AbliteratedSettings,
    Pin,
    PinnedFile,
    parse_abliterated,
)
from claude_sessions.models.abliterated.variant import SWAPPED_WORDS, swap_variant

__all__ = [
    "HELPER_JOBS",
    "HELPER_ROLE_NAMES",
    "ROOM_ROLE_NAMES",
    "SWAPPED_WORDS",
    "AbliteratedSettings",
    "Pin",
    "PinnedFile",
    "has_telling_word",
    "is_abliterated",
    "needs_restart",
    "parse_abliterated",
    "swap_variant",
]
