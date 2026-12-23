"""ClaudeSession.commands over s01's recordings: the CLI's init info -> CommandInfo rows (D13)."""

import json

import pytest
from claude_agent_sdk import ClaudeAgentOptions
from claude_agent_sdk._internal.message_parser import parse_message
from support.fakes import RECORDINGS, FakeClient, reply_with_echo

from claude_sessions.agents import CommandKind
from claude_sessions.agents.claude import ClaudeSession

pytestmark = pytest.mark.asyncio


async def test_commands_merge_the_session_table_with_the_recorded_cli_list() -> None:
    client = FakeClient(ClaudeAgentOptions(), reply_with_echo)
    session = ClaudeSession(client)
    await session.start()
    for line in (RECORDINGS / "init_commands.jsonl").read_text(encoding="utf-8").splitlines():
        client.emit(parse_message(json.loads(line)))
    client.end_stream()
    _ = [event async for event in session.events()]  # The reader keeps the init data.

    rows = {row.name: row for row in await session.commands()}

    assert len(rows) == len(await session.commands())  # No name twice.
    session_names = ["clear", "compact", "model", "stop", "context", "cost", "help"]
    assert [name for name, row in rows.items() if row.kind is CommandKind.SESSION] == session_names
    assert all(rows[name].supported for name in session_names)
    # CLI commands that are session commands fold in, keeping their other names as aliases.
    assert rows["clear"].aliases == ("reset", "new")
    assert rows["cost"].aliases == ("usage", "stats") and "usage" not in rows
    skill = rows["probe-skill"]
    assert (skill.kind, skill.description) == (
        CommandKind.PROMPT,
        "A probe skill that says hello. (project)",
    )
    assert rows["probeplug:plughello"].kind is CommandKind.PROMPT
    assert rows["code-review"].aliases == ("review",)
    # The init message names /color as terminal-only.
    assert not rows["color"].supported and "terminal" in rows["color"].reason
