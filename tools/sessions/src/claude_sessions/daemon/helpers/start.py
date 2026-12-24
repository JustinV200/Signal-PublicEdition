"""start_helper: a builder or reviewer for a manager, in the manager's own folder.

A helper is an ordinary agent record with role "helper" whose parent is the manager. When
Signal would take a local model but one is busy, the helper waits in the background (the
caller's reply times out after 30 s), then takes it or another model.
"""

import asyncio
import logging
import time
import uuid
from pathlib import Path
from typing import TYPE_CHECKING, Any

from claude_sessions.agents import LaunchSpec
from claude_sessions.daemon.helpers.ask import HelperAsk
from claude_sessions.daemon.helpers.choose import (
    choose_helper_model,
    helper_model,
    refuse_if_used_up,
)
from claude_sessions.daemon.records import new_record
from claude_sessions.daemon.room_mark import RoomMark
from claude_sessions.daemon.session import (
    BUILD_JOBS,
    REVIEW_JOB,
    AgentRole,
    ManagedSession,
    SessionError,
    SessionState,
    Work,
    refuse_unlaunchable,
    session_status,
)
from claude_sessions.models import load_choices
from claude_sessions.models.picks.pick_inputs import is_local_busy
from claude_sessions.repos import RepoNotFoundError, require_inside_roots

if TYPE_CHECKING:
    from claude_sessions.daemon.manager import SessionManager

logger = logging.getLogger(__name__)

MAX_HELPERS = 6
BUSY_WAIT_S = 60
SAVER_BUSY_WAIT_S = 10 * 60
BUSY_POLL_S = 2.0
WAITING_WHY = "Waiting for the local model, which is busy."
WAITING_TASK = "Waiting for the local model"
MANAGERS_ONLY_WORDS = "Only a manager can start helpers."
PRIVATE_WORDS = "A private job works alone: it can't start helpers."
MANAGER_GONE_WORDS = "Its manager was removed, so the helper wasn't started."
CHAT_GONE_WORDS = "The chat that asked for it has ended, so the helper wasn't started."
TOO_MANY_WORDS = f"{MAX_HELPERS} helpers are already running. Wait for one to report."
_FRAME = (
    "[Signal helper] You are a helper for a manager: do this one job, in this folder. Don't "
    "commit, land or push, and don't start other agents. Finish everything before you end "
    "your turn: your last message is the report the manager gets.{reviewer}\n\n{prompt}"
)
_REVIEWER_FRAME = " You are reviewing: don't change any file."


async def start_helper(
    manager: "SessionManager", parent_id: str | None, ask: HelperAsk, mark: RoomMark | None = None
) -> dict[str, Any]:
    """Start one helper of the manager `parent_id`.

    Args:
        manager: The daemon's agents.
        parent_id: The calling agent's id, as the daemon gave it to its CLI.
        ask: The job.
        mark: What the brief's text marks the helper with, or None.

    Returns:
        The helper's status, plus "waiting": True while it waits for the local model.

    Raises:
        SessionError: The caller isn't a manager, it has MAX_HELPERS running, or no model
            can take the job.
    """
    chat = _manager_session(manager, parent_id).chat_count
    async with manager.helper_lock:
        parent = _manager_session(manager, parent_id)
        _refuse_full(manager, parent_id)
        choice = await choose_helper_model(manager, parent.record, ask)
        refuse_unlaunchable(manager.adapter, choice.waits_for or choice.model)
        if choice.waits_for is None:
            await refuse_if_used_up(manager, choice.model, choice.verdict, ask.job)
        # Removing takes no lock, so look again after the awaits above.
        if parent_id in manager.removing or manager.by_id().get(parent_id) is not parent:
            raise SessionError(MANAGER_GONE_WORDS)
        # The chat that asked is over: its helper's report mustn't reach the new one.
        if parent.record.named and (parent.chat_count != chat or parent.agent is None):
            raise SessionError(CHAT_GONE_WORDS)
        session = _reserve(manager, parent, ask, mark)
        agent_id = session.record.id
        if choice.waits_for is None:
            try:
                _launch(manager, session, choice.model, choice.why)
            except Exception:
                manager.forget(agent_id)
                raise
        else:
            _hold(manager, session, choice.waits_for)
            waiting = asyncio.create_task(_wait_then_launch(manager, agent_id, ask))
            manager.helper_waits.add(waiting)
            waiting.add_done_callback(manager.helper_waits.discard)
    if session.record.room_mark is not None:
        manager.publish_mark(session.record)
    return {**session_status(session, 0), "waiting": choice.waits_for is not None}


