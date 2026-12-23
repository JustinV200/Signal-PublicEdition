"""Room folder confinement: a room agent's file tools stay inside the room's folder."""

from pathlib import Path
from typing import Any

import pytest

from claude_sessions.roles import is_inside_folder


@pytest.mark.parametrize(
    ("tool", "tool_input", "expected"),
    [
        ("Read", {"file_path": "notes/a.md"}, True),
        ("Read", {"file_path": "{inside}/a.md"}, True),
        ("Read", {"file_path": "{outside}/secret"}, False),
        ("Read", {"file_path": "../outside/secret"}, False),
        ("Read", {"file_path": "notes/../../outside/secret"}, False),
        ("Edit", {"file_path": "{outside}/x"}, False),
        ("Write", {"file_path": "{inside}/x"}, True),
        ("Glob", {"pattern": "**/*.md"}, True),
        ("Glob", {"pattern": "{outside}/*.md"}, False),
        ("Glob", {"pattern": "../**"}, False),
        ("Glob", {"pattern": "*.md", "path": "{outside}"}, False),
        ("Grep", {"pattern": "x", "path": "{outside}"}, False),
        ("Grep", {"pattern": "x"}, True),  # No path means the cwd.
        ("Read", {}, True),
        ("Read", {"file_path": 5}, False),
        ("Read", {"file_path": "~/.ssh/id_rsa"}, False),  # The CLI expands "~".
        ("Read", {"file_path": "~\\x"}, False),
        ("Glob", {"pattern": "~/**"}, False),
        ("MultiEdit", {"file_path": "{outside}/x"}, False),  # Any tool with a path key.
        ("MultiEdit", {"file_path": "{inside}/x"}, True),
        ("Bash", {"command": "cat /etc/passwd"}, True),  # No path to read; Bash can't be confined.
    ],
)
def test_folder_confinement_table(
    tmp_path: Path, tool: str, tool_input: dict[str, Any], expected: bool
) -> None:
    inside, outside = tmp_path / "room", tmp_path / "outside"
    inside.mkdir()
    values = {
        key: value.format(inside=inside, outside=outside) if isinstance(value, str) else value
        for key, value in tool_input.items()
    }
    assert is_inside_folder(tool, values, str(inside)) is expected
