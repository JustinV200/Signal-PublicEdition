"""pick(): today's model until a setting or low usage says otherwise, and never past the rules."""

from typing import get_args

import pytest

from claude_sessions.models import (
    ModelChoices,
    NothingAllowed,
    PickInputs,
    Ranking,
    RuleInputs,
    Source,
    pick,
)
from claude_sessions.models.choices import Trial
from claude_sessions.models.picks import NOT_LOADED_WORDS, UNKNOWN_WORDS, Band, Job, Size

LOW_WORDS = "Claude weekly 74% used, resets Thu 09:00"
USED_WORDS = "Claude weekly 92% used, resets Thu 09:00"
LOCAL, OTHER = "example-27b", "sample-4"
TRIALLED = {"building": Trial(f"local/{LOCAL}", "2027-01-25")}


def inputs(
    style="balanced",
    usage=(Band.PLENTY, ""),
    on=(Source.CLAUDE,),
    ceiling=None,
    today="default",
    roles=None,
    trials=None,
    local=(),
    unloaded=(),
    is_busy=False,
    codex=(),
) -> PickInputs:
    choices = ModelChoices(
        style=style,
        sources={source: source in on for source in Source},
        roles=roles or {},
        trials=trials or {},
    )
    return PickInputs(
        RuleInputs(choices, Ranking({"gpt-6.2-sol": 2}), ceiling),
        today,
        {Source.CLAUDE: usage},
        tuple(local),
        is_busy,
        tuple(codex),
        frozenset(unloaded),
    )


def model_of(job, size, prefer="", **settings) -> str | None:
    return pick(job, size, prefer, inputs(**settings)).ref.stored


@pytest.mark.parametrize("today", [None, "default", "opus", "claude-sonnet-5-6"])
@pytest.mark.parametrize("usage", [(Band.PLENTY, ""), (Band.PLENTY, UNKNOWN_WORDS)])
def test_untouched_settings_give_todays_model(today, usage) -> None:
    default = PickInputs(RuleInputs(ModelChoices(), Ranking(), None), today, {Source.CLAUDE: usage})
    for job in get_args(Job):
        for size in get_args(Size):
            assert pick(job, size, "", default).ref.stored == today, (job, size)


@pytest.mark.parametrize(
    ("job", "size", "best", "lean", "tight"),
    [
        ("orchestration", "small", "sonnet", "sonnet", "haiku"),
        ("building", "small", "sonnet", "sonnet", "haiku"),
        ("building", "normal", "opus", "sonnet", "sonnet"),
        ("building", "hard", "opus", "fable", "opus"),
        ("planning", "normal", "opus", "fable", "opus"),
    ],
)
def test_pick_table(job, size, best, lean, tight) -> None:
    low = (Band.LOW, LOW_WORDS)
    assert model_of(job, size, style="best", today="fable") == best
    assert model_of(job, size, usage=low, today="fable") == lean
    assert model_of(job, size, style="saver", today="fable") == lean
    assert model_of(job, size, style="saver", usage=low, today="fable") == tight


@pytest.mark.parametrize("today", ["haiku", "sonnet", "default", "fable"])
def test_saving_never_goes_up_and_best_never_down(today) -> None:
    low = (Band.LOW, LOW_WORDS)
    strength = {"haiku": 4, "sonnet": 3, "opus": 2, "default": 2, "fable": 1}
    for job in get_args(Job):
        for size in get_args(Size):
            for style in ("balanced", "saver"):
                saved = model_of(job, size, style=style, usage=low, today=today)
                assert strength[saved] >= strength[today], (job, size, style)
            best = model_of(job, size, "best", today=today)
            assert strength[best] <= strength[today], (job, size)
    # A today weaker than the table's still moves up to it for the best, and down to save.
    assert model_of("planning", "normal", "best", today="haiku") == "opus"
    assert model_of("building", "small", usage=low, today="fable") == "sonnet"


def test_asked_best_beats_an_advanced_pick() -> None:
    assert model_of("planning", "normal", "best", roles={"planning": "haiku"}) == "opus"


def test_low_usage_moves_small_job_and_says_why() -> None:
    chosen = pick("building", "small", "", inputs(usage=(Band.LOW, LOW_WORDS)))

    assert chosen.ref.stored == "sonnet"
    assert chosen.why == f"Small building job, and {LOW_WORDS}."


def test_local_first_needs_trial_for_that_model() -> None:
    on = (Source.CLAUDE, Source.LOCAL)
    both = {"on": on, "local": (OTHER, LOCAL)}

    assert model_of("building", "normal", trials=TRIALLED, **both) == f"local/{LOCAL}"
    # No trial, another model's trial, a hard job, another job, busy or not loaded: Claude.
    other = {"building": Trial("local/other", "2027-01-25")}
    assert model_of("building", "normal", **both) == "default"
    assert model_of("building", "normal", trials=other, **both) == "default"
    assert model_of("building", "hard", trials=TRIALLED, **both) == "default"
    assert model_of("planning", "normal", trials=TRIALLED, **both) == "default"
    assert model_of("building", "normal", trials=TRIALLED, unloaded=(LOCAL,), **both) == "default"
    busy = pick("building", "normal", "", inputs(trials=TRIALLED, is_busy=True, **both))
    assert busy.ref.stored == "default" and "busy" in busy.why


