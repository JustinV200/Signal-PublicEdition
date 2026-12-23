"""The owner's private job: one manager on a local model, in a worktree of its own."""

import asyncio
import uuid
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from claude_sessions.agents import LaunchSpec
from claude_sessions.daemon.lookup import find_main
from claude_sessions.daemon.private.waiting import try_start
from claude_sessions.daemon.records import new_record
from claude_sessions.daemon.room_mark import room_of_prompt
from claude_sessions.daemon.session import (
    AgentRole,
    ManagedSession,
    SessionError,
    refuse_unlaunchable,
    session_status,
)
from claude_sessions.daemon.session.private.job import PrivateJob
from claude_sessions.models import Launch, ModelRefused, check_launch, parse_ref, read_inputs
from claude_sessions.repos.worktrees import (
    PRIVATE_SLUG_PREFIX,
    NewWorktree,
    WorktreeError,
    create_worktree,
)

if TYPE_CHECKING:
    from claude_sessions.daemon.manager import SessionManager

PRIVATE_WHY = "You started it as private, so it only runs on local models."
_STARTING = "starting"
_SKILL = "That skill came from a room, so it can't run as a private job."
# Requests being made right now, so a second click can't make a second job.
_in_progress: set[str] = set()


@dataclass(frozen=True)
class PrivateAsk:
    """What the owner asked for: the form's fields, and its id for one click."""

    request: str
    repo: str
    prompt: str
    model: str
    name: str
    allow: tuple[str, ...]


async def start_private(manager: "SessionManager", ask: PrivateAsk) -> dict[str, Any]:
    """Make the job, then start it or leave it waiting for its model.

    Returns:
        The agent's status. A repeat of the same request returns the job it made.

    Raises:
        SessionError: The model isn't a local one that can run here, the repo can't take a
            worktree, or the record couldn't be saved. Nothing is left behind.
    """
    for session in manager.all_sessions():
        if session.record.owner_request == ask.request:
            return session_status(session, 0)
    _refuse(manager, ask)
    if ask.request in _in_progress:
        raise SessionError("That job is already being started.")
    _in_progress.add(ask.request)
    try:
        session = await _create(manager, ask)
    finally:
        _in_progress.discard(ask.request)
    await try_start(manager, session)
    return session_status(session, 0)


def _refuse(manager: "SessionManager", ask: PrivateAsk) -> None:
    """Everything that is wrong with the ask itself, before anything is made."""
    try:
        check_launch(Launch(parse_ref(ask.model), "manager", is_private=True), read_inputs())
    except ModelRefused as error:
        raise SessionError(str(error)) from error
    refuse_unlaunchable(manager.adapter, ask.model)
    if room_of_prompt(ask.prompt) is not None:
        raise SessionError(_SKILL)


async def _create(manager: "SessionManager", ask: PrivateAsk) -> ManagedSession:
    """The worktree and the saved record. The job is marked waiting until it is started."""
    repo = manager.contained(ask.repo)
    slug = f"{PRIVATE_SLUG_PREFIX}{uuid.uuid4().hex[:8]}"
    try:
        made = await asyncio.to_thread(
            create_worktree, str(repo), None, manager.repo_roots, slug=slug
        )
    except WorktreeError as error:
        raise SessionError(str(error)) from error
    try:
        return manager.keep_private(_record(manager, ask, repo.name, made))
    except SessionError:
        # Imported here: only a failed save needs it.
        from claude_sessions.repos.worktrees import remove_worktree

        await asyncio.to_thread(remove_worktree, str(made.path), manager.repo_roots)
        raise


def _record(manager: "SessionManager", ask: PrivateAsk, repo_name: str, made: NewWorktree):
    spec = LaunchSpec(made.path, ask.model, "default", session_id=str(uuid.uuid4()))
    record = new_record(spec, manager.clock())
    main = find_main(manager.by_id().values())
    record.repo_name, record.role, record.name = repo_name, AgentRole.MANAGER, ask.name
    record.worktree, record.branch = str(made.path), made.branch
    record.parent = main.record.id if main is not None else None
    record.owner_request, record.model_why = ask.request, PRIVATE_WHY
    record.private = PrivateJob(ask.allow, first_prompt=ask.prompt, waiting_for=_STARTING)
    return record
