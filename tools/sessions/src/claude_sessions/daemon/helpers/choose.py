"""The model a helper runs on: Signal's pick, and for a review never below the builder's tier.

A review picks the normal way first. A pick that is too weak is replaced by the strongest
allowed model that qualifies, whatever Style or usage says; a named one that is too weak is
refused.
"""

import dataclasses
from typing import TYPE_CHECKING

from claude_sessions.config import load_settings
from claude_sessions.daemon.helpers.ask import HelperAsk
from claude_sessions.daemon.session import (
    BUILD_JOBS,
    REVIEW_JOB,
    SessionError,
    SessionRecord,
    adapter_of,
)
from claude_sessions.daemon.usage_guard import UsageVerdict, guard_verdict, spends_usage
from claude_sessions.ipc.ops.agent_pick import Choice, JobKind, choose_model, pick_inputs_for
from claude_sessions.models import (
    REVIEW_WAITS_WORDS,
    Launch,
    Launched,
    ModelRef,
    ModelRefused,
    PickInputs,
    Source,
    builder_strength,
    check_launch,
    check_review,
    label,
    launch_model,
    load_role_models,
    parse_ref,
    read_inputs,
    review_tier,
)
from claude_sessions.models.abliterated import SWAPPED_WORDS, is_abliterated
from claude_sessions.models.picks import Band
from claude_sessions.models.picks.pick_inputs import why_not_startable
from claude_sessions.roles import HELPER_ROLE

if TYPE_CHECKING:
    from claude_sessions.daemon.manager import SessionManager

# Planners and reviewers start on the strong model (refdocs/agents/managing.md).
STRONG_TODAY = "opus"
CLAUDE_ALIASES = ("opus", "sonnet", "haiku", "fable")
SAY_BUILDER_WORDS = "Say which model built it (builder_model)."
BUILDER_WAITS_WORDS = "A builder hasn't started yet: ask for the review when it reports."
WEAKER_VERSION_WORDS = (
    "Normal version: the abliterated one ranks below it, and a review can't be weaker."
)


async def choose_helper_model(
    manager: "SessionManager", parent: SessionRecord, ask: HelperAsk, without_local: bool = False
) -> Choice:
    """The model for one helper of `parent`.

    Args:
        manager: The daemon's agents.
        parent: The manager it works for.
        ask: What was asked.
        without_local: Leave local models out (a job moving off one).

    Raises:
        SessionError: No model can take the job, a review's builder isn't known, or no
            allowed model is strong enough to review it.
    """
    today = load_role_models().implementer if ask.job in BUILD_JOBS else STRONG_TODAY
    builder = _strongest_builder(manager, parent, ask) if ask.job == REVIEW_JOB else None
    args = {"model": ask.model, "size": ask.size, "prefer": ask.prefer}
    kind = JobKind(ask.job, today, without_local)
    choice = await choose_model(manager, args, False, kind)
    if builder is None:
        return choice
    inputs, verdict = await pick_inputs_for(manager, load_settings(), today, False)
    if _can_review(choice.model, builder, inputs):
        return choice
    if ask.model:
        words = f"{ask.model} is below the builder's tier, so it can't review that work."
        raise SessionError(words)
    return _strongest_reviewer(manager, builder, ask, inputs, without_local, verdict)


def helper_model(model: str | None, job: str) -> Launched:
    """The model a new helper launches on: `model` checked, or the abliterated version the
    owner switched it to. A review keeps the picked one when that version ranks below it:
    the reviewer rule was checked against the picked one.

    Raises:
        SessionError: The rules refuse it.
    """
    try:
        launched = launch_model(model, False, role=HELPER_ROLE, job=job)
        is_swapped = launched.note == SWAPPED_WORDS  # Else the ceiling chose it, not a version.
        if job == REVIEW_JOB and is_swapped and _ranks_below(launched.model, model):
            kept = launch_model(model, False, role=HELPER_ROLE)  # No job: no swap.
            return dataclasses.replace(kept, note=WEAKER_VERSION_WORDS)
    except ModelRefused as error:
        raise SessionError(str(error)) from error
    return launched


