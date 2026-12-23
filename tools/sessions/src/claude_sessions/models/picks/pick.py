"""pick: the model a job runs on, from Style, Sources and usage left, and the sentence why.

Pure: pick_inputs.py gathers what it reads. It only chooses; check_launch (rules.py) stays
the gate, so a pick it would refuse is never returned.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field

from claude_sessions.models.abliterated import is_abliterated
from claude_sessions.models.picks.claude_table import Job, Prefer, Size, claude_choice
from claude_sessions.models.picks.labels import label
from claude_sessions.models.picks.usage_band import Band
from claude_sessions.models.ref import ModelRef, ModelRefused, Source, parse_ref
from claude_sessions.models.rules import Launch, RuleInputs, check_launch

NOT_LOADED_WORDS = "Not loaded yet, so the first reply is slow."
BUILDING = "building"
NO_LOCAL_WORDS = "The local server has no model Signal can use."
ONLY_ABLITERATED_WORDS = (
    "Only abliterated local models are listed, and Signal never picks one by itself. "
    "Name one to use it."
)


class NothingAllowed(ValueError):
    """No model can take the job now; str() is the sentence the owner sees."""


@dataclass(frozen=True)
class PickInputs:
    """What a pick is made from.

    Attributes:
        rules: The settings, ranking and ceiling.
        today: What this start would use without a pick (None: Claude's default).
        bands: Usage left and its words per source; a source without one has plenty.
        local: The local server's model ids.
        is_local_busy: A local agent is working.
        codex: Codex's model ids; empty when it isn't installed or signed in.
        local_unloaded: The local ids known not to be loaded.
        local_problem: Why the local server gave no list, in its own words.
    """

    rules: RuleInputs
    today: str | None
    bands: Mapping[Source, tuple[Band, str]] = field(default_factory=dict)
    local: tuple[str, ...] = ()
    is_local_busy: bool = False
    codex: tuple[str, ...] = ()
    local_unloaded: frozenset[str] = frozenset()
    local_problem: str | None = None


@dataclass(frozen=True)
class Pick:
    """The chosen model (the rules may still cap a Claude one at the ceiling) and why."""

    ref: ModelRef
    why: str


@dataclass(frozen=True)
class _Ask:
    job: Job
    size: Size
    prefer: Prefer
    inputs: PickInputs
    # What was passed over; added to the winner's why.
    notes: list[str] = field(default_factory=list)


def pick(job: Job, size: Size, prefer: Prefer, inputs: PickInputs) -> Pick:
    """The first rule's model that the fixed rules accept.

    Args:
        job: What the agent is for.
        size: How big the job is.
        prefer: "local" or "best" when asked for in words, else "".
        inputs: The settings, usage and models.

    Raises:
        NothingAllowed: No source can take it, or "local" was asked for and can't be.
    """
    ask = _Ask(job, size, prefer, inputs)
    if prefer == "local":
        return _asked_local(ask)
    for rule in (_owners_pick, _local_first, _claude, _codex, _local_fallback):
        if (chosen := rule(ask)) is not None:
            return chosen
    raise NothingAllowed(_nothing_words(ask))


def _accept(ref: ModelRef, why: str, ask: _Ask) -> Pick | None:
    """The pick, or None when the rules refuse the model."""
    try:
        capped = check_launch(Launch(ref, None), ask.inputs.rules)
    except ModelRefused:
        return None
    is_unloaded = ref.source is Source.LOCAL and ref.model in ask.inputs.local_unloaded
    extra = [capped.words, NOT_LOADED_WORDS if is_unloaded else None, *ask.notes]
    return Pick(ref, " ".join([why, *(words for words in extra if words)]))


def _trialled(job: str, inputs: PickInputs) -> ModelRef | None:
    """The listed local model that passed the job's trial, or None; never an abliterated one."""
    trial = inputs.rules.choices.trials.get(job)
    if trial is None:
        return None
    ref = parse_ref(trial.model)
    is_usable = ref.source is Source.LOCAL and ref.model in inputs.local
    marked = inputs.rules.choices.abliterated.marked
    return ref if is_usable and not is_abliterated(ref, marked) else None


def _asked_local(ask: _Ask) -> Pick:
    """ "Use local models": a loaded one, else the job's trialled one.

    Raises:
        NothingAllowed: Local is off, or there is neither.
    """
    inputs = ask.inputs
    marked = inputs.rules.choices.abliterated.marked
    own = [m for m in inputs.local if not is_abliterated(ModelRef(Source.LOCAL, m), marked)]
    ready = [model for model in own if model not in inputs.local_unloaded]
    ref = ModelRef(Source.LOCAL, ready[0]) if ready else _trialled(ask.job, inputs)
    try:
        # With no model to name yet, this still says when Local is off.
        check_launch(Launch(ref or ModelRef(Source.LOCAL, None), None), inputs.rules)
    except ModelRefused as error:
        raise NothingAllowed(str(error)) from error
    if ref is None:
        if not inputs.local:
            raise NothingAllowed(inputs.local_problem or NO_LOCAL_WORDS)
        if not own:
            raise NothingAllowed(ONLY_ABLITERATED_WORDS)
        names = ", ".join(own)
        raise NothingAllowed(f"No local model is loaded. Load one of these first: {names}.")
    return _accept(ref, "Asked to use local models.", ask)


def _owners_pick(ask: _Ask) -> Pick | None:
    """The job's pick in Settings > Models > Advanced."""
    stored = ask.inputs.rules.choices.roles.get(ask.job)
    if stored is None or ask.prefer == "best":  # "The best", said for this job, beats it.
        return None
    ref = parse_ref(stored)
    skipped = f"Your {ask.job} pick, {label(ref)}, was skipped"
    offered = {Source.LOCAL: ask.inputs.local, Source.CODEX: ask.inputs.codex}
    if ref.source in offered and ref.model not in offered[ref.source]:
        ask.notes.append(f"{skipped}: it isn't offered right now.")
        return None
    level, words = ask.inputs.bands.get(Source.CLAUDE, (Band.PLENTY, ""))
    is_spent = ref.source is Source.CLAUDE and level is Band.USED_UP
    # Used up moves to a source that can take it; with none, the usage guard answers.
    if is_spent and (_codex(ask) or _local_fallback(ask)):
        ask.notes.append(f"{skipped}: {words}.")
        return None
    chosen = _accept(ref, f"Your {ask.job} pick in Settings > Models.", ask)
    if chosen is None:
        ask.notes.append(f"{skipped}: the rules don't allow it now.")
    return chosen


def _local_first(ask: _Ask) -> Pick | None:
    """Normal and small building goes to the loaded model that passed its trial."""
    style = ask.inputs.rules.choices.style
    if "best" in (style, ask.prefer) or ask.job != BUILDING or ask.size == "hard":
        return None
    ref = _trialled(BUILDING, ask.inputs)
    if ref is None or ref.model in ask.inputs.local_unloaded:
        return None
    chosen = _accept(ref, f"Local first: {ref.model} passed its building trial.", ask)
    if chosen is None or not ask.inputs.is_local_busy:
        return chosen
    ask.notes.append("The local model is busy.")
    return None


def _claude(ask: _Ask) -> Pick | None:
    """Claude by claude_table, unless it is used up."""
    usage = ask.inputs.bands.get(Source.CLAUDE, (Band.PLENTY, ""))
    if usage[0] is Band.USED_UP:
        return None
    style = ask.inputs.rules.choices.style
    today = (ask.inputs.today, ask.inputs.rules.ranking)
    name, why = claude_choice((ask.job, ask.size, ask.prefer), style, usage, today)
    return _accept(parse_ref(name or ask.inputs.today), why, ask)


def _codex(ask: _Ask) -> Pick | None:
    """Codex's first model, unless it is used up."""
    level, _ = ask.inputs.bands.get(Source.CODEX, (Band.PLENTY, ""))
    if not ask.inputs.codex or level is Band.USED_UP:
        return None
    ref = ModelRef(Source.CODEX, ask.inputs.codex[0])
    return _accept(ref, "Claude can't take this job, so Codex does.", ask)


def _local_fallback(ask: _Ask) -> Pick | None:
    """With nothing else left, trialled building work goes local even in the Best style."""
    if ask.job != BUILDING or ask.size == "hard":
        return None
    ref = _trialled(BUILDING, ask.inputs)
    if ref is None or ref.model in ask.inputs.local_unloaded:
        return None
    return _accept(ref, f"Nothing else can take this job, and {ref.model} passed its trial.", ask)


def _nothing_words(ask: _Ask) -> str:
    level, words = ask.inputs.bands.get(Source.CLAUDE, (Band.PLENTY, ""))
    if not ask.inputs.rules.choices.sources[Source.CLAUDE]:
        reason = "Claude is off in Settings > Models"
    elif level is Band.USED_UP:
        reason = f"Claude is used up ({words})"
    else:
        reason = "Claude can't take this job"
    return f"{reason}, and no other source can take this job."
