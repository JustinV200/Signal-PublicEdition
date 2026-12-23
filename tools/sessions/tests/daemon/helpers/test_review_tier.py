"""A helper's reviewer is never weaker than the builder, whatever Style or usage says."""

import json
from datetime import UTC, datetime, timedelta

import pytest

from claude_sessions.daemon.helpers import HelperAsk, choose_helper_model
from claude_sessions.daemon.helpers.choose import helper_model
from claude_sessions.daemon.session import SessionError
from claude_sessions.models import ModelRefused, check_review, parse_ref, read_inputs
from claude_sessions.models.picks import pick_inputs

pytestmark = pytest.mark.asyncio

BUILDERS = ("fable", "opus", "sonnet", "haiku", "default", "local/warm")


def use_up(monkeypatch: pytest.MonkeyPatch, used: float) -> None:
    resets = (datetime.now(UTC) + timedelta(days=2)).isoformat()
    week = {"used_pct": used, "resets_at": resets, "is_fresh": True}

    async def command(args: list[str], stdin: bytes, timeout_s: float) -> bytes:
        verdict = {"verdict": "go", "code": "ok", "reason": "", "windows": {"seven_day": week}}
        return json.dumps(verdict).encode()

    monkeypatch.setattr("claude_sessions.daemon.usage_guard.check.run_usage_command", command)


async def test_reviewer_never_below_builder(world, settings, monkeypatch) -> None:
    parent = world.session(await world.manager()).record
    checked = 0
    for style in ("best", "balanced", "saver"):
        for used in (10, 80, 100):
            settings(style=style)
            use_up(monkeypatch, used)
            pick_inputs.forget()
            for builder in BUILDERS:
                for size in ("small", "normal", "hard"):
                    ask = HelperAsk("reviewing", "check", size=size, builder_model=builder)
                    choice = await choose_helper_model(world.daemon.manager, parent, ask)
                    ranking = read_inputs().ranking
                    check_review(parse_ref(choice.model), parse_ref(builder), ranking)
                    checked += 1
    assert checked == 162


async def test_the_strongest_builder_counts(world) -> None:
    parent = world.session(await world.manager()).record
    parent.work.builders.extend(["haiku", "opus"])
    ask = HelperAsk("reviewing", "check", model="sonnet", builder_model="haiku")

    with pytest.raises(SessionError, match="below the builder's tier"):
        await choose_helper_model(world.daemon.manager, parent, ask)


async def test_review_waits_when_none_qualifies(world, model_files) -> None:
    parent = world.session(await world.manager()).record
    model_files[1].write_text('{"highest": "sonnet"}')

    with pytest.raises(SessionError, match="The review waits"):
        ask = HelperAsk("reviewing", "check", builder_model="opus")
        await choose_helper_model(world.daemon.manager, parent, ask)
    with pytest.raises(SessionError, match="builder_model"):
        await choose_helper_model(world.daemon.manager, parent, HelperAsk("reviewing", "check"))


async def test_a_capped_review_blames_no_abliterated_version(world, model_files) -> None:
    model_files[1].write_text('{"highest": "sonnet"}')

    launched = helper_model("opus", "reviewing")

    assert (launched.model, launched.note) == ("sonnet", None)


@pytest.mark.parametrize(
    ("reviewer", "builder", "is_ok"),
    [
        ("opus", "sonnet", True),
        ("sonnet", "opus", False),
        ("opus", "opus", True),
        ("local/x", "haiku", False),
        ("local/x", "local/y", True),
        ("haiku", "local/y", True),
        ("opus", "default", False),
    ],
)
async def test_check_review(reviewer, builder, is_ok) -> None:
    ranking = read_inputs().ranking
    try:
        check_review(parse_ref(reviewer), parse_ref(builder), ranking)
    except ModelRefused:
        assert not is_ok
    else:
        assert is_ok
