"""What ManagedSession does differently for one of the owner's named managers: each launch
takes its instructions from the owner's settings file, and one thing at a time happens to it.

Nothing here does anything for an ordinary agent. See daemon/named/README.md.
"""

import asyncio
import contextlib
from contextlib import AbstractAsyncContextManager
from pathlib import Path
from typing import TYPE_CHECKING

from claude_sessions.agents import LaunchSpec
from claude_sessions.daemon.session.errors import SessionError, adapter_of, refuse_unlaunchable
from claude_sessions.daemon.session.launch_spec import full_spec
from claude_sessions.daemon.session.record import SessionRecord
from claude_sessions.models import ModelRefused, Source, source_of
from claude_sessions.named import SetupsUnreadable, find_by_id

if TYPE_CHECKING:
    from claude_sessions.daemon.session.managed import ManagedSession

UNREADABLE_WORDS = (
    "Can't read the named managers' settings, so it wasn't started. "
    "Settings > Named managers can restore the last good copy."
)
STOPPED_WORDS = "It was stopped or closed at the same moment, so it didn't get this. Send it again."


class StoppedMeanwhile(SessionError):
    """Someone pressed Stop while a named manager was being started, so it wasn't."""


class OneAtATime:
    """A lock that its holder can take again: a send that wakes or reloads the agent goes
    through resume, which takes it too, and must not wait for itself."""

    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._holder: asyncio.Task | None = None
        self._depth = 0

    async def __aenter__(self) -> None:
        task = asyncio.current_task()
        if self._holder is not task:
            await self._lock.acquire()
            self._holder = task
        self._depth += 1

    async def __aexit__(self, *exc: object) -> None:
        self._depth -= 1
        if self._depth == 0:
            self._holder = None
            self._lock.release()


def one_at_a_time(session: "ManagedSession") -> AbstractAsyncContextManager[None]:
    """Hold off every other send, start, reload and switch of a named manager meanwhile.

    An ordinary agent takes no lock, and entering then never waits.
    """
    return session.turn_lock if session.record.named else contextlib.nullcontext()


def refuse_stopped(session: "ManagedSession", presses: int) -> None:
    """Refuse to start a named manager that someone pressed Stop on since. Ask after the last
    await before a start; an ordinary agent has its own checks.

    Args:
        session: The agent.
        presses: Its stop_presses when the start was asked for.

    Raises:
        StoppedMeanwhile: Stop was pressed after that.
    """
    if session.record.named and session.stop_presses != presses:
        raise StoppedMeanwhile(STOPPED_WORDS)


def first_total(record: SessionRecord) -> float | None:
    """The cli_total_usd of a conversation about to begin: nothing spent.

    A named manager's off Claude stays None until the CLI names the conversation
    (SessionReader), which is how daemon.named.is_unsaved knows whether there ever was one.
    """
    is_told_later = record.named and source_of(record.model) is not Source.CLAUDE
    return None if is_told_later else 0.0


def launch_instructions(session: "ManagedSession", is_going_back: bool) -> str | None:
    """The owner's instructions for the process about to start; None for none.

    Args:
        session: The agent.
        is_going_back: A failed switch returns to the old model: when the file was damaged
            meanwhile, or its words are too long for that model, use the ones settings_refusal
            kept rather than leave it with no process.

    Raises:
        SessionError: The settings can't be read, so it mustn't start.
    """
    try:
        words = _read(session.record)
    except SessionError:
        if not is_going_back:
            raise
        return session.known_instructions
    if is_going_back and _length_refusal(session, session.record.model, words) is not None:
        return session.known_instructions
    return words


def settings_refusal(session: "ManagedSession", model: str | None) -> str | None:
    """Why it couldn't start on `model` now because of the owner's settings (they can't be
    read, or are too long to start it with), or None. Ask before stopping a live one; what a
    switch that has to go back can start the old model with is kept."""
    record = session.record
    try:
        words = _read(record)
    except SessionError as error:
        return str(error)
    # Too long for the model it runs on: they were changed since it started, with words that fit.
    is_too_long = _length_refusal(session, record.model, words) is not None
    session.known_instructions = session.launched_instructions if is_too_long else words
    return _length_refusal(session, model, words)


def _length_refusal(
    session: "ManagedSession", model: str | None, instructions: str | None
) -> str | None:
    """What the model's adapter, if it has a limit (ClaudeAdapter.length_refusal), says of
    starting a named manager with these instructions."""
    record = session.record
    if not record.named:
        return None
    try:
        adapter = adapter_of(session.adapter, model)
    except ModelRefused:
        return None  # Not the settings' fault: refuse_unlaunchable says so.
    ask = getattr(adapter, "length_refusal", None)
    if ask is None:
        return None
    where = Path(record.repo_path), model, record.permission_mode
    spec = LaunchSpec(*where, resume=record.claude_session_id)
    return ask(full_spec(session, spec, instructions))


def has_new_instructions(session: "ManagedSession") -> bool:
    """Whether the owner changed its instructions since its process started. False while they
    can't be read: it then keeps running as it is."""
    try:
        return _read(session.record) != session.launched_instructions
    except SessionError:
        return False


def refuse_unstartable(adapter: object, session: "ManagedSession | None") -> None:
    """Ask before stopping or changing anything whether starting it again would be refused.

    Args:
        adapter: What would open it.
        session: The agent, or None for a conversation Signal has no agent for yet.

    Raises:
        SessionError: Its model can't be launched, or its owner's settings can't be read.
    """
    refuse_unlaunchable(adapter, session.record.model if session else None)
    words = settings_refusal(session, session.record.model) if session else None
    if words is not None:
        raise SessionError(words)


def _read(record: SessionRecord) -> str | None:
    if record.named is None:
        return None
    try:
        setup = find_by_id(record.named)
    except SetupsUnreadable as error:
        raise SessionError(UNREADABLE_WORDS) from error
    return None if setup is None else setup.instructions
