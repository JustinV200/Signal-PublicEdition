"""The model menu's rows for one agent: what it could switch to, and why not.

The rules live here, in switch_checks.py and in check_launch, never in the page: it draws
the `refused` text it gets. switch_model.py and subagent_model.py refuse by the same
functions.
"""

import asyncio
from datetime import datetime
from typing import TYPE_CHECKING, Any

from claude_sessions.config import load_settings
from claude_sessions.daemon.lifecycle.switch_checks import (
    NOT_RUNNING_WORDS,
    OPEN_ELSEWHERE_WORDS,
    model_refusal,
    read_claude_usage,
    source_refusal,
)
from claude_sessions.daemon.session import (
    SWITCHING_WORDS,
    ManagedSession,
    SessionError,
    adapter_of,
)
from claude_sessions.daemon.usage_guard import (
    UNAVAILABLE,
    UsageVerdict,
    spends_usage,
    usage_limits,
)
from claude_sessions.models import (
    ModelRef,
    ModelRefused,
    RuleInputs,
    Source,
    label,
    parse_ref,
    read_inputs,
    source_of,
)
from claude_sessions.models.abliterated import needs_restart
from claude_sessions.models.catalog import catalog
from claude_sessions.models.picks import UNKNOWN_WORDS, band
from claude_sessions.models.picks.pick_inputs import why_not_startable
from claude_sessions.models.rules import OFF_WORDS

if TYPE_CHECKING:
    from claude_sessions.daemon.manager import SessionManager

RESTARTS_WORDS = "Restarts from notes."
LOADED_WORDS = "Loaded."
NOT_LOADED_WORDS = "Not loaded yet, so the first reply is slow."
USAGE_UNREAD_WORDS = "not read."
# These name no single model; they stay in Settings.
NOT_ONE_MODEL = frozenset({"default", "best", "opusplan"})
GROUP_TITLES = {Source.CLAUDE: "Claude", Source.CODEX: "Codex", Source.LOCAL: "Local, on this PC"}
# The sources the menu always lists; the agent's own is listed whatever it is, and Codex
# while it is on.
MENU_SOURCES = (Source.CLAUDE, Source.LOCAL)


def whole_refusal(session: ManagedSession) -> str | None:
    """Why this agent's model can't change at all right now, or None."""
    if session.hold is not None:
        return SWITCHING_WORDS
    if not session.is_live:
        return NOT_RUNNING_WORDS
    return None if session.can_control else OPEN_ELSEWHERE_WORDS


async def switch_options(manager: "SessionManager", agent_id: str) -> dict[str, Any]:
    """The menu for one agent: {usage, refused, groups}.

    Raises:
        SessionError: There is no such agent, or the models can't be listed.
    """
    session = manager.session(agent_id)
    inputs = read_inputs()
    # Both at once: each can take seconds, and the menu waits for both.
    verdict, listed = await asyncio.gather(
        read_claude_usage(manager, inputs), _list_models(manager, inputs)
    )
    groups = _groups(listed, manager, session, inputs, verdict)
    usage = _usage_words(manager, session, inputs, verdict)
    return {"usage": usage, "refused": whole_refusal(session), "groups": groups}


async def read_groups(
    manager: "SessionManager",
    session: ManagedSession,
    inputs: RuleInputs,
    usage: UsageVerdict | None = None,
) -> list[dict[str, Any]]:
    """The menu's groups, one per source. `usage` None: unknown, which counts as allowed.

    Raises:
        SessionError: The models can't be listed.
    """
    listed = await _list_models(manager, inputs)
    return _groups(listed, manager, session, inputs, usage)


async def _list_models(manager: "SessionManager", inputs: RuleInputs) -> dict[str, Any]:
    """The catalog's sources and models.

    Raises:
        SessionError: They can't be listed.
    """
    try:
        return await catalog(inputs, manager.adapter)
    except ModelRefused as error:
        raise SessionError(str(error)) from error


def _groups(
    listed: dict[str, Any],
    manager: "SessionManager",
    session: ManagedSession,
    inputs: RuleInputs,
    usage: UsageVerdict | None,
) -> list[dict[str, Any]]:
    """read_groups, once the models are listed."""
    rows = {Source(row["source"]): row for row in listed["sources"]}
    mine = source_of(session.record.model)
    if session.record.is_private:  # Nothing else is even listed for a private job.
        sources = [Source.LOCAL]
    else:
        codex = [Source.CODEX] if inputs.choices.sources[Source.CODEX] else []
        sources = [s for s in Source if s in MENU_SOURCES or s in (mine, *codex)]
    usage = usage or UsageVerdict(False, UNAVAILABLE, "")
    return [_group(rows[source], manager, session, inputs, usage) for source in sources]


