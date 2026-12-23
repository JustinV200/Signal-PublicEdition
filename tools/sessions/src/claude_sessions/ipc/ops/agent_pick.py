"""Which model a new manager gets: the named one, else Signal's pick (models.pick), with why.

A helper module beside the groups, so the registry doesn't take it for an op. Daemon code
is imported inside the functions, as ops do.
"""

import dataclasses
from typing import TYPE_CHECKING, Any, get_args

from claude_sessions.ipc.ops.agent_args import MODEL
from claude_sessions.ipc.ops.spec import ArgSpec
from claude_sessions.ipc.protocol import ProtocolError
from claude_sessions.models.picks import NOT_LOADED_WORDS, Prefer, Size

if TYPE_CHECKING:
    from claude_sessions.daemon.manager import SessionManager
    from claude_sessions.daemon.usage_guard import UsageVerdict
    from claude_sessions.models import PickInputs
    from claude_sessions.models.picks import Job

MAX_WHY_CHARS = 200
# The caller's why plus Signal's sentence; only the caller's part is ever cut to fit.
MAX_LABEL_WHY_CHARS = 400
CUT_MARK = "..."
# A forced or uncapped start can't be refused over usage, so it barely waits for the reading:
# with a slow worktree add on top, the client's 30 s reply limit would pass.
UNREFUSABLE_WAIT_S = 5.0
BY_NAME_WORDS = "Asked for by name."
TODAY_WORDS = "Today's model: no other source can take this job."


def _one_of(name: str, allowed: tuple[str, ...]):
    def check(value: str) -> None:
        if value not in allowed:
            raise ProtocolError(f"{name} must be one of: {', '.join(filter(None, allowed))}")

    return check


SIZE = ArgSpec("size", str, is_required=False, check=_one_of("size", get_args(Size)))
PREFER = ArgSpec("prefer", str, is_required=False, check=_one_of("prefer", get_args(Prefer)))
WHY = ArgSpec("why", str, is_required=False, max_chars=MAX_WHY_CHARS)


@dataclasses.dataclass(frozen=True)
class Choice:
    """The model to ask for (None: the manager setting), why, the usage answer the pick
    used, so the guard doesn't ask again, and the local model it passed over only because
    one is busy."""

    model: str | None
    why: str
    verdict: "UsageVerdict | None" = None
    waits_for: str | None = None


@dataclasses.dataclass(frozen=True)
class JobKind:
    """What a pick is for, when it isn't a new manager.

    Attributes:
        job: The job.
        today: What it would run on without a pick.
        without_local: Leave local models out (a job moving off one).
    """

    job: "Job"
    today: str
    without_local: bool = False


async def choose_model(
    manager: "SessionManager", args: dict[str, Any], is_forced: bool, kind: JobKind | None = None
) -> Choice:
    """The model for create_manager's args, or for a `kind` of job.

    Args:
        manager: The daemon's agents.
        args: size, prefer, why and model, each optional.
        is_forced: force=true: usage never refuses, though it still steers.
        kind: None for a manager.

    Raises:
        SessionError: No model can take the job.
    """
    named = args.get(MODEL.name)
    given = clean_why(args.get(WHY.name, ""))
    if named:
        return Choice(named, _joined(given, await _named_why(named)))
    from claude_sessions.config import load_settings
    from claude_sessions.daemon.session import SessionError
    from claude_sessions.models import NothingAllowed, Source, load_choices, load_role_models, pick
    from claude_sessions.models.picks.pick_inputs import why_not_startable

    today = kind.today if kind else load_role_models().manager
    size = args.get(SIZE.name, "normal")
    prefer = args.get(PREFER.name, "")
    # A small job's manager does the building itself; any other one orchestrates.
    job = kind.job if kind else ("building" if size == "small" else "orchestration")
    inputs, verdict = await pick_inputs_for(manager, load_settings(), today, is_forced)
    if kind and kind.without_local:
        inputs = _without_local(inputs)
    try:
        chosen = pick(job, size, prefer, inputs)
    except NothingAllowed as error:
        choices = load_choices()
        if prefer == "local" and choices.sources[Source.LOCAL]:
            # "No local model is running" would be the wrong reason when nothing runs one.
            words = why_not_startable(manager.adapter, Source.LOCAL)
            raise SessionError(words or str(error)) from error
        if prefer == "local" or not choices.sources[Source.CLAUDE]:
            raise SessionError(str(error)) from error
        # Claude is on but used up: today's launch, so the usage guard answers as it always has.
        return Choice(today, _joined(given, TODAY_WORDS), verdict)
    waits_for = _passed_over((job, size, prefer), inputs, chosen.ref)
    return Choice(chosen.ref.stored, _joined(given, chosen.why), verdict, waits_for)


