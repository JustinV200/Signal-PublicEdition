"""Tests for unknown tools: which inits allow a second start, and what that start denies."""

from dataclasses import replace
from pathlib import Path

import pytest

from mail_digest.claude import (
    DIGEST_LOCKDOWN,
    ClaudeRun,
    LaunchOptions,
    build_command,
    run_denying_unknown,
)
from mail_digest.claude.init_check import unknown_tools

CWD = Path(__file__).parent
EXPECTED = sorted(DIGEST_LOCKDOWN.expected_tools)
GOOD_INIT = {
    "cwd": str(CWD),
    "permissionMode": "dontAsk",
    "tools": EXPECTED,
    "mcp_servers": [{"name": "mail", "status": "connected"}],
}
NEW = "mcp__mail__mail_new"


@pytest.mark.parametrize(
    ("change", "unknown"),
    [
        ({"tools": [*EXPECTED, NEW]}, (NEW,)),
        ({"tools": ["Zed", *EXPECTED, NEW]}, ("Zed", NEW)),
        ({"tools": [*EXPECTED, NEW], "permissionMode": "bypassPermissions"}, ()),
        ({"tools": [*EXPECTED, NEW], "mcp_servers": [{"name": "other"}]}, ()),
        ({"tools": [*EXPECTED[1:], NEW]}, ()),
        ({"tools": [*EXPECTED, "a b"]}, ()),
        ({"tools": [*EXPECTED, "a,Bash"]}, ()),
        ({"tools": [*EXPECTED, "Read(x)"]}, ()),
        ({"tools": [*EXPECTED, "--model"]}, ()),
        ({"tools": [*EXPECTED, ["unhashable"]]}, ()),
        ({"tools": None}, ()),
    ],
)
def test_unknown_tools_are_reported_only_when_nothing_else_is_wrong(change, unknown):
    assert unknown_tools({**GOOD_INIT, **change}, CWD) == unknown


def _runs(*runs):
    """A fake run_claude giving these results in turn, and the argvs it was started with."""
    started, results = [], list(runs)

    def run(argv, stdin_text, options):
        started.append(argv)
        return results.pop(0)

    return run, started


def _denying(run, lockdown=DIGEST_LOCKDOWN):
    argv = build_command(Path("claude"), "{}", (), lockdown)
    options = LaunchOptions(cwd=CWD, timeout_s=1, stderr_path=CWD / "unused")
    return run_denying_unknown(argv, "context", options, run)


def _flag_values(argv, flag):
    values = argv[argv.index(flag) + 1 :]
    return values[: next(i for i, v in enumerate(values) if v.startswith("--"))]


UNKNOWN = ClaudeRun(error="lockdown check failed: tools", unknown_tools=(NEW,))


@pytest.mark.parametrize("has_deny_list", [True, False])
def test_an_unknown_tool_is_denied_by_one_second_start(has_deny_list):
    run, started = _runs(UNKNOWN, ClaudeRun(result={}))
    lockdown = DIGEST_LOCKDOWN
    if not has_deny_list:  # as in the checker's reader
        lockdown = replace(DIGEST_LOCKDOWN, disallowed=())

    done = _denying(run, lockdown)

    assert done.denied_tools == (NEW,) and not done.error
    assert len(started) == 2
    assert NEW in _flag_values(started[1], "--disallowedTools")
    assert set(lockdown.disallowed) <= set(started[1])


@pytest.mark.parametrize(
    ("runs", "starts", "error"),
    [
        ((ClaudeRun(result={}),), 1, ""),
        ((ClaudeRun(error="lockdown check failed: cwd"),), 1, "lockdown check failed: cwd"),
        ((UNKNOWN, UNKNOWN), 2, f"lockdown check failed: {NEW} can't be denied"),
    ],
    ids=["clean", "other-problem", "still-listed"],
)
def test_no_other_run_is_started_again(runs, starts, error):
    run, started = _runs(*runs)
    done = _denying(run)
    assert (len(started), done.error, done.denied_tools) == (starts, error, ())
