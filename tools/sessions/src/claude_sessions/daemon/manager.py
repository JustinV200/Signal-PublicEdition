"""SessionManager: the daemon's operations on its agents (create, send, resume, adopt, stop, ...).

Holds every ManagedSession (one per agent: main, a manager or an adopted
session) through AgentTable (agent_table.py), which also loads, saves and
shows them. At most one main exists: ensure_main creates it only when there
is none. An adopted session still open in VS Code or a terminal is driven
through daemon.adopt; once it is closed there, resume takes it over through
the SDK. A session is never resumed while another process has it open, since
two writers fork its transcript.
"""

import dataclasses
import logging
import uuid
from typing import Any

from claude_sessions.agents import LaunchSpec
from claude_sessions.approvals import validate_permission_mode
from claude_sessions.daemon.adopt_table import AdoptTable
from claude_sessions.daemon.context import is_clearing
from claude_sessions.daemon.lifecycle import send_after_reload, start_saved
from claude_sessions.daemon.lifecycle.local_data import forget_closed, forget_local_data
from claude_sessions.daemon.lookup import find_by_ref, find_live_on, find_main
from claude_sessions.daemon.named import is_down, is_unsaved, launch_unsaved, refuse_old_text, wake
from claude_sessions.daemon.private.folders import discard_data, refuse_private_folder
from claude_sessions.daemon.private.waiting import resume_unstarted
from claude_sessions.daemon.records import apply_update, new_record
from claude_sessions.daemon.room_mark import RoomMark
from claude_sessions.daemon.session import (
    AgentRole,
    ManagedSession,
    Sent,
    SessionError,
    has_new_instructions,
    one_at_a_time,
    refuse_room_resume,
    refuse_stopped,
    refuse_switching,
    refuse_unstartable,
    sent_status,
    session_status,
)
from claude_sessions.ipc.ops import AgentRequest
from claude_sessions.models import ModelRefused, launch_model

logger = logging.getLogger(__name__)