def _passed_over(ask: tuple, inputs: "PickInputs", chosen: Any) -> str | None:
    """The local model the pick would have taken had none been busy, or None."""
    from claude_sessions.models import NothingAllowed, Source, pick

    if not inputs.is_local_busy or chosen.source is Source.LOCAL:
        return None
    try:
        ref = pick(*ask, dataclasses.replace(inputs, is_local_busy=False)).ref
    except NothingAllowed:
        return None
    return ref.stored if ref.source is Source.LOCAL else None


def _without_local(inputs: "PickInputs") -> "PickInputs":
    """The same inputs with Local off, so no rule can take a local model."""
    from claude_sessions.models import Source

    choices = inputs.rules.choices
    choices = dataclasses.replace(choices, sources={**choices.sources, Source.LOCAL: False})
    rules = dataclasses.replace(inputs.rules, choices=choices)
    return dataclasses.replace(inputs, rules=rules, local=(), local_unloaded=frozenset())


def clean_why(why: str) -> str:
    """A caller's why as one line of printing characters: it is shown beside the model."""
    return " ".join("".join(c for c in why if c.isprintable() or c.isspace()).split())


def _joined(given: str, own: str) -> str:
    """The caller's why, then Signal's own sentence (usage, the ceiling, not loaded)."""
    if not given:
        return own
    if not given.endswith((".", "!", "?")):
        given += "."
    room = max(MAX_LABEL_WHY_CHARS - len(own) - 1, len(CUT_MARK))
    if len(given) > room:
        given = given[: room - len(CUT_MARK)].rstrip() + CUT_MARK
    return f"{given} {own}"


async def pick_inputs_for(
    manager: "SessionManager", settings: Any, today: str, is_forced: bool
) -> tuple["PickInputs", "UsageVerdict | None"]:
    """(what pick() reads, the usage verdict or None when Claude spends nothing here)."""
    from claude_sessions.daemon.session import adapter_of
    from claude_sessions.daemon.usage_guard import spends_usage, usage_limits
    from claude_sessions.models import ModelRefused, Source, load_choices
    from claude_sessions.models.choices import NO_CAP
    from claude_sessions.models.picks import Band
    from claude_sessions.models.picks.pick_inputs import read_pick_inputs, read_usage

    choices = load_choices()
    verdict = None
    try:
        is_spending = spends_usage(adapter_of(manager.adapter, None))
    except ModelRefused:
        is_spending = False  # Nothing here runs Claude.
    if is_spending and choices.sources[Source.CLAUDE]:
        wait_s = UNREFUSABLE_WAIT_S if is_forced or choices.usage_cap == NO_CAP else None
        verdict = await read_usage(usage_limits(settings, choices.usage_cap), wait_s)
    limits = usage_limits(settings, None)
    inputs = await read_pick_inputs(today, limits, verdict, manager)
    level, words = inputs.bands.get(Source.CLAUDE, (Band.PLENTY, ""))
    if is_forced and level is Band.USED_UP:
        inputs = dataclasses.replace(inputs, bands={Source.CLAUDE: (Band.LOW, words)})
    return inputs, verdict


async def _named_why(model: str) -> str:
    """BY_NAME_WORDS, plus the ceiling's words when it lowers the model, and the warning for a
    local model that isn't loaded.

    Raises:
        SessionError: It names a local model and the server gave no list: its own reason.
    """
    from claude_sessions.daemon.session import SessionError
    from claude_sessions.models import (
        Launch,
        ModelRefused,
        Source,
        check_launch,
        parse_ref,
        read_inputs,
    )
    from claude_sessions.models.picks.pick_inputs import local_models

    try:
        ref = parse_ref(model)
        inputs = read_inputs()
        capped = check_launch(Launch(ref, None), inputs)
    except ModelRefused:
        return BY_NAME_WORDS  # The launch refuses it in its own words.
    words = [BY_NAME_WORDS, capped.words]
    if ref.source is Source.LOCAL:
        listed = await local_models(inputs.choices.local.base_url)
        if listed.problem:
            raise SessionError(listed.problem)
        words.append(NOT_LOADED_WORDS if dict(listed.models).get(ref.model) is False else None)
    return " ".join(part for part in words if part)
