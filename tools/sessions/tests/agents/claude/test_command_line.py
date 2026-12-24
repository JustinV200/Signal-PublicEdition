"""Windows' limit on a command line, which the owner's instructions can pass."""

from pathlib import Path

import pytest

from claude_sessions.agents import LaunchSpec
from claude_sessions.agents.claude import ClaudeAdapter, command_line
from claude_sessions.models import ModelRefused

COMMANDS = tuple(f"/usr/local/bin/tool-{number} --list" for number in range(150))


@pytest.mark.parametrize(
    ("instructions", "commands", "refusal"),
    [
        ("x" * 8000, (), None),
        ("\U0001f600" * 8000, (), None),  # Two units each: the most the settings allow.
        ("\U0001f600" * 8000, COMMANDS, "Shorten the manager's instructions"),
        ('"' * 8000, COMMANDS, "Shorten the manager's instructions"),
        ('\\"' * 4000, COMMANDS, "Shorten the manager's instructions"),
        ("x" * 8000, COMMANDS, None),  # The same count, with nothing to escape.
        (None, COMMANDS * 10, "read-only commands"),
    ],
    ids=["plain", "emoji", "emoji-list", "quotes-list", "slashes-list", "plain-list", "list"],
)
def test_what_windows_cant_start_is_refused_before_it_starts(
    tmp_path: Path, monkeypatch, instructions, commands, refusal
) -> None:
    opened = []
    adapter = ClaudeAdapter(lambda options: opened.append(options))
    spec = LaunchSpec(
        tmp_path, None, "default", session_id="11111111-1111-4111-8111-111111111111",
        role="manager", agent_id="s-1", instructions=instructions, listed_commands=commands,
    )  # fmt: skip
    monkeypatch.setattr(command_line, "IS_WINDOWS", False)
    adapter.open(spec, None, None)
    assert adapter.length_refusal(spec) is None  # Not on Windows.

    monkeypatch.setattr(command_line, "IS_WINDOWS", True)
    if refusal is None:
        assert adapter.length_refusal(spec) is None
        adapter.open(spec, None, None)
        assert len(opened) == 2
        return
    assert refusal in adapter.length_refusal(spec)
    with pytest.raises(ModelRefused, match=refusal):
        adapter.open(spec, None, None)
    assert len(opened) == 1
