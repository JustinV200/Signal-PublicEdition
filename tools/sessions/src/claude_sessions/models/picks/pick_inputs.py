"""Gathers what pick() reads: the rules, Claude's usage and the local server's models.

Not part of claude_sessions.models' entry point: it uses daemon.usage_guard, which imports
models. Both outside reads are reused for CACHE_S.
"""

import asyncio
import time
from datetime import datetime
from typing import TYPE_CHECKING, NamedTuple

from claude_sessions.agents import NOT_INSTALLED_WORDS
from claude_sessions.agents.local import EndpointDown, list_local
from claude_sessions.daemon.session import SessionState
from claude_sessions.daemon.usage_guard import UNAVAILABLE, UsageLimits, UsageVerdict, check_usage
from claude_sessions.models import codex_limits
from claude_sessions.models.picks.pick import PickInputs
from claude_sessions.models.picks.usage_band import band
from claude_sessions.models.ref import ModelRef, ModelRefused, Source, source_of
from claude_sessions.models.rules import read_inputs

if TYPE_CHECKING:
    from claude_sessions.daemon.manager import SessionManager

CACHE_S = 60


class LocalList(NamedTuple):
    """One look at the local server: (id, is_loaded) per model, or why it gave none."""

    models: tuple[tuple[str, bool | None], ...]
    problem: str | None = None


# Key (the usage limits, or the server's address) -> (when it was asked, what it said).
_seen: dict[object, tuple[float, object]] = {}
# Usage reads nobody waits for any more; asyncio drops a task that nothing holds.
_late: set[asyncio.Task] = set()


def forget() -> None:
    """Drop what was remembered (tests)."""
    _seen.clear()


def _recent(key: object) -> object | None:
    at, value = _seen.get(key, (0.0, None))
    return value if value is not None and time.monotonic() - at < CACHE_S else None


async def list_local_models(url: str) -> tuple[tuple[str, bool | None], ...]:
    """(id, is_loaded) for each model the local server offers; none when it can't be asked.

    is_loaded is None when the server doesn't say.

    Raises:
        ModelRefused: The address isn't allowed.
        EndpointDown: The server is down, slow or broken.
    """
    return tuple((model.id, model.is_loaded) for model in await list_local(url))


async def local_models(url: str) -> LocalList:
    """What the server offers; never raises. A list is reused for CACHE_S; a failed look isn't,
    so a server just started counts at once."""
    seen = _recent(url)
    if seen is not None:
        return seen
    try:
        listed = LocalList(await list_local_models(url))
    except (ModelRefused, EndpointDown) as error:
        return LocalList((), str(error))
    _seen[url] = (time.monotonic(), listed)
    return listed


def why_not_startable(adapters: object, source: Source) -> str | None:
    """None when something here runs `source`, else the words that say it doesn't.

    Args:
        adapters: The router, or one adapter standing in for Claude.
        source: The source to ask about.
    """
    adapter_for = getattr(adapters, "adapter_for", None)
    if adapter_for is None:
        return None if source is Source.CLAUDE else NOT_INSTALLED_WORDS[source]
    try:
        adapter_for(ModelRef(source, None))
    except ModelRefused as error:
        return str(error)
    return None


async def read_usage(limits: UsageLimits, wait_s: float | None = None) -> UsageVerdict:
    """The usage tool's verdict. A "go" is reused; a pause is asked again each time, so a
    reset or the owner's override counts at once.

    Args:
        limits: The percentages to check with.
        wait_s: For a caller no answer can refuse: how long to wait before going on with
            usage unknown (the tool carries on and its "go" is kept). None: as long as it takes.
    """
    if wait_s is None:
        return await _ask_usage(limits)
    reading = asyncio.ensure_future(_ask_usage(limits))
    _late.add(reading)
    reading.add_done_callback(_late.discard)
    done, _ = await asyncio.wait({reading}, timeout=wait_s)
    return reading.result() if done else UsageVerdict(False, UNAVAILABLE, "")


async def _ask_usage(limits: UsageLimits) -> UsageVerdict:
    verdict = _recent(limits)
    if verdict is None:
        verdict = await check_usage(limits)
        if not verdict.is_pause:
            _seen[limits] = (time.monotonic(), verdict)
    return verdict


def is_local_busy(manager: "SessionManager") -> bool:
    """Whether a local agent is working right now."""
    return any(
        session.record.state is SessionState.WORKING
        and source_of(session.record.model) is Source.LOCAL
        for session in manager.all_sessions()
    )


async def read_pick_inputs(
    today: str | None,
    limits: UsageLimits,
    verdict: UsageVerdict | None,
    manager: "SessionManager",
) -> PickInputs:
    """What pick() chooses from, right now.

    Args:
        today: What this start would use without a pick.
        limits: The settings' default usage limits (the owner's cap is applied here).
        verdict: read_usage's answer, or None when Claude spends no usage here.
        manager: The daemon's agents: which sources it can start, and whether local is busy.
    """
    rules = read_inputs()
    choices = rules.choices
    # A source nothing here can start offers no model, so it's never picked.
    can_use_local = choices.sources[Source.LOCAL] and not why_not_startable(
        manager.adapter, Source.LOCAL
    )
    local = await local_models(choices.local.base_url) if can_use_local else LocalList(())
    codex = await _codex_models(choices.sources[Source.CODEX], manager.adapter)
    bands = {}
    defaults = {"five_hour": limits.five_hour_pct, "seven_day": limits.weekly_pct}
    now = datetime.now().astimezone()
    if verdict is not None:
        bands[Source.CLAUDE] = band(verdict.windows, defaults, choices.usage_cap, now)
    if codex:
        bands[Source.CODEX] = band(codex_limits.windows(), defaults, choices.usage_cap, now)
    return PickInputs(
        rules=rules,
        today=today,
        bands=bands,
        local=tuple(model_id for model_id, _ in local.models),
        local_problem=local.problem,
        is_local_busy=is_local_busy(manager),
        local_unloaded=frozenset(m for m, is_loaded in local.models if is_loaded is False),
        codex=codex,
    )


async def _codex_models(is_on: bool, adapters: object) -> tuple[str, ...]:
    """Codex's models, when it is on, runs here and is signed in."""
    if not is_on or why_not_startable(adapters, Source.CODEX):
        return ()
    adapter = adapters.adapter_for(ModelRef(Source.CODEX, None))
    status = await adapter.status()
    return status.models if status.is_signed_in else ()
