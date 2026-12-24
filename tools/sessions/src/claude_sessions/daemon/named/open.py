"""Finding a named manager's agent by the name the owner gave it, or making it.

Opening starts no process, so it spends nothing: the first message does (wake.py).
"""

import logging
import uuid
from typing import TYPE_CHECKING, Any

from claude_sessions.agents import LaunchSpec
from claude_sessions.config import REPO_ROOT
from claude_sessions.daemon.lookup import find_main
from claude_sessions.daemon.private.folders import refuse_private_folder
from claude_sessions.daemon.records import new_record
from claude_sessions.daemon.room_mark import RoomMark
from claude_sessions.daemon.session import (
    AgentRole,
    ManagedSession,
    SessionError,
    SessionRecord,
    model_label,
    refuse_unlaunchable,
)
from claude_sessions.models import ModelRefused, Source, launch_model, source_of
from claude_sessions.named import NamedSetup, SetupsUnreadable, find_by_name

if TYPE_CHECKING:
    from claude_sessions.daemon.manager import SessionManager

logger = logging.getLogger(__name__)

OWNER_WHY = "The owner picked it in Settings."
NOT_SET_UP, NOT_OPENED = "not_set_up", "not_opened"
NOT_SET_UP_WORDS = 'No named manager is called "{}". Set it up in Settings.'
NOT_OPENED_WORDS = '"{}" hasn\'t been opened yet. Open it first.'
UNREADABLE_WORDS = (
    "Can't read the named managers' settings, so nothing was changed. "
    "Settings > Named managers can restore the last good copy."
)


class NamedRefused(SessionError):
    """A refusal a caller has to tell from the others.

    Attributes:
        code: "not_set_up", "not_opened" or "needs_new_chat".
    """

    def __init__(self, code: str, words: str) -> None:
        super().__init__(words)
        self.code = code


def open_named(manager: "SessionManager", name: str, mark: RoomMark | None) -> dict[str, Any]:
    """The agent of the setup called `name`, made when it has none.

    Not a coroutine: with no await between looking for the agent and storing it, two opens at
    once can't make two.

    Args:
        manager: The daemon's agents.
        name: The name in the owner's settings.
        mark: The room mark a new one starts with, or None.

    Returns:
        {"agent", "name", "state", "model_label", "is_local"}.

    Raises:
        NamedRefused: No setup has this name.
        SessionError: The settings can't be read, the daemon is stopping, or its folder or
            model can't be used.
    """
    manager.refuse_closing()
    setup = _find_setup(name)
    session = _agent_of(manager, setup)
    if session is None:
        session = _make(manager, setup, mark)
    elif session.record.name != setup.name:  # The owner's name wins over an agent's rename.
        session.record.name = setup.name
        manager.save()
        session.publish_state()
    record = session.record
    return {
        "agent": record.id,
        "name": setup.name,
        "state": record.state.value,
        "model_label": model_label(record.model),
        "is_local": source_of(record.model) is Source.LOCAL,
    }


def find_opened(manager: "SessionManager", name: str) -> ManagedSession:
    """The agent already made from the setup called `name`.

    Raises:
        NamedRefused: No setup has this name, or it was never opened.
        SessionError: The settings can't be read.
    """
    setup = _find_setup(name)
    session = _agent_of(manager, setup)
    if session is None:
        raise NamedRefused(NOT_OPENED, NOT_OPENED_WORDS.format(setup.name))
    return session


def _find_setup(name: str) -> NamedSetup:
    try:
        setup = find_by_name(name)
    except SetupsUnreadable as error:
        logger.error("Can't read the named managers' settings: %s", error)
        raise SessionError(UNREADABLE_WORDS) from error
    if setup is None:
        raise NamedRefused(NOT_SET_UP, NOT_SET_UP_WORDS.format(name.strip()))
    return setup


def _agent_of(manager: "SessionManager", setup: NamedSetup) -> ManagedSession | None:
    # By the id on the record: a name can be given to any agent.
    return next((s for s in manager.all_sessions() if s.record.named == setup.id), None)


def _make(manager: "SessionManager", setup: NamedSetup, mark: RoomMark | None) -> ManagedSession:
    """A new, stopped agent in the table, saved and shown."""
    session = ManagedSession(_record(manager, setup), manager.session_deps)
    is_newly_marked = manager.admit(session, mark)
    manager.save()
    if is_newly_marked:
        manager.publish_mark(session.record)
    session.publish_state()  # So trees show it.
    logger.info("Opened named manager %s", session.record.id)
    return session


def _record(manager: "SessionManager", setup: NamedSetup) -> SessionRecord:
    """Its record, once the folder and the model were checked."""
    cwd = manager.contained(setup.repo or REPO_ROOT)
    refuse_private_folder(cwd)
    try:
        launched = launch_model(setup.model, True, role=AgentRole.MANAGER.value)
    except ModelRefused as error:
        raise SessionError(str(error)) from error
    refuse_unlaunchable(manager.adapter, launched.model)
    spec = LaunchSpec(cwd, launched.model, "default", session_id=str(uuid.uuid4()))
    record = new_record(spec, manager.clock())
    record.role, record.name, record.named = AgentRole.MANAGER, setup.name, setup.id
    main = find_main(manager.all_sessions())
    record.parent = main.record.id if main is not None else None
    capped = f"It was {launched.words}." if launched.words else None
    why = (OWNER_WHY if setup.model else None, capped, launched.note)
    record.model_why = " ".join(filter(None, why)) or None
    return record
