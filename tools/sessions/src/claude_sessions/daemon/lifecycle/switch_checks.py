"""Why an agent can't move to a model of another source: one set of checks for the model
menu (switch_options.py) and the switch itself (switch.py), so they can't disagree.

What needs an await (Claude's usage, the local server's list) is read first and passed in;
the checks themselves have none, so nothing changes between them and what follows.
"""

from datetime import datetime
from typing import TYPE_CHECKING

from claude_sessions.agents.local import EndpointDown, list_local
from claude_sessions.config import load_settings
from claude_sessions.daemon.context import is_clearing
from claude_sessions.daemon.lifecycle.reload import has_running_subagent
from claude_sessions.daemon.session import (
    NOT_BEGUN_WORDS,
    READY_STATES,
    SWITCHING_WORDS,
    ManagedSession,
    SessionError,
    adapter_of,
    refuse_room_relaunch,
    settings_refusal,
)
from claude_sessions.daemon.usage_guard import (
    UNAVAILABLE,
    UsageVerdict,
    spends_usage,
    usage_limits,
)
from claude_sessions.models import (
    Launch,
    ModelRef,
    ModelRefused,
    RuleInputs,
    Source,
    check_launch,
    label,
    source_of,
)
from claude_sessions.models.picks import Band, band
from claude_sessions.models.picks.pick_inputs import read_usage, why_not_startable
from claude_sessions.models.pins import checks
from claude_sessions.models.rules import OFF_WORDS, PRIVATE_WORDS

if TYPE_CHECKING:
    from claude_sessions.daemon.manager import SessionManager

NOT_RUNNING_WORDS = "It isn't running, so its model can't change."
OPEN_ELSEWHERE_WORDS = (
    "It's open in VS Code or a terminal, so its model can't change from here. "
    "Close it there and resume it first."
)
ABOVE_CAP_WORDS = "Above the highest model agents may use ({})."
CLEARING_WORDS = "It's being cleared. Wait, then switch."
MOVING_OFF_WORDS = "It's being moved off its local model. Wait, then switch."
NOT_IDLE_WORDS = "It's working, or one of its subagents is. Stop its turn or wait, then switch."
USED_UP_WORDS = "Claude is used up{until}."
OWN_USED_UP_WORDS = "Claude is used up{until}, so it can't write its notes."
NOT_LISTED_WORDS = "The local server no longer lists {}."
# A press is answered within the console's 30 s, so a slow usage tool isn't waited for.
USAGE_WAIT_S = 5


def model_refusal(
    ref: ModelRef, role: str, inputs: RuleInputs, is_private: bool = False
) -> str | None:
    """Why the rules won't take `ref` as it is, or None.

    A model check_launch would only lower is refused too: a press never gets another model.
    """
    try:
        capped = check_launch(Launch(ref, role, is_private), inputs)
    except ModelRefused as error:
        return str(error)
    return ABOVE_CAP_WORDS.format(inputs.ceiling) if capped.words else None


async def read_claude_usage(manager: "SessionManager", inputs: RuleInputs) -> UsageVerdict:
    """The usage tool's verdict on Claude; "unavailable" (which counts as allowed) when
    Claude spends nothing here or the tool is slow."""
    unknown = UsageVerdict(False, UNAVAILABLE, "")
    if not inputs.choices.sources[Source.CLAUDE]:
        return unknown
    try:
        if not spends_usage(adapter_of(manager.adapter, None)):
            return unknown
    except ModelRefused:
        return unknown
    limits = usage_limits(load_settings(), inputs.choices.usage_cap)
    return await read_usage(limits, USAGE_WAIT_S)


async def look_for(inputs: RuleInputs, target: ModelRef) -> tuple[str | None, int | None]:
    """Whether the local server still lists a local target.

    Returns:
        (why it can't be used or None, its context in tokens when known); (None, None)
        for another source's model.
    """
    if target.source is not Source.LOCAL or not inputs.choices.sources[Source.LOCAL]:
        return None, None
    try:
        listed = await list_local(inputs.choices.local.base_url)
    except (ModelRefused, EndpointDown) as error:
        return str(error), None
    found = next((model for model in listed if model.id == target.model), None)
    if found is None:
        return NOT_LISTED_WORDS.format(label(target)), None
    return None, found.context


