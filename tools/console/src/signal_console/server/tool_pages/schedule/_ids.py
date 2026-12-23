"""Checks for what a request names before it reaches a scheduler command line.

Ids are `fullmatch`ed, so none can start with `-` and be taken for a flag. Each check
returns the value or raises ValueError with the words the page shows (as a 400).
"""

import json
import re

ITEM_ID = re.compile(r"s-[0-9a-f]{8}")
WAIT_ID = re.compile(r"w-[0-9a-f]{8}")
TEST_HISTORY_ID = re.compile(r"test:r-[0-9a-f]{12}")
CONTRACT_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")
OPTION_NAME = re.compile(r"[a-z][a-z0-9-]{0,30}")
WHEN_TEXT = re.compile(r"[0-9A-Za-z:,. -]{1,40}")
CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")
TOOL_ACTIONS = ("pause", "resume", "run", "remove")
MAX_OPTIONS = 10
RESERVED_FLAGS = ("when", "json", "help")
MAX_OPTION_TEXT_CHARS = 200
DEFAULT_HISTORY_LIMIT = 20
MAX_HISTORY_LIMIT = 500
MAX_ITEM_JSON_CHARS = 32_000
MAX_TRIGGER_JSON_CHARS = 8_000
MAX_COMMANDS_JSON_CHARS = 16_000
MAX_SUMMARY_CHARS = 200


def _check(pattern: re.Pattern[str], value: object, what: str) -> str:
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise ValueError(f"{what} must be {_EXAMPLES[what]}")
    return value


_EXAMPLES = {
    "id": "a schedule id (s- and 8 hex digits)",
    "wait": "a wait id (w- and 8 hex digits)",
    "item": "a schedule id or a test run id",
    "schedule": "a tool schedule id",
    "option": "an option name (lowercase words and `-`, at most 31 characters)",
}


def check_item_id(value: object) -> str:
    """A schedule id (`s-1a2b3c4d`)."""
    return _check(ITEM_ID, value, "id")


def check_wait_id(value: object) -> str:
    """A wait id (`w-1a2b3c4d`)."""
    return _check(WAIT_ID, value, "wait")


def check_history_id(value: object) -> str:
    """A schedule id, or a test run's id (`test:r-` and 12 hex digits)."""
    if isinstance(value, str) and TEST_HISTORY_ID.fullmatch(value):
        return value
    return _check(ITEM_ID, value, "item")


def check_contract_id(value: object) -> str:
    """A tool schedule's id (lowercase words, digits, `_` and `-`)."""
    return _check(CONTRACT_ID, value, "schedule")


def check_history_limit(text: str | None) -> int:
    """The history limit: 1 to 500, 20 when absent."""
    if text is None:
        return DEFAULT_HISTORY_LIMIT
    if not text.isdigit() or not 1 <= int(text) <= MAX_HISTORY_LIMIT:
        raise ValueError(f"limit must be 1 to {MAX_HISTORY_LIMIT}")
    return int(text)


def check_json_size(value: object, limit: int, what: str) -> dict:
    """`value` when it is a JSON object whose text is at most `limit` characters."""
    if not isinstance(value, dict):
        raise ValueError(f"{what} must be an object")
    if len(json.dumps(value)) > limit:
        raise ValueError(f"{what} is too long (over {limit} characters)")
    return value


def check_when_text(value: object) -> str:
    """A new time as the tools take it: 1 to 40 of letters, digits and `: , . -`, not led by `-`."""
    if not isinstance(value, str) or value.startswith("-") or not WHEN_TEXT.fullmatch(value):
        raise ValueError(
            "when must be 1 to 40 characters of letters, digits and : , . - (no lead -)"
        )
    return value


def check_option_name(value: object) -> str:
    """An action option's name (`timeout`, `max-rows`)."""
    return _check(OPTION_NAME, value, "option")


def check_options(value: object) -> dict[str, bool | int | str]:
    """At most 10 options: each name checked, each value a bool, an int or short plain text."""
    if not isinstance(value, dict) or len(value) > MAX_OPTIONS:
        raise ValueError(f"options must be an object of at most {MAX_OPTIONS} entries")
    for name, item in value.items():
        check_option_name(name)
        # argparse expands a prefix of a real flag (`--w` is `--when`), skipping its check.
        if any(flag.startswith(name) for flag in RESERVED_FLAGS):
            raise ValueError(f"option {name} is a name the tool reserves")
        is_text = isinstance(item, str) and not CONTROL_CHARS.search(item)
        if not (isinstance(item, bool | int) or (is_text and len(item) <= MAX_OPTION_TEXT_CHARS)):
            raise ValueError(f"option {name} must be true/false, a number or short text")
    return value
