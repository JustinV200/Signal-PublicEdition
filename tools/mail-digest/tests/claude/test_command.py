"""Tests for mail_digest.claude.command: the lockdown flags are the job's security boundary."""

import re
from pathlib import Path

import pytest

from mail_digest.claude import build_command

# The mail server's tool list, read as text: the tools are standalone, so no import.
MAIL_SERVER_APP = Path(__file__).parents[3] / "mail" / "src" / "mail_tool" / "mcp_server" / "app.py"

EDITABLE = (
    "inbox.md",
    "terms/2026-fall/weeks/2026-10-19-to-10-25/plan.md",
    "terms/2026-fall/courses/hist-205/README.md",
)


def _flag_values(argv: list[str], flag: str) -> list[str]:
    """The values after `flag`, up to the next --flag."""
    start = argv.index(flag) + 1
    values = []
    for arg in argv[start:]:
        if arg.startswith("--"):
            break
        values.append(arg)
    return values


def test_command_locks_the_job_down():
    argv = build_command(Path("claude.exe"), "{}", EDITABLE)
    assert "--restricted" in argv
    assert "--strict-mcp-config" in argv
    assert "--dangerously-skip-permissions" not in argv
    assert _flag_values(argv, "--permission-mode") == ["dontAsk"]
    assert _flag_values(argv, "--permission-prompts") == ["none"]
    assert _flag_values(argv, "--tools") == ["Read,Edit"]
    assert _flag_values(argv, "--output-format") == ["stream-json"]

    allowed = _flag_values(argv, "--allowedTools")
    assert not [t for t in allowed if t.startswith(("Bash", "PowerShell", "Write", "Web"))]
    assert not [t for t in allowed if "draft" in t or "audiohub" in t or "sessions" in t]
    denied = _flag_values(argv, "--disallowedTools")
    # The runner lists and searches the mail itself, so the model can't.
    mail_denied = {"attachment", "draft", "send_draft", "accounts", "search"}
    assert {"Bash", "PowerShell", *(f"mcp__mail__mail_{t}" for t in mail_denied)} <= set(denied)


def test_every_mail_server_tool_is_allowed_or_denied():
    # A tool in neither list shows up in claude's init, and the init check refuses every run.
    if not MAIL_SERVER_APP.is_file():
        pytest.skip(f"the mail tool's source isn't here: {MAIL_SERVER_APP}")
    source = MAIL_SERVER_APP.read_text(encoding="utf-8")
    names = re.findall(r'_ToolSpec\(\s*"(\w+)"', source)
    assert names and len(names) == source.count("_ToolSpec(")
    served = {f"mcp__mail__{n}" for n in names}

    argv = build_command(Path("claude.exe"), "{}", EDITABLE)
    allowed, denied = (
        {t for t in _flag_values(argv, flag) if t.startswith("mcp__mail__")}
        for flag in ("--allowedTools", "--disallowedTools")
    )
    assert allowed | denied == served
    assert not allowed & denied


def test_edit_is_allowed_only_on_the_exact_anchored_files():
    allowed = _flag_values(build_command(Path("claude.exe"), "{}", EDITABLE), "--allowedTools")
    edits = [t for t in allowed if t.startswith("Edit")]
    # The leading / anchors each rule to life/; without it inbox.md also matches me/inbox.md.
    assert edits == [
        "Edit(/inbox.md)",
        "Edit(/terms/2026-fall/weeks/2026-10-19-to-10-25/plan.md)",
        "Edit(/terms/2026-fall/courses/hist-205/README.md)",
    ]
    assert not [t for t in edits if "*" in t]
