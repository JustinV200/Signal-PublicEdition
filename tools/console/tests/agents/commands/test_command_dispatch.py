"""Command dispatch with a fake daemon client: each command reaches its op or its frame."""

import json

import pytest
from fakes.fake_commands import AGENT, ROWS, TREE, FakeDaemonClient, make_skill

from signal_console.agents.commands import CommandRefused, command_list, run_command

HELP = "\n".join(f"/{r['name']}: {r['description']}" for r in ROWS if r["supported"])


@pytest.mark.parametrize(
    ("name", "args", "ops", "text"),
    [
        ("clear", "", [("clear", {"id": AGENT})], "Cleared."),
        ("/reset", "", [("clear", {"id": AGENT})], "Cleared."),  # an alias, with a slash
        ("compact", "", [("compact", {"id": AGENT})], "Compacting."),
        ("stop", "", [("interrupt", {"id": AGENT})], "Stopped."),
        (
            "model",
            " sonnet ",
            [("set_model", {"agent": AGENT, "model": "sonnet"})],
            "Model set to sonnet.",
        ),
        ("context", "", [], "main's context is 42% full (1 compactions so far)."),
        ("usage", "", [], "main's session has cost $1.50."),
        ("help", "", [], HELP),  # supported commands only: no /vim
    ],
)
async def test_session_commands_reach_their_op_or_readout(name, args, ops, text):
    daemon = FakeDaemonClient()
    result = await run_command(daemon, AGENT, name, args, None, [])
    assert (daemon.ops, result.text, result.request) == (ops, text, None)


@pytest.mark.parametrize(
    ("name", "args", "message"),
    [
        ("vim", "", "Terminal only."),
        ("model", "  ", "Say which model"),
        ("nothing", "", "no command or skill named"),
    ],
)
async def test_refused_commands_say_why(name, args, message):
    daemon = FakeDaemonClient()
    with pytest.raises(CommandRefused, match=message):
        await run_command(daemon, AGENT, name, args, None, [])
    assert daemon.ops == []


async def test_prompt_command_is_framed_to_main_not_run():
    daemon = FakeDaemonClient()
    result = await run_command(daemon, AGENT, "review", "the diff", None, [])
    assert daemon.ops == []
    assert result.request.display_text == "/review the diff"
    assert "command: review\n" in result.request.orchestrator_text
    assert "source:" not in result.request.orchestrator_text
    assert "unique: yes" in result.request.orchestrator_text


async def test_skill_the_cli_also_lists_is_unique_and_framed_with_its_path(tmp_path):
    source = make_skill(tmp_path / "repo", "ponytail", "lazy")
    # The CLI lists installed skills as prompt commands too.
    listed = {
        "name": "ponytail",
        "description": "",
        "kind": "prompt",
        "supported": True,
        "reason": "",
        "aliases": [],
    }
    daemon = FakeDaemonClient([listed])
    result = await run_command(daemon, AGENT, "ponytail", "go", None, [source])
    frame = result.request.orchestrator_text
    assert "skill: ponytail\n" in frame
    assert f"source: {json.dumps(str(tmp_path / 'repo' / 'ponytail'))}" in frame
    assert "unique: yes" in frame


async def test_shared_name_needs_a_pick_and_an_unlisted_path_is_refused(tmp_path):
    sources = [
        make_skill(tmp_path / "repo", "same", "one"),
        make_skill(tmp_path / "user", "same", "two"),
    ]
    with pytest.raises(CommandRefused, match="2 skills"):
        await run_command(FakeDaemonClient(), AGENT, "same", "", None, sources)
    with pytest.raises(CommandRefused, match="at that source"):
        await run_command(
            FakeDaemonClient(), AGENT, "same", "", str(tmp_path / "elsewhere"), sources
        )


async def test_a_command_with_only_an_alias_like_a_skill_stays_listed(tmp_path):
    source = make_skill(tmp_path / "repo", "ponytail", "lazy")
    both = {"name": "pt", "kind": "prompt", "aliases": ["ponytail", "p"], "supported": True}
    rows = await command_list(FakeDaemonClient([both]), AGENT, [source])
    kept = next(row for row in rows if row["name"] == "pt")
    assert kept["aliases"] == ["p"]  # the skill owns the name; the command keeps the rest
    assert next(row for row in rows if row["name"] == "ponytail")["unique"] is True


async def test_a_private_agent_keeps_its_session_commands_and_help_lists_only_those(monkeypatch):
    daemon = FakeDaemonClient()
    node = {"id": "s-p", "name": "notes", "is_private": True}
    monkeypatch.setitem(TREE, "managers", [node])
    cleared = await run_command(daemon, "s-p", "clear", "", None, [])
    helped = await run_command(daemon, "s-p", "help", "", None, [])
    assert cleared.text == "Cleared." and daemon.ops == [("clear", {"id": "s-p"})]
    assert "/compact" in helped.text and "/review" not in helped.text


async def test_an_agent_the_tree_lacks_is_refused_before_anything_is_framed():
    daemon = FakeDaemonClient()
    with pytest.raises(CommandRefused, match="isn't in the tree"):
        await run_command(daemon, "s-gone", "review", "", None, [])
