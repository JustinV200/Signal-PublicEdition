"""Public API of claude_sessions.named: the managers the owner set up by name, read only."""

from claude_sessions.named.setups import (
    NamedSetup,
    SetupsUnreadable,
    find_by_id,
    find_by_name,
    load_setups,
)

__all__ = ["NamedSetup", "SetupsUnreadable", "find_by_id", "find_by_name", "load_setups"]