def test_best_skips_local() -> None:
    settings = {"on": (Source.CLAUDE, Source.LOCAL), "local": (LOCAL,), "trials": TRIALLED}

    assert model_of("building", "normal", style="best", **settings) == "opus"
    assert model_of("building", "normal", "best", **settings) == "opus"


def test_asked_local_takes_a_loaded_or_trialled_model_else_refuses() -> None:
    on = (Source.CLAUDE, Source.LOCAL)
    listed = {"on": on, "local": (OTHER, LOCAL)}

    assert model_of("planning", "hard", "local", unloaded=(OTHER,), **listed) == f"local/{LOCAL}"
    cold = inputs(unloaded=(OTHER, LOCAL), trials=TRIALLED, **listed)
    chosen = pick("building", "normal", "local", cold)
    assert chosen.ref.stored == f"local/{LOCAL}" and NOT_LOADED_WORDS in chosen.why
    with pytest.raises(NothingAllowed, match=f"{OTHER}, {LOCAL}"):
        pick("building", "normal", "local", inputs(unloaded=(OTHER, LOCAL), **listed))
    with pytest.raises(NothingAllowed, match="Local models are off"):
        pick("building", "normal", "local", inputs(local=(LOCAL,)))
    with pytest.raises(NothingAllowed, match="no model Signal can use"):
        pick("building", "normal", "local", inputs(on=on))


def test_used_up_moves_on_or_refuses_with_reset() -> None:
    used = (Band.USED_UP, USED_WORDS)
    with_codex = {"on": (Source.CLAUDE, Source.CODEX), "codex": ("gpt-6.2-sol",)}

    assert model_of("planning", "normal", usage=used, **with_codex) == "codex/gpt-6.2-sol"
    local = {"on": (Source.CLAUDE, Source.LOCAL), "local": (LOCAL,), "trials": TRIALLED}
    assert model_of("building", "normal", usage=used, style="best", **local) == f"local/{LOCAL}"
    with pytest.raises(NothingAllowed, match="resets Thu 09:00"):
        pick("planning", "normal", "", inputs(usage=used, **local))
    # The ceiling still holds for another source.
    with pytest.raises(NothingAllowed):
        pick("planning", "normal", "", inputs(usage=used, ceiling="sonnet", **with_codex))


def test_advanced_pick_beats_table_not_rules() -> None:
    assert model_of("building", "small", style="saver", roles={"building": "opus"}) == "opus"

    off = pick("planning", "normal", "", inputs(roles={"planning": f"local/{LOCAL}"}))
    assert off.ref.stored == "default" and "skipped" in off.why
    over = inputs(on=(Source.CLAUDE, Source.CODEX), codex=("gpt-6.2-sol",), ceiling="sonnet",
                  roles={"planning": "codex/gpt-6.2-sol"})  # fmt: skip
    assert pick("planning", "normal", "", over).ref.source is Source.CLAUDE
    cold = inputs(
        on=(Source.CLAUDE, Source.LOCAL),
        local=(LOCAL,),
        unloaded=(LOCAL,),
        roles={"planning": f"local/{LOCAL}"},
    )
    chosen = pick("planning", "normal", "", cold)
    assert chosen.ref.stored == f"local/{LOCAL}" and NOT_LOADED_WORDS in chosen.why


@pytest.mark.parametrize("name", ["example-Abliterated", "example-UNCENSORED", "Heretic-9b"])
def test_never_picks_abliterated_by_itself(name) -> None:
    on = {"on": (Source.CLAUDE, Source.LOCAL), "local": (name,)}
    trials = {"building": Trial(f"local/{name}", "2027-01-25")}

    # Not by "use local", not by local first, not when Claude is used up.
    with pytest.raises(NothingAllowed, match="Only abliterated"):
        pick("building", "normal", "local", inputs(trials=trials, **on))
    assert model_of("building", "normal", trials=trials, **on) == "default"
    with pytest.raises(NothingAllowed):
        pick(
            "building", "normal", "", inputs(usage=(Band.USED_UP, USED_WORDS), trials=trials, **on)
        )
    both = {**on, "local": (name, LOCAL)}
    assert model_of("building", "normal", "local", **both) == f"local/{LOCAL}"
    named = pick("planning", "normal", "", inputs(roles={"planning": f"local/{name}"}, **on))
    assert named.ref.source is Source.CLAUDE and "skipped" in named.why


def test_used_up_advanced_claude_pick_moves_only_if_something_can_take_it() -> None:
    used = (Band.USED_UP, USED_WORDS)
    roles = {"planning": "opus"}
    with_codex = {"on": (Source.CLAUDE, Source.CODEX), "codex": ("gpt-6.2-sol",)}

    moved = pick("planning", "normal", "", inputs(usage=used, roles=roles, **with_codex))
    assert moved.ref.stored == "codex/gpt-6.2-sol"
    assert "Opus, was skipped" in moved.why and "resets Thu 09:00" in moved.why
    # Nothing else can: the pick stands, and the usage guard refuses it in its own words.
    assert model_of("planning", "normal", usage=used, roles=roles) == "opus"