class SessionManager(AdoptTable):
    """Every managed session, keyed by managed id, and the operations on them."""

    async def create_manager(self, request: AgentRequest) -> dict[str, Any]:
        """Create and launch a manager. Returns once its CLI is starting.

        The CLI runs in request.cwd, else request.worktree, else request.repo.
        Its parent is main, when main exists.

        Args:
            request: Where and how to launch, and the first prompt.

        Returns:
            The new manager's status (state "working").

        Raises:
            SessionError: A folder isn't an existing local folder inside a repo root, or the
                rules refuse the model. No record is left.
            PermissionModeError: The mode isn't allowed.
        """
        return await self._create(request, AgentRole.MANAGER)

    async def _create(self, request: AgentRequest, role: AgentRole) -> dict[str, Any]:
        """Create and launch main or a manager (see create_manager); only one main may exist."""
        mode = validate_permission_mode(request.permission_mode)
        repo_path = self._contained(request.repo)
        # Checked even when cwd is given: d05 deletes record.worktree on remove.
        worktree = str(self._contained(request.worktree)) if request.worktree else None
        cwd = self._contained(request.cwd or worktree or request.repo)
        refuse_private_folder(cwd, worktree)
        main = find_main(self._sessions.values())
        if role is AgentRole.MAIN and main is not None:
            raise SessionError(f"Main already exists as {main.record.id}; there is only one.")
        try:
            capped = launch_model(request.model, role is AgentRole.MANAGER, role=role.value)
        except ModelRefused as error:  # owner_start and ensure_main handle SessionError.
            raise SessionError(str(error)) from error
        spec = LaunchSpec(cwd, capped.model, mode, session_id=str(uuid.uuid4()))
        record = new_record(spec, self._deps.clock())
        record.repo_name = repo_path.name or str(repo_path)
        record.role, record.name = role, request.name or ""
        record.worktree, record.branch = worktree, request.branch
        record.scratch = request.scratch
        record.parent = main.record.id if main is not None else None
        record.owner_request = request.owner_request
        record.model_why = " ".join(filter(None, (request.why, capped.note))) or None
        self.keep_prompt(record, request.prompt)
        mark = request.room_mark
        if mark is not None:
            mark = dataclasses.replace(mark, at=record.created_at)  # "Marked at birth", exactly.
        session = ManagedSession(record, self._session_deps)
        is_newly_marked = self.admit(session, mark)
        try:
            session.launch(request.prompt, spec)
        except Exception:
            # Nothing started, so no record stays: main's would keep the refused model for good.
            self._drop_unlaunched(record.id)
            raise
        if is_newly_marked:
            self.publish_mark(record)
        logger.info("Started %s %s in %s", role.value, record.id, cwd)
        status = session_status(session, 0)
        if capped.words:
            status["model_capped"] = capped.words
        return status

    async def ensure_main(self, request: AgentRequest) -> dict[str, Any]:
        """Return main's status, creating main from request when there is none.

        A main that isn't live is returned as is; the ensure_main op restarts it (lifecycle).

        Args:
            request: Used only when main has to be created.

        Raises:
            SessionError, PermissionModeError: See create_manager.
        """
        main = find_main(self._sessions.values())
        if main is not None:
            return session_status(main, 0)
        return await self._create(request, AgentRole.MAIN)

    async def send(self, agent_id: str, prompt: str, interrupt: bool = False) -> dict[str, Any]:
        """Send a prompt; it queues while a turn runs (see ManagedSession.send for errors).

        Returns the status plus the prompt's turn_id and whether it queued. An agent
        marked by a repo-scoped reload_tools is reloaded here, with this prompt. A manager
        that isn't running but has a saved job is started with it (lifecycle.start_saved).
        One the owner set up by name is started again when it isn't running, and is reloaded
        when its instructions changed; its messages are taken one at a time, and one that
        would start it is refused when someone pressed Stop meanwhile.
        """
        session = self._get(agent_id)
        presses, chat = session.stop_presses, session.chat_count
        await self.settle_wait(session, prompt)
        async with one_at_a_time(session):
            refuse_old_text(self, session, prompt, chat)
            if is_down(session):
                refuse_stopped(session, presses)
            return await self._send(agent_id, prompt, interrupt)

    async def _send(self, agent_id: str, prompt: str, interrupt: bool) -> dict[str, Any]:
        """send, inside a named manager's lock."""
        session = self._get(agent_id)
        if session.record.first_prompts and not session.is_live:
            await self.resume(agent_id, prompt)
            session = self._get(agent_id)
            return sent_status(session, Sent(session.last_queued_id, queued=True))
        if session.record.named and is_down(session):
            return await wake(self, session, prompt)
        # Not in the middle of a clear, which its next message comes after.
        has_changed = has_new_instructions(session) and not is_clearing(agent_id)
        reloaded = await send_after_reload(self, agent_id, prompt, interrupt, has_changed)
        if reloaded is not None:
            return reloaded
        self.note_later(session, prompt)
        return sent_status(session, await session.send(prompt, interrupt))

    async def interrupt(self, agent_id: str) -> dict[str, Any]:
        """Stop the agent's running turn; a no-op when none runs (see ManagedSession.interrupt)."""
        session = self._get(agent_id)
        session.stop_presses += 1
        await session.interrupt()
        return session_status(session, 0)

    async def resume(
        self, session_ref: str, prompt: str, mark: RoomMark | None = None
    ) -> dict[str, Any]:
        """Resume a stopped session, or adopt and resume any existing Claude session.

        Args:
            session_ref: A managed id, or a Claude session id (managed or not).
            prompt: The user message to continue with; it goes after a saved job, if there is one.
            mark: What the prompt's text marks it with, or None.

        Returns:
            The session's status (state "working").

        Raises:
            SessionError: A room's run; live here, switching models or open in VS Code or a
                terminal; no transcript or folder for it, or one outside the repo roots; the
                daemon is stopping.
        """
        session = find_by_ref(self._sessions, session_ref)
        if session is None:
            return await self._resume(None, session_ref, prompt, mark)
        presses = session.stop_presses
        async with one_at_a_time(session):
            refuse_stopped(session, presses)
            return await self._resume(session, session_ref, prompt, mark)

    async def _resume(
        self, session: ManagedSession | None, session_ref: str, prompt: str, mark: RoomMark | None
    ) -> dict[str, Any]:
        """resume, for the agent session_ref names (None: none does), inside its lock."""
        presses = session.stop_presses if session else 0
        job = session.record.private if session else None
        if job is not None and job.first_prompt is not None:
            return resume_unstarted(self, session, prompt)
        await refuse_room_resume(session, session_ref)
        # Before the record is made or marked: a refused resume leaves both as they were.
        refuse_unstartable(self.adapter, session)
        is_new_record = False
        if session is None:
            session, is_new_record = await self._adopt_transcript(session_ref)
        record = session.record
        try:
            await self.refuse_if_open_elsewhere(record)
            is_new = await is_unsaved(record)
            refuse_switching(self._sessions.get(record.id))  # No await up to admit.
            self.refuse_closing()
            self._get(record.id)  # Removed meanwhile: it mustn't come back.
            refuse_stopped(session, presses)
            # Any live record on this transcript counts: two CLIs on one transcript conflict.
            by = find_live_on(self._sessions.values(), record.claude_session_id)
            if by is not None:
                raise SessionError(f"Session {by.record.id} is already running; use send instead.")
            repo_path = self._contained(record.repo_path)
            conversation = {"session_id" if is_new else "resume": record.claude_session_id}
            spec = LaunchSpec(repo_path, record.model, record.permission_mode, **conversation)
            if record.role is AgentRole.ADOPTED:  # Taken over: the SDK resumes it from here on.
                session = ManagedSession(record, self._session_deps)
            is_newly_marked = self.admit(session, mark)
            self.note_later(session, prompt)
            if record.first_prompts:
                start_saved(self, session, prompt)
            elif is_new:
                launch_unsaved(self, session, prompt, spec)
            else:
                session.launch(prompt, spec)
        except Exception:
            if is_new_record:  # Nothing started, so the record made for it goes again.
                self._drop_unlaunched(record.id)
            raise
        forget_closed(self._deps.store.folder, record.id)  # If an auto-close kept it.
        if is_newly_marked:
            self.publish_mark(record)
        logger.info("Resumed Claude session %s as %s", record.claude_session_id, record.id)
        return session_status(session, 0)

    async def stop(self, session_id: str) -> dict[str, Any]:
        """Stop a session's CLI; it stays listed and can be resumed.

        Raises:
            SessionError: No session has this id.
        """
        session = self._get(session_id)
        session.stop_presses += 1
        await session.stop()
        return session_status(session, 0)

    async def remove(self, agent_id: str, *, can_undo: bool = False) -> dict[str, Any]:
        """Stop an agent and forget its record. A local conversation goes too, unless can_undo.

        Raises:
            SessionError: No agent has this id, or it is main (main is never removed).
        """
        session = self._get(agent_id)
        if session.record.role is AgentRole.MAIN:
            raise SessionError("Main can't be removed; it stays up while the console runs.")
        await self.remove_helpers(agent_id)
        await session.stop()
        if self._sessions.get(agent_id) is not session:  # Removed twice at once.
            return {"id": agent_id, "removed": True}
        discard_data(self._deps.store.private_root, session.record)
        del self._sessions[agent_id]
        forget_local_data(self._deps.store.folder, session.record, can_undo=can_undo)
        self._deps.bus.forget(agent_id)
        self._save()
        logger.info("Removed agent %s", agent_id)
        await self.tell_removed(session.record)
        return {"id": agent_id, "removed": True}

    def update(self, agent_id: str, changes: dict[str, Any]) -> dict[str, Any]:
        """Rename or retask an agent (a manager main repurposes, spec 7.2).

        Args:
            agent_id: The agent's id.
            changes: New values for name, current_task, progress_pct and/or next_step.

        Returns:
            The agent's status.

        Raises:
            SessionError: No agent has this id, changes is empty, or it names
                another field.
        """
        session = self._get(agent_id)
        apply_update(session.record, changes, self._deps.clock())
        self._save()
        return session_status(session, 0)
