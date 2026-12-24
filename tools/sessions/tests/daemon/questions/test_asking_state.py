"""A wait shows over a working session only: "asking" or "awaiting_permission"."""

import asyncio
from types import SimpleNamespace

import pytest

from claude_sessions.agents import Question, ToolCall
from claude_sessions.daemon.session.approval_gate import ApprovalGate
from claude_sessions.daemon.session.record import AgentRole, SessionState

pytestmark = pytest.mark.asyncio


class _SlowRouter:
    """A question router that waits until the test releases it."""

    def __init__(self) -> None:
        self.release = asyncio.Event()

    async def ask(self, request):
        await self.release.wait()
        return {"Which?": "A"}


@pytest.mark.parametrize(
    ("start", "while_asking"),
    [
        (SessionState.WORKING, SessionState.ASKING),
        # A stopped session is left as it is.
        (SessionState.STOPPED, SessionState.STOPPED),
    ],
)
async def test_a_waiting_question_shows_as_asking(
    start: SessionState, while_asking: SessionState
) -> None:
    record = SimpleNamespace(
        id="s-1",
        is_private=False,
        name="m",
        repo_name="Demo",
        repo_path="/demo",
        worktree=None,
        state=start,
        room_policy=None,
        role=AgentRole.MANAGER,
    )

    def set_state(state: SessionState) -> None:
        record.state = state

    router = _SlowRouter()
    gate = ApprovalGate(record, None, None, set_state, router)  # type: ignore[arg-type]
    task = asyncio.create_task(gate.ask((Question("Which?", "", (), False, None),)))
    await asyncio.sleep(0)

    assert record.state is while_asking
    router.release.set()
    assert await task == {"Which?": "A"}
    assert record.state is start


async def test_a_question_under_room_full_auto_is_skipped() -> None:
    """Other members steer the agent, so its questions never reach the owner."""
    record = SimpleNamespace(
        id="s-1", is_private=False, state=SessionState.WORKING, room_policy={"full_auto": True}
    )
    calls: list[object] = []

    class _Router:
        async def ask(self, request):
            calls.append(request)

    gate = ApprovalGate(record, None, None, calls.append, _Router())  # type: ignore[arg-type]

    assert await gate.ask((Question("Which?", "", (), False, None),)) is None
    assert calls == [] and record.state is SessionState.WORKING


class _SlowApprover:
    """An approver (not an AutoAllower) that waits until the test releases it."""

    def __init__(self) -> None:
        self.release = asyncio.Event()

    async def approve(self, request) -> bool:
        await self.release.wait()
        return True


@pytest.mark.parametrize(
    ("start", "while_waiting"),
    [
        (SessionState.WORKING, SessionState.AWAITING_PERMISSION),
        # Regression: a wait over an idle session made send() queue the next prompt.
        (SessionState.IDLE, SessionState.IDLE),
        (SessionState.ERROR, SessionState.ERROR),
    ],
)
async def test_an_approval_wait_shows_only_over_a_working_session(
    start: SessionState, while_waiting: SessionState
) -> None:
    record = SimpleNamespace(
        id="s-1",
        is_private=False,
        name="m",
        repo_name="Demo",
        repo_path="/demo",
        worktree=None,
        state=start,
        room_policy=None,
        role=AgentRole.MANAGER,
    )

    def set_state(state: SessionState) -> None:
        record.state = state

    approver = _SlowApprover()
    gate = ApprovalGate(record, approver, None, set_state, None)  # type: ignore[arg-type]
    task = asyncio.create_task(gate.decide(ToolCall("Bash", {"command": "ls"}, None)))
    await asyncio.sleep(0)

    assert record.state is while_waiting
    approver.release.set()
    assert await task is True
    assert record.state is start
