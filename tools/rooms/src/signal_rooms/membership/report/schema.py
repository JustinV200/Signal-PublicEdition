"""The exact shape of a join report, checked on both ends.

Part of membership/report. A report is another member's data: unknown keys, control characters,
over-long text and lists are all refused. Numbers are ints (the wire refuses floats) and unknown
is None. The field checks are shared with the collector (to drop odd names) and optin.py.
"""

import json
from collections.abc import Mapping
from typing import Any

from signal_rooms.checks import (
    Check,
    CheckError,
    bool_field,
    check_object,
    has_control_chars,
    int_field,
    list_field,
    nullable,
    object_field,
    one_of,
    text_field,
)

METHOD = "join_report"  # the rpc method a report travels as
MAX_REPORT_BYTES = 64 * 1024  # as UTF-8 JSON
MAX_TOOLS, MAX_GPUS, MAX_SKILLS, MAX_SERVERS, MAX_ENTRIES = 64, 8, 256, 128, 64
MAX_INFORMATION_CHARS = 4000
MAX_GB = 10_000_000


def _utf8(check: Check) -> Check:
    """`check`, plus: the text must encode. A lone surrogate (half an emoji) can't be sent."""

    def wrapped(value: object) -> str | None:
        problem = check(value)
        if problem is None and isinstance(value, str):
            try:
                value.encode()
            except UnicodeError:
                return "has text that isn't valid Unicode"
        return problem

    return wrapped


def _text(max_chars: int, pattern: str | None = None) -> Check:
    """`text_field` that also has to encode; every text in a report goes through this or _utf8."""
    return _utf8(text_field(max_chars, pattern))


TOOL_ID = _text(64, r"[a-z0-9][a-z0-9_.-]*")
TOOL_NAME = _text(80)
OS_NAME = _text(80)
HARDWARE_NAME = _text(120)  # CPU and GPU names
ENTRY_NAME = _text(128)  # skill and MCP server names
PLAN_NAME = _text(32)
CORES = int_field(1, 4096)
GIGABYTES = int_field(0, MAX_GB)
PERCENT = int_field(0, 100)


def _unique_tools(value: object) -> str | None:
    tool = object_field({"id": TOOL_ID, "name": TOOL_NAME, "shared": bool_field()})
    problem = list_field(tool, MAX_TOOLS)(value)
    if problem:
        return problem
    ids = [entry["id"] for entry in value]  # type: ignore[union-attr]
    return "has repeated tools" if len(set(ids)) != len(ids) else None


def _sorted_names(max_items: int) -> Check:
    """A list of names, unique and in sorted order."""
    names = list_field(ENTRY_NAME, max_items)

    def check(value: object) -> str | None:
        problem = names(value)
        if problem:
            return problem
        return None if value == sorted(set(value)) else "must be unique and sorted"  # type: ignore[call-overload]

    return check


def _information(value: object) -> str | None:
    """Free text: like text_field, but newlines are allowed."""
    if not isinstance(value, str) or not value.strip():
        return "must be text"
    if len(value) > MAX_INFORMATION_CHARS:
        return f"must be at most {MAX_INFORMATION_CHARS} characters"
    return "has control characters" if has_control_chars(value.replace("\n", "")) else None


FILE_ENTRY = object_field({"name": _text(200, r"[^/\\]+"), "size": int_field()})
SCRIPT_ENTRY = object_field({"name": _text(80), "about": nullable(_text(200))})
# The three parts a user ticks; a report carries only the ticked ones.
OPT_IN_FIELDS: Mapping[str, Check] = {
    "files": list_field(FILE_ENTRY, MAX_ENTRIES),
    "information": _utf8(_information),
    "scripts": list_field(SCRIPT_ENTRY, MAX_ENTRIES),
}

_GPU = object_field({"name": HARDWARE_NAME, "vram_gb": nullable(GIGABYTES)})
_COMPUTER = object_field(
    {
        "os": nullable(OS_NAME),
        "cpu": nullable(HARDWARE_NAME),
        "cores": nullable(CORES),
        "ram_gb": nullable(GIGABYTES),
        "gpus": list_field(_GPU, MAX_GPUS),
        "disk_gb": nullable(GIGABYTES),
        "disk_free_gb": nullable(GIGABYTES),
    }
)
_CLAUDE = object_field(
    {
        "plan": nullable(PLAN_NAME),
        "five_hour_left_pct": nullable(PERCENT),
        "weekly_left_pct": nullable(PERCENT),
    }
)
_REPORT = {
    "v": one_of(1),
    "tools": _unique_tools,
    "computer": _COMPUTER,
    "claude": _CLAUDE,
    "skills": _sorted_names(MAX_SKILLS),
    "mcp_servers": _sorted_names(MAX_SERVERS),
    "opt_in": object_field({}, OPT_IN_FIELDS),
}


def report_text(value: object) -> str:
    """The compact JSON the size cap is measured on."""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def check_report(value: object) -> dict[str, Any]:
    """Return `value` if it is a well-formed report within the size cap.

    Raises:
        CheckError: names the first bad field.
    """
    report = check_object(value, _REPORT, what="report")
    if len(report_text(report).encode()) > MAX_REPORT_BYTES:
        raise CheckError(f"report: is over {MAX_REPORT_BYTES // 1024} KiB")
    return report