def _group(
    row: dict[str, Any],
    manager: "SessionManager",
    session: ManagedSession,
    inputs: RuleInputs,
    usage: UsageVerdict,
) -> dict[str, Any]:
    """One source's group. Of several reasons, the one that stays true longest is said."""
    source = Source(row["source"])
    current = _current_ref(session)
    how = "live" if source is current.source else "restart"
    refused, is_listed = _cannot_run(row, manager, inputs), True
    if refused is not None:
        is_listed = False
    elif row["is_signed_in"] is False:
        refused = f"{source.title} isn't signed in."
    elif how == "restart" and whole_refusal(session) is None:
        refused = source_refusal(manager, session, source, usage, inputs)
    models = row["models"] if is_listed else []
    # A move to or from an abliterated model restarts the agent even within its source.
    busy = None
    if how == "live" and whole_refusal(session) is None:
        busy = source_refusal(manager, session, source, usage, inputs)
    return {
        "source": source.value,
        "title": GROUP_TITLES[source],
        "how": how,
        "refused": refused,
        "options": _options(models, how, session, inputs, source, busy),
    }


def _cannot_run(row: dict[str, Any], manager: "SessionManager", inputs: RuleInputs) -> str | None:
    """Why the source has no rows at all: off, nothing here runs it, or it gave no list."""
    source = Source(row["source"])
    if not inputs.choices.sources[source]:
        return OFF_WORDS[source]
    words = why_not_startable(manager.adapter, source)
    if words is not None:
        return words
    return None if row["models"] else row["problem"]


def _current_ref(session: ManagedSession) -> ModelRef:
    """The agent's own model; a name no source accepts (a hand-edited file) stays as it is."""
    try:
        return parse_ref(session.record.model)
    except ModelRefused:
        return ModelRef(source_of(session.record.model), session.record.model)


def _options(
    models: list[dict[str, Any]],
    how: str,
    session: ManagedSession,
    inputs: RuleInputs,
    source: Source,
    busy: str | None,
) -> list[dict[str, Any]]:
    """The group's rows in the catalog's order. The current model is always one of them."""
    current = _current_ref(session)
    found = []
    has_current = False
    for model in models:
        ref = parse_ref(model["ref"])
        is_current = source is current.source and _same(ref, current)
        if ref.model in NOT_ONE_MODEL and not is_current:
            continue
        has_current = has_current or is_current
        note = {True: LOADED_WORDS, False: NOT_LOADED_WORDS}.get(model.get("is_loaded"))
        found.append(_option(ref, how, session, inputs, is_current, model["tier"], note, busy))
    if source is current.source and not has_current:
        tier = inputs.ranking.tier_of(current)
        found.append(_option(current, how, session, inputs, True, tier, None, busy))
    return found


def _same(one: ModelRef, other: ModelRef) -> bool:
    """One model, where no name and "default" both mean Claude's default."""
    return (one.model or "default") == (other.model or "default")


def _option(
    ref: ModelRef,
    how: str,
    session: ManagedSession,
    inputs: RuleInputs,
    is_current: bool,
    tier: int | None,
    note: str | None,
    busy: str | None,
) -> dict[str, Any]:
    marked = inputs.choices.abliterated.marked
    refused = model_refusal(ref, session.record.role.value, inputs, session.record.is_private)
    if not is_current and needs_restart(session.record.model, ref, marked):
        how, refused = "restart", busy or refused
        note = " ".join(filter(None, (RESTARTS_WORDS, note)))
    return {
        "ref": ref.stored or "default",
        "label": label(ref, marked),
        "tier": tier,
        "how": how,
        "is_current": is_current,
        "refused": refused,
        "note": note,
    }


def _usage_words(
    manager: "SessionManager", session: ManagedSession, inputs: RuleInputs, verdict: UsageVerdict
) -> str | None:
    """ "Claude weekly 74% used, resets Thu 09:00.", or None when Claude spends nothing here."""
    if session.record.is_private or not inputs.choices.sources[Source.CLAUDE]:
        return None
    try:
        if not spends_usage(adapter_of(manager.adapter, None)):
            return None
    except ModelRefused:
        return None
    cap = inputs.choices.usage_cap
    defaults = usage_limits(load_settings(), None)
    limits = {"five_hour": defaults.five_hour_pct, "seven_day": defaults.weekly_pct}
    words = band(verdict.windows, limits, cap, datetime.now().astimezone())[1]
    return USAGE_UNREAD_WORDS if words == UNKNOWN_WORDS else f"{words}."
