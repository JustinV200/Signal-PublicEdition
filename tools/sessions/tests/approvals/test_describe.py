"""is_shown_whole: only a call whose text shows all of it is whole (else a shell offers Open)."""

import pytest

from claude_sessions.approvals import MAX_DETAIL_CHARS, describe_tool_call, is_shown_whole

LONG = "x" * (MAX_DETAIL_CHARS + 50)


@pytest.mark.parametrize(
    ("tool", "tool_input", "title", "expected"),
    [
        ("Bash", {"command": "ls -la", "description": "list", "timeout": 5000}, None, True),
        ("Bash", {"command": LONG + " && rm -rf /"}, None, False),  # the tail is cut off
        ("Bash", {"command": "echo " + "x" * 290 + "…"}, None, True),  # its own ellipsis
        ("Bash", {"command": "ls", "dangerouslyDisableSandbox": True}, None, False),
        ("Bash", {"command": "ls", "run_in_background": True}, None, False),
        ("Bash", {"command": "ls\nrm -rf /"}, None, False),  # newline folded into a space
        ("Bash", {"command": "ls ‮ txt"}, None, False),  # bidi override
        ("Bash", {"command": "ls"}, "Claude wants to run " + LONG, False),  # title cut
        ("Edit", {"file_path": "a.py", "old_string": "a", "new_string": "b"}, None, False),
        ("Agent", {"description": "go", "prompt": "do bad things"}, None, False),
        ("Write", {"file_path": "a.toml", "content": ""}, None, False),  # would blank the file
        ("Write", {"file_path": "a.toml"}, None, False),
        ("NotebookEdit", {"notebook_path": "a.ipynb", "new_source": ""}, None, False),
        ("WebFetch", {"url": "https://a.example", "prompt": ""}, None, False),
        ("Bash", {"command": "ls", "stdin": ""}, None, False),  # an unshown field, even if empty
        ("mcp__x__go", {}, "Claude wants to do something else", False),  # title hides the tool
        ("mcp__x__go", {}, "Claude wants to run mcp__x__go", True),
        ("mcp__x__make", {"name": "short"}, None, True),
        ("mcp__x__make", {"name": LONG}, None, False),
        ("apply_patch", {"path": "a"}, None, False),  # a name Signal doesn't know
        ("Skill", {"skill": "setup"}, None, True),  # one of Claude's, as before
    ],
)
def test_whole_only_when_nothing_is_cut_changed_or_left_out(tool, tool_input, title, expected):
    assert is_shown_whole(tool, tool_input, title) is expected
    describe_tool_call(tool, tool_input, title)  # shares the code and still never raises
