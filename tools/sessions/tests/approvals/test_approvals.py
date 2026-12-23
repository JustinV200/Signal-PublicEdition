"""Tests for the permission-mode policy and DialogApprover (with a fake dialog)."""

import asyncio

import pytest
from signal_confirm.dialog import MAX_MESSAGE_CHARS
from signal_confirm.sanitize import sanitize_message

from claude_sessions.approvals import (
    ApprovalRequest,
    ConsoleApprover,
    DialogApprover,
    PermissionModeError,
    validate_permission_mode,
)
from claude_sessions.approvals.dialog_approver import CUT_WARNING, WINDOW_CHARS

REQUEST = ApprovalRequest("s-1", "webshop", "Bash", "Claude wants to run a command\ngit push")


@pytest.mark.parametrize("mode", ["bypassPermissions", "dontAsk", "auto", "", None])
def test_only_prompting_modes_are_allowed(mode: object) -> None:
    with pytest.raises(PermissionModeError):
        validate_permission_mode(mode)
    for allowed in ("default", "acceptEdits", "plan"):
        assert validate_permission_mode(allowed) == allowed


@pytest.mark.asyncio
async def test_dialog_shows_repo_and_tool_and_returns_the_answer() -> None:
    shown: list[tuple[str, str, float]] = []

    async def show(title: str, text: str, *, timeout_s: float) -> bool:
        shown.append((title, text, timeout_s))
        return True

    approver = DialogApprover(timeout_s=120, show_dialog=show)

    assert await approver.approve(REQUEST) is True
    [(title, text, timeout_s)] = shown
    assert "webshop" in title and "git push" in text and timeout_s == pytest.approx(120)


@pytest.mark.asyncio
async def test_a_dialog_that_fails_to_show_denies() -> None:
    async def broken(title: str, text: str, *, timeout_s: float) -> bool:
        raise OSError("no desktop")

    assert await DialogApprover(show_dialog=broken).approve(REQUEST) is False


@pytest.mark.asyncio
async def test_the_timeout_counts_time_queued_behind_another_dialog() -> None:
    shown: list[float] = []

    async def owner_away(title: str, text: str, *, timeout_s: float) -> bool:
        shown.append(timeout_s)
        await asyncio.sleep(timeout_s)  # The dialog times out by itself.
        return False

    notes: list[str] = []
    first = ApprovalRequest("s-1", "webshop", "Bash", "a", on_shown=lambda: notes.append("a"))
    queued = ApprovalRequest("s-1", "webshop", "Bash", "b", on_shown=lambda: notes.append("b"))
    approver = DialogApprover(timeout_s=1.2, show_dialog=owner_away)

    answers = await asyncio.gather(approver.approve(first), approver.approve(queued))

    # The queued call ran out of time behind the first, so no second dialog (or note).
    assert answers == [False, False] and len(shown) == 1 and notes == ["a"]


@pytest.mark.asyncio
async def test_cancelled_approval_leaves_no_card() -> None:
    events: list[tuple[str, str]] = []
    console = ConsoleApprover(
        lambda agent, turn, kind, payload: events.append((kind, payload["id"]))
    )
    asking = asyncio.create_task(console.approve(REQUEST))
    await asyncio.sleep(0)
    [(_, approval_id)] = events

    asking.cancel()
    await asyncio.wait({asking})

    assert events[-1] == ("approval_resolved", approval_id)
    assert console.answer(approval_id, True) is False


@pytest.mark.asyncio
@pytest.mark.parametrize(("length", "is_cut"), [(100, False), (WINDOW_CHARS, True)])
async def test_a_call_the_window_would_cut_says_so(length: int, is_cut: bool) -> None:
    shown: list[str] = []

    async def show(title: str, text: str, *, timeout_s: float) -> bool:
        shown.append(text)
        return False

    request = ApprovalRequest("s-1", "webshop", "Bash", "x" * length)
    await DialogApprover(show_dialog=show).approve(request)

    window = sanitize_message(shown[0], MAX_MESSAGE_CHARS)  # What the window keeps of it.
    assert window.startswith(CUT_WARNING) is is_cut
    assert WINDOW_CHARS == MAX_MESSAGE_CHARS
