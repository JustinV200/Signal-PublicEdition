"""Public API of claude_sessions.agents.stub: the deterministic stand-in agent for room proofs."""

from claude_sessions.agents.stub.adapter import StubAdapter
from claude_sessions.agents.stub.select import (
    STUB_DELAY_ENV,
    STUB_ENV,
    StubRefusedError,
    stub_delay_s,
    stub_requested,
)

__all__ = [
    "STUB_DELAY_ENV",
    "STUB_ENV",
    "StubAdapter",
    "StubRefusedError",
    "stub_delay_s",
    "stub_requested",
]
