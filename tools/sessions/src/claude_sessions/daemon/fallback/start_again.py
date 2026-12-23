"""start_again: restart an agent's job as a new conversation on another model.

The seam with moving an agent between sources (U4b): both end in "stop, change the record's
model and conversation, launch with a prompt that carries the job". U4b's switch for a
stopped or used-up agent can call this with replacement_prompt().
"""

import uuid
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from claude_sessions.agents import LaunchSpec
from claude_sessions.daemon.lifecycle import start_saved
from claude_sessions.daemon.session import BUILD_JOBS, ManagedSession, SessionError, SessionState
from claude_sessions.models import ModelRefused, load_choices, parse_ref
from claude_sessions.models.pins import checks
from claude_sessions.repos import RepoNotFoundError, require_inside_roots

if TYPE_CHECKING:
    from claude_sessions.daemon.manager import SessionManager


STOPPED_WORDS = "It was stopped meanwhile, so it wasn't moved."


async def start_again(
    manager: "SessionManager",
    session: ManagedSession,
    model: str | None,
    why: str,
    prompt: str,
    on_stopped: Callable[[], None] = lambda: None,
) -> None:
    """Stop `session` and launch its job anew on `model`, in the same record and folder.

    A job still waiting for its first turn starts with its own saved messages instead of
    `prompt`. The caller has checked the model. Queued messages are dropped, as on any stop.
    `on_stopped` runs once the old process is gone and the launch is certain to be tried.

    Raises:
        SessionError: It was stopped or removed meanwhile, or the launch failed (it is then
            in error).
    """
    record = session.record
    stops = session.stop_count  # Before the check: a Stop during it wins.
    try:
        await checks.require(parse_ref(model), load_choices())
    except (ModelRefused, OSError) as error:
        raise SessionError(str(error)) from error  # The old process is left as it is.
    record.work.is_waiting = True  # The helper service leaves it alone while it has no process.
    await session.stop(keeps_first=True)
    record.work.is_waiting = False
    if manager.by_id().get(record.id) is not session:
        raise SessionError("It was removed meanwhile, so it wasn't moved.")
    if session.stop_count != stops + 1:  # Someone else's Stop, which wins.
        session.set_state(SessionState.STOPPED)  # Told again, so a helper's end is reported.
        raise SessionError(STOPPED_WORDS)
    on_stopped()
    record.model, record.model_why = model, why
    # A new conversation on another source: nothing of the old one's counts.
    record.claude_session_id = str(uuid.uuid4())
    record.ctx_pct, record.compaction_count, record.cli_total_usd = None, 0, 0.0
    record.last_handoff, record.current_task, record.last_texts = None, None, []
    parent = manager.by_id().get(record.parent)
    if parent is not None and record.work.job in BUILD_JOBS:
        parent.record.work.add_builder(model or "default")  # Before launch saves.
    try:
        cwd = require_inside_roots(Path(record.repo_path), manager.repo_roots)
        if record.first_prompts:
            start_saved(manager, session)
        else:
            spec = LaunchSpec(
                cwd, model, record.permission_mode, session_id=record.claude_session_id
            )
            session.launch(prompt, spec)
    except (RepoNotFoundError, SessionError) as error:
        record.error = str(error)
        session.set_state(SessionState.ERROR)
        raise SessionError(str(error)) from error
