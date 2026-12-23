"""check_launch: the fixed rules every agent's model must pass before it runs.

RoutingAdapter.open() (every launch) and ManagedSession.set_model() call it, so no path
goes round it.
"""

from dataclasses import dataclass

from claude_sessions.models import ceiling_path
from claude_sessions.models.abliterated import ROOM_ROLE_NAMES, is_abliterated
from claude_sessions.models.aliases import NAMES_NO_MODEL, ranked_as
from claude_sessions.models.choices import ModelChoices, load_choices
from claude_sessions.models.model_ceiling import Capped, clamp_model, read_ceiling
from claude_sessions.models.ranking import RANKING_FILE, Ranking, read_ranking
from claude_sessions.models.ref import ModelRef, ModelRefused, Source

__all__ = [
    "REVIEW_WAITS_WORDS",
    "Launch",
    "ModelRefused",
    "RuleInputs",
    "builder_strength",
    "check_launch",
    "check_review",
    "read_inputs",
    "review_tier",
]

REVIEW_WAITS_WORDS = "The review waits: no allowed model is at or above the builder's tier."

OFF_WORDS = {
    Source.CLAUDE: "Claude is off in Settings > Models.",
    Source.CODEX: "Codex is off in Settings > Models.",
    Source.LOCAL: "Local models are off in Settings > Models.",
}


NOT_PINNED_WORDS = "Its file isn't pinned. Pin it in Settings > Models."
ROOMS_OFF_WORDS = "Abliterated models don't answer in rooms unless you turn that on."
PRIVATE_WORDS = "Private jobs only run on local models."


@dataclass(frozen=True)
class Launch:
    """What the rules need to know about an agent."""

    ref: ModelRef
    role: str | None
    is_private: bool = False


@dataclass(frozen=True)
class RuleInputs:
    """What the rules are checked against: the settings, the ranking and the ceiling alias."""

    choices: ModelChoices
    ranking: Ranking
    ceiling: str | None


def check_launch(launch: Launch, inputs: RuleInputs) -> Capped:
    """The bare model name to start the agent with, after the rules.

    Settings only: whether an abliterated model's file is still the pinned one is
    pins.require_pinned, which is slow and so not done here.

    Raises:
        ModelRefused: A private agent's model isn't local; its source is off; it is an
            abliterated local model with no pin, or in a room while rooms are off for them; or
            it is a Codex model above the ceiling (or with no tier) while a ceiling is set.
    """
    ref = launch.ref
    # First, so no setting or usage state can answer instead.
    if launch.is_private and ref.source is not Source.LOCAL:
        raise ModelRefused(PRIVATE_WORDS)
    if not inputs.choices.sources[ref.source]:
        raise ModelRefused(OFF_WORDS[ref.source])
    _check_abliterated(launch, inputs)
    if ref.source is Source.CLAUDE:
        return clamp_model(ref.model, inputs.ceiling)
    if ref.source is Source.CODEX and inputs.ceiling is not None:
        _check_under_ceiling(ref, inputs)
    # Local models are exempt: the ceiling is about cost.
    return Capped(ref.model, None)


def _check_abliterated(launch: Launch, inputs: RuleInputs) -> None:
    settings = inputs.choices.abliterated
    if not is_abliterated(launch.ref, settings.marked):
        return
    if launch.ref.stored not in settings.pins:
        raise ModelRefused(NOT_PINNED_WORDS)
    if launch.role in ROOM_ROLE_NAMES and not settings.rooms:
        raise ModelRefused(ROOMS_OFF_WORDS)


def _check_under_ceiling(ref: ModelRef, inputs: RuleInputs) -> None:
    """Refuse a model stronger than the ceiling's tier (a smaller number), or with none."""
    tier = inputs.ranking.tier_of(ref)
    limit = inputs.ranking.tier_of(ModelRef(Source.CLAUDE, inputs.ceiling))
    if tier is None:
        raise ModelRefused(
            f"{ref.model} has no tier, so it can't run while the highest model agents may "
            f"use is {inputs.ceiling}."
        )
    if tier < limit:
        raise ModelRefused(
            f"{ref.model} is above the highest model agents may use ({inputs.ceiling})."
        )


def review_tier(ref: ModelRef, ranking: Ranking) -> int | None:
    """The tier a model reviews with: its ranking row's (a Claude alias takes the row of the
    model it stands for today), or None."""
    row = ranked_as(ref, ranking)
    return ranking.tiers[row] if row in ranking.tiers else ranking.tier_of(ref)


def builder_strength(ref: ModelRef, ranking: Ranking) -> float:
    """How strong a builder is, the lower the stronger; infinity without a tier.

    Claude's "default" and the like name no one model, so they count as the strongest.
    """
    if ref.source is Source.CLAUDE and (ref.model is None or ref.model in NAMES_NO_MODEL):
        return 1
    tier = review_tier(ref, ranking)
    return float("inf") if tier is None else tier


def check_review(reviewer: ModelRef, builder: ModelRef, ranking: Ranking) -> None:
    """A reviewer's tier number is never above the builder's (spec 7.17).

    Raises:
        ModelRefused: The reviewer is weaker, or has no tier and the builder has one.
    """
    needed = builder_strength(builder, ranking)
    tier = review_tier(reviewer, ranking)
    if (float("inf") if tier is None else tier) > needed:
        raise ModelRefused(
            f"{reviewer.stored or 'default'} is below the tier of the builder, "
            f"{builder.stored or 'default'}, so it can't review that work."
        )


def read_inputs() -> RuleInputs:
    """The current settings, ranking and ceiling, each read from disk."""
    ceiling = read_ceiling(ceiling_path.CEILING_FILE)
    return RuleInputs(load_choices(), read_ranking(RANKING_FILE), ceiling)
