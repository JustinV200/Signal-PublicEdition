"""What ManagedSession does differently for a private agent: where it may launch, and the
check of its model against the local server at every start and switch.

Each function does nothing for an ordinary agent.
"""

import dataclasses
from pathlib import Path
from typing import Any

from claude_sessions.agents import AgentSession, LaunchSpec, PrivateSpec
from claude_sessions.agents.local import EndpointDown, read_server
from claude_sessions.daemon.session.errors import SessionError
from claude_sessions.daemon.session.record import SessionRecord
from claude_sessions.models import (
    Launch,
    ModelRefused,
    Source,
    check_launch,
    load_choices,
    parse_ref,
    read_inputs,
)

# A loopback proxy that forwards to a cloud can't be told from a real server, so only
# these are trusted with private text.
TRUSTED_SERVERS = frozenset({"ollama", "lm_studio", "llama_cpp"})
OWNER_ONLY_FOLDER = 0o700
KEPT_WORDS = "the daemon stopped"


async def why_unavailable(model: str | None) -> str | None:
    """Why the local model `model` can't run a private job now, in words; None when it can.

    Args:
        model: The record's stored model ("local/<id>").
    """
    try:
        ref = parse_ref(model)
        check_launch(Launch(ref, "manager", is_private=True), read_inputs())
    except ModelRefused as error:
        return str(error).rstrip(".")
    try:
        listing = await read_server(load_choices().local.base_url)
    except ModelRefused as error:
        return str(error).rstrip(".")
    except EndpointDown:
        return "no local model is running"
    if listing.server not in TRUSTED_SERVERS:
        return "the local server isn't Ollama, LM Studio or llama.cpp"
    if ref.model not in {found.id for found in listing.models}:
        return f"{ref.model} isn't on the local model server"
    return None


def private_spec(record: SessionRecord, spec: LaunchSpec, root: Path | None) -> LaunchSpec:
    """`spec` with the private agent's tools and data folder, which is made here.

    Raises:
        SessionError: It isn't on a local model, or this daemon keeps no private agents.
    """
    job = record.private
    if job is None:
        return spec
    # Said again here, so it holds even for an adapter that isn't the router.
    if parse_ref(record.model).source is not Source.LOCAL:
        raise SessionError("Private jobs only run on local models.")
    if root is None:
        raise SessionError("This daemon can't run private jobs.")
    folder = root / record.id
    folder.mkdir(parents=True, exist_ok=True, mode=OWNER_ONLY_FOLDER)
    for path in (root, folder):
        path.chmod(OWNER_ONLY_FOLDER)
    return dataclasses.replace(spec, private=PrivateSpec(job.allow, folder))


def guard(record: SessionRecord, agent: AgentSession, model: str | None) -> AgentSession:
    """`agent`, or for a private record the same behind the check of `model`, its launch model."""
    return agent if record.private is None else _CheckedAgent(record, agent, model)


def stop_waiting(record: SessionRecord, is_kept: bool = False) -> None:
    """It was stopped, so it no longer starts by itself.

    Args:
        record: Any agent's.
        is_kept: The daemon stopped it before its first turn, so the next one starts it.
    """
    if record.private is not None:
        record.private.waiting_for = KEPT_WORDS if is_kept else None


def keep_waiting(record: SessionRecord, prompts: list[str]) -> None:
    """Save what a private agent held before its first turn was told, in its own file only:
    one text, as a resume of a job that never began joins them too."""
    record.private.first_prompt = "\n\n".join(prompts)


def hold_start(record: SessionRecord) -> bool:
    """The owner cut a turn off before the first prompt was answered: a restart mustn't run it.

    The prompt is kept, so a resume still sends it. True when the record changed.
    """
    job = record.private
    if job is None or job.first_prompt is None:
        return False
    job.is_held = True
    return True


def note_started(record: SessionRecord) -> bool:
    """The agent has its first prompt, so neither wait nor prompt is kept. True when the
    record changed."""
    job = record.private
    if job is None or job.first_prompt is None:
        return False
    job.first_prompt = job.waiting_for = None
    return True


class _CheckedAgent:
    """An AgentSession that starts and switches only onto a model the local server has."""

    def __init__(self, record: SessionRecord, inner: AgentSession, model: str | None) -> None:
        self._record, self._inner, self._model = record, inner, model

    async def start(self) -> None:
        why = await why_unavailable(self._model)
        if why is not None:
            # A job that was never sent goes back to waiting; a started one just stops.
            if self._record.private.first_prompt is not None:
                self._record.private.waiting_for = why
            raise SessionError(f"The local model isn't available: {why}.")
        await self._inner.start()

    async def set_model(self, model: str) -> None:
        why = await why_unavailable(f"{Source.LOCAL.value}/{model}")
        if why is not None:
            raise SessionError(f"The local model isn't available: {why}.")
        await self._inner.set_model(model)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)