async def why_file_refused(inputs: RuleInputs, target: ModelRef) -> str | None:
    """Why a local target's file rules it out, or None. Can take minutes (it may be hashed),
    so the switch asks in its own task, never while the press waits."""
    try:
        await checks.require(target, inputs.choices)
    except (ModelRefused, OSError) as error:
        return str(error)
    return None


def why_not_switchable(
    manager: "SessionManager",
    session: ManagedSession,
    target: ModelRef,
    usage: UsageVerdict,
    inputs: RuleInputs,
    is_under_way: bool = False,
) -> str | None:
    """Why the agent can't move to `target` now, or None. No await in here.

    Args:
        manager: The daemon's agents.
        session: The agent.
        target: A model that needs a restart: another source's, or to or from an abliterated one.
        usage: read_claude_usage's answer.
        inputs: The rules' inputs.
        is_under_way: The check again after the notes: the hold and waiting messages are
            the switch's own.
    """
    record = session.record
    return (
        source_refusal(manager, session, target.source, usage, inputs, is_under_way)
        or model_refusal(target, record.role.value, inputs, record.is_private)
        or settings_refusal(session, target.stored)
    )


def unusable_source(manager: "SessionManager", source: Source, inputs: RuleInputs) -> str | None:
    """Why no agent can run on `source` here, or None."""
    # Off before it can't start: of several reasons, the one that stays true longest.
    words = OFF_WORDS[source] if not inputs.choices.sources[source] else None
    return words or why_not_startable(manager.adapter, source)


def source_refusal(
    manager: "SessionManager",
    session: ManagedSession,
    source: Source,
    usage: UsageVerdict,
    inputs: RuleInputs,
    is_under_way: bool = False,
) -> str | None:
    """Why the agent can't move to any model of `source` now, or None (see why_not_switchable)."""
    if session not in manager.all_sessions() or session.agent is None:
        return NOT_RUNNING_WORDS  # is_live isn't enough: a Stop clears the agent first.
    if not session.can_control:
        return OPEN_ELSEWHERE_WORDS
    try:
        refuse_room_relaunch(session.record)
    except SessionError as error:
        return str(error)
    if session.hold is not None and not is_under_way:
        return SWITCHING_WORDS
    # Before anything that could pass: its notes would be written for a cloud model.
    if session.record.is_private and source is not Source.LOCAL:
        return PRIVATE_WORDS
    if is_clearing(session.record.id):
        return CLEARING_WORDS
    if session.record.id in manager.falling_back:
        return MOVING_OFF_WORDS
    if session.has_unsent_job:  # A move starts from the old model's notes: it has none.
        return NOT_BEGUN_WORDS
    is_busy = (
        session.record.state not in READY_STATES
        or (session.queued_count > 0 and not is_under_way)
        or has_running_subagent(session)
    )
    if is_busy:
        return NOT_IDLE_WORDS
    words = unusable_source(manager, source, inputs)
    if words is not None:
        return words
    return used_up_refusal(session, source, usage, inputs)


def used_up_refusal(
    session: ManagedSession, source: Source, usage: UsageVerdict, inputs: RuleInputs
) -> str | None:
    """Claude used up, as the target or as the model that has to write the notes."""
    defaults = usage_limits(load_settings(), None)
    limits = {"five_hour": defaults.five_hour_pct, "seven_day": defaults.weekly_pct}
    now = datetime.now().astimezone()
    level, words = band(usage.windows, limits, inputs.choices.usage_cap, now)
    if level is not Band.USED_UP:
        return None
    resets = words.rpartition(", resets ")
    until = f" until {resets[2]}" if resets[1] else ""
    if source is Source.CLAUDE:
        return USED_UP_WORDS.format(until=until)
    if source_of(session.record.model) is Source.CLAUDE:
        return OWN_USED_UP_WORDS.format(until=until)
    return None