def _ranks_below(launched: str | None, picked: str | None) -> bool:
    ranking = read_inputs().ranking
    found, wanted = parse_ref(launched), parse_ref(picked)
    return builder_strength(found, ranking) > builder_strength(wanted, ranking)


async def refuse_if_used_up(
    manager: "SessionManager", model: str | None, verdict: UsageVerdict | None, job: str
) -> None:
    """The usage guard for a helper's model: refuses as create_manager does, in a helper's words.

    Raises:
        SessionError: The model's plan is used up, or nothing runs it.
    """
    try:
        if not spends_usage(adapter_of(manager.adapter, model)):
            return
    except ModelRefused as error:
        raise SessionError(str(error)) from error
    found = await guard_verdict(load_settings(), verdict)
    if found is not None and found.is_pause:
        starts = {REVIEW_JOB: "The review waits", "orchestration": "It wasn't moved"}
        start = starts.get(job, "The helper wasn't started")
        raise SessionError(f"{start}: usage guard: {found.reason}.")


def _strongest_builder(
    manager: "SessionManager", parent: SessionRecord, ask: HelperAsk
) -> ModelRef:
    """The strongest model that built something for `parent`."""
    built = [helper.record for helper in manager.helpers_of(parent.id)]
    built = [record for record in built if record.work.job in BUILD_JOBS]
    if any(record.work.is_waiting for record in built):
        raise SessionError(BUILDER_WAITS_WORDS)
    # A builder's model may have been switched since it started.
    models = [*parent.work.builders, *(record.model for record in built)]
    if ask.builder_model:
        models.append(ask.builder_model)
    if not models:
        raise SessionError(SAY_BUILDER_WORDS)
    try:
        refs = [parse_ref(model) for model in models]
    except ModelRefused as error:
        raise SessionError(str(error)) from error
    ranking = read_inputs().ranking
    return min(refs, key=lambda ref: builder_strength(ref, ranking))


def _can_review(model: str | None, builder: ModelRef, inputs: PickInputs) -> bool:
    """Whether `model`, after the ceiling, may review the builder's work."""
    try:
        ref = parse_ref(model)
        capped = check_launch(Launch(ref, None), inputs.rules)
        check_review(ModelRef(ref.source, capped.model), builder, inputs.rules.ranking)
    except ModelRefused:
        return False
    return True


def _strongest_reviewer(
    manager: "SessionManager",
    builder: ModelRef,
    ask: HelperAsk,
    inputs: PickInputs,
    without_local: bool,
    verdict: UsageVerdict | None,
) -> Choice:
    """The strongest allowed model that qualifies. Fable only when nothing else does, and a
    source with usage left before a used-up one.

    Raises:
        SessionError: None qualifies.
    """
    marked = inputs.rules.choices.abliterated.marked
    listed = {
        Source.CLAUDE: CLAUDE_ALIASES,
        Source.CODEX: inputs.codex,
        Source.LOCAL: () if without_local else inputs.local,
    }
    if ask.prefer == "local":  # "Use local models" is never answered with a cloud one.
        listed = {Source.LOCAL: listed[Source.LOCAL]}
    ranking, found = inputs.rules.ranking, []
    for source, names in listed.items():
        if why_not_startable(manager.adapter, source) is not None:
            continue
        is_spent = inputs.bands.get(source, (Band.PLENTY, ""))[0] is Band.USED_UP
        for name in names:
            ref = ModelRef(source, name)
            if is_abliterated(ref, marked) or not _can_review(ref.stored, builder, inputs):
                continue
            capped = ModelRef(source, check_launch(Launch(ref, None), inputs.rules).model)
            tier = review_tier(capped, ranking)
            found.append(((name == "fable", is_spent, tier or float("inf")), capped))
    if not found:
        raise SessionError(REVIEW_WAITS_WORDS)
    ref = min(found, key=lambda entry: entry[0])[1]
    why = (
        f"The builder is {label(builder)}, so this review takes {label(ref)}, the strongest "
        "allowed model."
    )
    return Choice(ref.stored, why, verdict)