def _manager_session(manager: "SessionManager", agent_id: str | None) -> ManagedSession:
    """The calling manager; main, helpers, rooms and outside sessions are refused."""
    session = manager.by_id().get(agent_id or "")
    roles = (AgentRole.MANAGER, AgentRole.ADOPTED)  # An adopted one counts as a manager.
    if session is None or session.record.role not in roles or session.record.room_policy:
        raise SessionError(MANAGERS_ONLY_WORDS)
    if session.record.is_private:  # A helper would be an unmarked agent with its text.
        raise SessionError(PRIVATE_WORDS)
    return session


def _refuse_full(manager: "SessionManager", parent_id: str) -> None:
    open_helpers = [s for s in manager.helpers_of(parent_id) if s.record.work.is_open]
    if len(open_helpers) >= MAX_HELPERS:
        raise SessionError(TOO_MANY_WORDS)


def _reserve(
    manager: "SessionManager", parent: ManagedSession, ask: HelperAsk, mark: RoomMark | None
) -> ManagedSession:
    """The helper's record, in the table and marked, with nothing launched yet."""
    owner = parent.record
    try:
        cwd = require_inside_roots(Path(owner.repo_path), manager.repo_roots)
    except RepoNotFoundError as error:
        raise SessionError(str(error)) from error
    spec = LaunchSpec(cwd, None, owner.permission_mode, session_id=str(uuid.uuid4()))
    record = new_record(spec, manager.clock())
    # No worktree on the record: removing a helper must never remove its manager's.
    record.role, record.parent, record.repo_name = AgentRole.HELPER, owner.id, owner.repo_name
    record.name = f"{ask.job} helper"
    reviewer = _REVIEWER_FRAME if ask.job == REVIEW_JOB else ""
    prompt = _FRAME.format(reviewer=reviewer, prompt=ask.prompt)
    # Whole: the helper launches with this.
    record.work = Work(job=ask.job, size=ask.size, is_open=True, prompt=prompt)
    if ask.job == REVIEW_JOB and ask.builder_model:  # Kept: a moved review needs it again.
        record.work.add_builder(ask.builder_model)
    session = ManagedSession(record, manager.session_deps)
    manager.admit(session, mark)
    return session


def _hold(manager: "SessionManager", session: ManagedSession, local_model: str) -> None:
    """Keep a reserved helper in the tree while it waits for the local model."""
    record = session.record
    record.model, record.model_why = local_model, WAITING_WHY
    record.current_task, record.work.is_waiting = WAITING_TASK, True
    session.set_state(SessionState.STOPPED)


def _launch(
    manager: "SessionManager", session: ManagedSession, model: str | None, why: str
) -> None:
    """Start a reserved helper on `model`.

    Raises:
        SessionError: The rules or the launch refuse it.
    """
    record = session.record
    capped = helper_model(model, record.work.job)
    record.model = capped.model
    record.model_why = " ".join(filter(None, (why, capped.note)))
    record.current_task, record.work.is_waiting = None, False
    spec = LaunchSpec(
        Path(record.repo_path),
        record.model,
        record.permission_mode,
        session_id=record.claude_session_id,
    )
    parent = manager.by_id().get(record.parent)
    if parent is not None and record.work.job in BUILD_JOBS:
        parent.record.work.add_builder(record.model or "default")  # Before launch saves.
    session.launch(record.work.prompt, spec)


async def _wait_then_launch(manager: "SessionManager", agent_id: str, ask: HelperAsk) -> None:
    """Wait for the local model to be free (longer under Saver), then pick again and launch.

    A failure lands on the helper as its error, which the report service tells the parent.
    """
    is_saver = load_choices().style == "saver"
    deadline = time.monotonic() + (SAVER_BUSY_WAIT_S if is_saver else BUSY_WAIT_S)
    while True:
        async with manager.helper_lock:
            session = manager.by_id().get(agent_id)
            if session is None:
                return  # Removed, or its manager was.
            if not is_local_busy(manager) or time.monotonic() >= deadline:
                await _launch_waited(manager, session, ask)
                return
        await asyncio.sleep(BUSY_POLL_S)


async def _launch_waited(
    manager: "SessionManager", session: ManagedSession, ask: HelperAsk
) -> None:
    parent = manager.by_id().get(session.record.parent)
    try:
        if parent is None:
            raise SessionError("Its manager is gone.")
        choice = await choose_helper_model(manager, parent.record, ask)
        await refuse_if_used_up(manager, choice.model, choice.verdict, ask.job)
        if manager.by_id().get(session.record.id) is session:
            _launch(manager, session, choice.model, choice.why)
    except Exception as error:
        logger.warning("Helper %s couldn't start", session.record.id, exc_info=True)
        session.record.work.is_waiting, session.record.current_task = False, None
        session.record.error = str(error)
        session.set_state(SessionState.ERROR)
