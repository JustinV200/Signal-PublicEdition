"""TurnTracker: a live session's turn ends once, after its last reply, from polled readings."""

import pytest

from claude_sessions.agents import AgentEvent, AssistantText
from claude_sessions.daemon.adopt.turns import TURN_START_TIMEOUT_S, TurnTracker

SESSION_ID = "0b3f5a52-8a4e-4f7c-9d61-2f0c1e7a9b10"
# One poll: (seconds since the send, registry status, what the transcript gained).
Reading = tuple[float, str, list[AgentEvent]]


@pytest.mark.parametrize(
    ("readings", "expected_ends"),
    [
        pytest.param(
            [
                (0.25, "busy", [AssistantText("first")]),
                (0.5, "busy", [AssistantText("last")]),
                (0.75, "idle", []),
                (1.0, "idle", []),
                (1.75, "idle", []),
                (2.0, "idle", []),
            ],
            [("last", False)],
            id="busy-then-idle-ends-once",
        ),
        pytest.param(
            [
                (0.25, "busy", []),
                # Idle first (evidence 3: idle at 2.2 s, the reply at 2.3 s).
                (0.5, "idle", []),
                (0.75, "idle", [AssistantText("reply")]),
                (1.0, "idle", []),
                (1.5, "idle", []),
                (2.0, "idle", []),
            ],
            [("reply", False)],
            id="idle-before-the-reply-lands-waits-for-it",
        ),
        pytest.param(
            [(10.0, "idle", []), (TURN_START_TIMEOUT_S + 1, "idle", [])],
            [("", True)],
            id="no-turn-started-fails",
        ),
    ],
)
def test_a_turn_ends_once_after_its_last_reply(
    readings: list[Reading], expected_ends: list[tuple[str, bool]]
) -> None:
    now = [0.0]
    tracker = TurnTracker(lambda: now[0])
    tracker.sent()

    ends = []
    for at, status, events in readings:
        now[0] = at
        ended = tracker.observe(status, events, SESSION_ID)
        if ended is not None:
            ends.append((ended.final_text, ended.is_error))

    assert ends == expected_ends
