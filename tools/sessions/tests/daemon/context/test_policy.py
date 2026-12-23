"""The context rules (spec 7.1, 7.2): role x context % x compactions -> none, compact or clear."""

import pytest

from claude_sessions.config import Settings
from claude_sessions.daemon.context import ContextAction, decide_action
from claude_sessions.daemon.session import AgentRole

MAIN, MANAGER, ADOPTED = AgentRole.MAIN, AgentRole.MANAGER, AgentRole.ADOPTED
NONE, COMPACT, CLEAR = ContextAction.NONE, ContextAction.COMPACT, ContextAction.CLEAR


@pytest.mark.parametrize(
    ("role", "ctx_pct", "compactions", "expected"),
    [
        (MAIN, None, 0, NONE),  # Unknown until a turn reports it.
        (MAIN, 49.9, 0, NONE),
        (MAIN, 50.0, 0, COMPACT),
        (MAIN, 80.0, 5, COMPACT),  # Main is never cleared by the rules; it judges that itself.
        (MANAGER, 55.0, 0, NONE),  # Above main's threshold, below a manager's.
        (MANAGER, 60.0, 0, COMPACT),
        (MANAGER, 75.0, 1, COMPACT),
        (MANAGER, 60.0, 2, CLEAR),  # The third compaction becomes a clear.
        (MANAGER, 59.9, 2, NONE),
        (AgentRole.ROOM_REQUEST, 80.0, 5, NONE),  # A run answers once; nothing to keep.
        (ADOPTED, 61.0, 2, CLEAR),  # Adopted sessions follow the manager rules.
    ],
)
def test_the_rules_pick_compact_or_clear(
    role: AgentRole, ctx_pct: float | None, compactions: int, expected: ContextAction
) -> None:
    assert decide_action(role, ctx_pct, compactions, Settings()) is expected
