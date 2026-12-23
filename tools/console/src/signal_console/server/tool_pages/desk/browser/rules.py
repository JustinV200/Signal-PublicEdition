"""The Browser page's rules, read and saved through the browser tool's `browser-rules` command.

The console only proposes: `apply` shows the Allow/Deny dialog in the command's own process
(on this PC) whenever a change lets the browser do more, and only Allow writes. The console
never runs a pattern itself either: `test-pattern` goes to a child the command starts.
Bodies get a shape check here (before any command runs); what the values mean is the
tool's to judge.
"""

import json
import time
from typing import Any

from signal_console.server.tool_pages.desk._shared import parse_summary
from signal_console.server.tool_pages.frame import (
    ToolReadError,
    last_line,
    run_tool_cli,
    tool_argv,
)

PROFILE_IDS = ("desktop", "jobs", "docker")
RULE_KEYS = (
    "allow",
    "deny",
    "allow_all",
    "always_confirm",
    "patterns",
    "confirm_timeout_s",
    "no_confirm_origins",
)
LIST_KEYS = ("allow", "deny", "always_confirm", "patterns", "no_confirm_origins")
MAX_LIST = 500
MAX_TEXT = 300
MAX_BODY_JSON = 32_000
MAX_TRY_TEXT = 500
MAX_HASH = 100
# The dialog waits 120 s for an answer; leave room for the command to start and finish.
DIALOG_ANSWER_S = 120.0
APPLY_TIMEOUT_S = 160.0
TEST_TIMEOUT_S = 15.0
EXIT_CODES = (0, 1)  # anything else is a crash, not an answer


def check_profile(value: object) -> str:
    """`value` when it names a profile.

    Raises:
        ValueError: It doesn't.
    """
    if not isinstance(value, str) or value not in PROFILE_IDS:
        raise ValueError("profile must be desktop, jobs or docker")
    return value


def _check_list(key: str, value: object) -> None:
    if not isinstance(value, list) or len(value) > MAX_LIST:
        raise ValueError(f"{key} must be a list of at most {MAX_LIST} entries")
    if not all(isinstance(item, str) and len(item) <= MAX_TEXT for item in value):
        raise ValueError(f"{key} must hold only text of at most {MAX_TEXT} characters")


def check_rules(value: object) -> dict[str, Any]:
    """`value` when it has the rules' shape: exactly the 7 keys with the right types.

    Raises:
        ValueError: It doesn't (the words say which key). Meaning is checked by the tool.
    """
    if not isinstance(value, dict) or set(value) != set(RULE_KEYS):
        raise ValueError("rules must have exactly: " + ", ".join(RULE_KEYS))
    for key in LIST_KEYS:
        _check_list(key, value[key])
    if not isinstance(value["allow_all"], bool):
        raise ValueError("allow_all must be true or false")
    timeout = value["confirm_timeout_s"]
    if isinstance(timeout, bool) or not isinstance(timeout, int):
        raise ValueError("confirm_timeout_s must be a whole number")
    if len(json.dumps(value)) > MAX_BODY_JSON:
        raise ValueError("rules are too large")
    return value


def check_hash(value: object) -> str:
    """`value` when it is a plausible `base_hash`; ValueError otherwise."""
    if not isinstance(value, str) or not 0 < len(value) <= MAX_HASH:
        raise ValueError("base_hash must be the hash the page read")
    return value


def check_try(body: dict[str, Any]) -> tuple[str, str]:
    """The (pattern, text) of a test-pattern body; ValueError when they aren't short text."""
    pattern, text = body.get("pattern"), body.get("text")
    if not isinstance(pattern, str) or not isinstance(text, str):
        raise ValueError("pattern and text must be text")
    if len(pattern) > MAX_TEXT or len(text) > MAX_TRY_TEXT:
        raise ValueError(f"pattern at most {MAX_TEXT} and text at most {MAX_TRY_TEXT} characters")
    return pattern, text


async def _run(
    command: tuple[str, ...], stdin: dict[str, Any] | None, timeout_s: float
) -> tuple[int, dict[str, Any]]:
    """Run `browser-rules <command>`; its exit code and the JSON object it printed.

    Raises:
        ToolReadError: It didn't answer in time, crashed, or printed no JSON object.
    """
    name = command[0]
    result = await run_tool_cli(
        tool_argv("browser", "browser-rules", *command),
        timeout_s=timeout_s,
        stdin_text=None if stdin is None else json.dumps(stdin),
    )
    reply = parse_summary(result.stdout)
    if result.code not in EXIT_CODES or reply is None:
        why = last_line(result.stderr) or "no output"
        raise ToolReadError(f"browser-rules {name} printed nothing the console can read: {why}")
    return result.code, reply


async def show_rules(profile: str) -> dict[str, Any]:
    """`browser-rules show` for `profile`: the rules in force, what's held back, the check.

    Raises:
        ToolReadError: The command failed, or answered `ok: false` (its words are the error).
    """
    _, reply = await _run(("show", "--profile", profile), None, TEST_TIMEOUT_S)
    if reply.get("ok") is not True:
        raise ToolReadError(str(reply.get("words", "browser-rules show failed")))
    return reply


async def apply_rules(
    profile: str, rules: dict[str, Any], base_hash: str
) -> tuple[dict[str, Any], float]:
    """`browser-rules apply`: the reply and the seconds waited (the dialog is up meanwhile).

    Raises:
        ToolReadError: The command failed or printed nothing readable.
    """
    started = time.monotonic()
    _, reply = await _run(
        ("apply", "--profile", profile),
        {"rules": rules, "base_hash": base_hash},
        APPLY_TIMEOUT_S,
    )
    return reply, time.monotonic() - started


async def try_pattern(pattern: str, text: str) -> dict[str, Any]:
    """`browser-rules test-pattern`: {ok, matches} or {ok: false, words}.

    Raises:
        ToolReadError: The command failed or printed nothing readable.
    """
    _, reply = await _run(("test-pattern",), {"pattern": pattern, "text": text}, TEST_TIMEOUT_S)
    return reply
