"""The model menu's rows: what is listed, what is off and in which words."""

import asyncio
import json
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from support.fakes import FakeAdapter
from support.local_kinds import LmStudio
from support.openai_server import StandIn

from claude_sessions.agents import NOT_INSTALLED_WORDS, RoutingAdapter
from claude_sessions.agents.claude import ClaudeAdapter
from claude_sessions.daemon.lifecycle import switch_options
from claude_sessions.models import Source

pytestmark = pytest.mark.asyncio

LOADED = {"state": "loaded", "loaded_context_length": 4096}


@pytest.fixture
def server() -> Iterator[StandIn]:
    with StandIn(["warm", "cold"], kind=LmStudio({"warm": LOADED})) as stand_in:
        yield stand_in


def settings(model_settings: Path, url: str, **sources: bool) -> None:
    on = {"claude": True, "local": True} | sources
    local = {"base_url": url}
    model_settings.write_text(json.dumps({"version": 1, "sources": on, "local": local}))


async def with_local(daemon) -> None:
    daemon.adapter = RoutingAdapter(
        {Source.CLAUDE: ClaudeAdapter(daemon.factory), Source.LOCAL: FakeAdapter()}
    )
    await daemon.crash_and_restart()


async def main_on(daemon, repo: Path, model: str | None = None) -> str:
    main = await daemon.call("ensure_main", repo=str(repo))
    await daemon.wait_for_state(main["id"], "idle")
    if model:
        await daemon.call("set_model", agent=main["id"], model=model)
    return main["id"]


async def menu(daemon, agent: str) -> tuple[dict, dict, dict]:
    reply = await switch_options(daemon.manager, agent)
    groups = {group["source"]: group for group in reply["groups"]}
    return reply, groups["claude"], groups["local"]


def refs(group: dict) -> list[str]:
    return [option["ref"] for option in group["options"]]


async def test_group_refusals_in_words(daemon, repo, model_settings, server) -> None:
    settings(model_settings, server.url)
    agent = await main_on(daemon, repo, "sonnet")

    # The test daemon's one adapter runs Claude only.
    _, claude, local = await menu(daemon, agent)
    assert (claude["how"], claude["refused"]) == ("live", None)
    assert (local["refused"], local["options"]) == (NOT_INSTALLED_WORDS[Source.LOCAL], [])

    await with_local(daemon)
    agent = await main_on(daemon, repo)
    _, _, local = await menu(daemon, agent)
    assert local["refused"] is None
    assert [(o["label"], o["note"]) for o in local["options"]] == [
        ("warm, local", "Loaded."),
        ("cold, local", "Not loaded yet, so the first reply is slow."),
    ]

    settings(model_settings, "http://127.0.0.1:1")
    _, _, local = await menu(daemon, agent)
    assert local["refused"] == "No local model is running at 127.0.0.1:1."
    assert local["options"] == []


async def test_off_wins_over_other_reasons(daemon, repo, model_settings, server) -> None:
    settings(model_settings, server.url, local=False)
    await with_local(daemon)
    agent = await main_on(daemon, repo)

    _, _, local = await menu(daemon, agent)

    assert (local["refused"], local["options"]) == (
        "Local models are off in Settings > Models.",
        [],
    )


async def test_model_above_cap_refused_not_lowered(daemon, repo, model_files) -> None:
    agent = await main_on(daemon, repo, "sonnet")
    model_files[1].write_text('{"version": 1, "highest": "opus"}', encoding="utf-8")

    _, claude, _ = await menu(daemon, agent)

    refused = {option["ref"]: option["refused"] for option in claude["options"]}
    assert refused["fable"] == "Above the highest model agents may use (opus)."
    assert refused["opus"] is None


@pytest.mark.parametrize("current", [None, "default", "claude-sonnet-5-6", "sonnet"])
async def test_current_always_listed(daemon, repo, current) -> None:
    agent = await main_on(daemon, repo, current)

    _, claude, _ = await menu(daemon, agent)

    (mine,) = [option for option in claude["options"] if option["is_current"]]
    assert mine["ref"] == (current or "default")


async def test_names_that_are_no_model_left_out(daemon, repo) -> None:
    agent = await main_on(daemon, repo, "sonnet")

    _, claude, _ = await menu(daemon, agent)

    assert not {"default", "best", "opusplan"} & set(refs(claude))
    assert {"haiku", "sonnet", "opus", "fable"} <= set(refs(claude))


async def test_stopped_agent_refused_whole(daemon, repo, model_settings, server) -> None:
    settings(model_settings, server.url)
    await with_local(daemon)
    agent = await main_on(daemon, repo)
    await daemon.call("stop", id=agent)

    reply, _, local = await menu(daemon, agent)

    assert reply["refused"] == "It isn't running, so its model can't change."
    # A group says nothing of its own: the whole menu already says it.
    assert local["refused"] is None


async def test_failed_turn_can_still_switch(daemon, repo) -> None:
    agent = await main_on(daemon, repo)
    session = daemon.manager.session(agent)
    session.record.state = type(session.record.state).ERROR

    reply, _, _ = await menu(daemon, agent)

    assert session.is_live and reply["refused"] is None


async def test_open_elsewhere_refused(daemon, repo, monkeypatch) -> None:
    agent = await main_on(daemon, repo)
    session = daemon.manager.session(agent)
    monkeypatch.setattr(type(session), "can_control", property(lambda self: False))

    reply, _, _ = await menu(daemon, agent)

    assert reply["refused"].startswith("It's open in VS Code or a terminal")


async def test_no_load_request_sent(daemon, repo, model_settings, server) -> None:
    settings(model_settings, server.url)
    await with_local(daemon)
    agent = await main_on(daemon, repo)

    await menu(daemon, agent)

    assert set(server.requests) <= {("/api/v0/models", None)}


async def test_slow_usage_read_doesnt_hold_the_reply(daemon, repo, monkeypatch) -> None:
    agent = await main_on(daemon, repo)

    async def never(args: list[str], stdin: bytes, timeout_s: float) -> bytes:
        await asyncio.sleep(3600)

    monkeypatch.setattr("claude_sessions.daemon.usage_guard.check.run_usage_command", never)
    module = sys.modules["claude_sessions.daemon.lifecycle.switch_checks"]
    monkeypatch.setattr(module, "USAGE_WAIT_S", 0.05)

    reply, _, _ = await asyncio.wait_for(menu(daemon, agent), timeout=5)

    assert reply["usage"] == "not read."


async def test_codex_has_a_group_only_while_it_is_on(daemon, repo, model_settings, server) -> None:
    settings(model_settings, server.url)
    agent = await main_on(daemon, repo, "sonnet")
    reply = await switch_options(daemon.manager, agent)
    assert [group["source"] for group in reply["groups"]] == ["claude", "local"]

    settings(model_settings, server.url, codex=True)
    reply = await switch_options(daemon.manager, agent)
    assert [group["source"] for group in reply["groups"]] == ["claude", "codex", "local"]
