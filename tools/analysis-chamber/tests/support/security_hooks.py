"""Helpers for the security hook tests: SDK-shaped hook inputs, deny checks, OS rows."""

import os
import re

import pytest

# A row naming a Windows path (C:\x, C:/x, Git Bash /c/x) or a POSIX home path (/home/x)
# only means something on that OS.
_WINDOWS_PATH_TEXT = re.compile(r"(?<![A-Za-z])[A-Za-z]:[\\/]|(?<![\w.~}])/c/")
_POSIX_PATH_TEXT = re.compile(r"(?<![\w.~}])/home/")
_ON_WINDOWS = os.name == "nt"


def hook_input(tool_name: str, **tool_input: object) -> dict:
    """A PreToolUse hook input as the SDK sends it, under bypassPermissions."""
    return {
        "hook_event_name": "PreToolUse",
        "session_id": "s",
        "transcript_path": "t",
        "cwd": ".",
        "permission_mode": "bypassPermissions",
        "tool_name": tool_name,
        "tool_input": tool_input,
        "tool_use_id": "u",
    }


def is_deny(output: dict) -> bool:
    """Whether a hook output denies the call."""
    return output.get("hookSpecificOutput", {}).get("permissionDecision") == "deny"


def for_this_os(table: list[tuple]) -> list:
    """A security table's rows as pytest params, skipping those written for the other OS.

    Rows naming a Windows path run on Windows only, rows naming /home/ on POSIX only,
    and the rest on both.
    """
    params = []
    for row in table:
        text = repr(row)
        if _WINDOWS_PATH_TEXT.search(text) and not _ON_WINDOWS:
            params.append(pytest.param(*row, marks=pytest.mark.skip(reason="Windows path")))
        elif _POSIX_PATH_TEXT.search(text) and _ON_WINDOWS:
            params.append(pytest.param(*row, marks=pytest.mark.skip(reason="POSIX path")))
        else:
            params.append(pytest.param(*row))
    return params
