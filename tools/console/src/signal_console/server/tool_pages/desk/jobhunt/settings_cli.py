"""The job hunt page's settings and notes, read and written only through the `jobhunt` CLI.

`tools/jobhunt` is the one writer of config.toml and run-notes.jsonl (plan decision 1), so this
module never touches those files. Every value goes in the `--flag=value` form, so text that
starts with `-` can never be read as a flag. Exit 1 is a refusal in the CLI's own words (the
route answers 400); any other failure is a ToolReadError (502).
"""

import json
import re
from pathlib import Path
from typing import Any

from signal_console.server.tool_pages.frame import (
    CliResult,
    ProviderContext,
    ToolReadError,
    last_line,
    run_tool_cli,
    tool_argv,
)

JOBHUNT_PROJECT = "jobhunt"
CLI_TIMEOUT_S = 60.0  # covers the PowerShell trigger change a schedule save makes
EXIT_REFUSED = 1
MAX_LIST_ITEMS = 30  # the longest list jobhunt takes (the [scan] words)
MAX_TEXT_CHARS = 200
MAX_NOTE_CHARS = 500
NOTE_ID = re.compile(r"n-[0-9a-f]{8}")
NOTE_FILE = re.compile(r"\d{4}-\d{2}-\d{2}-[A-Za-z0-9._-]{1,80}\.(pdf|docx|md|txt)")
CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")
NOTE_CONTROL_CHARS = re.compile(r"[\x00-\x09\x0b-\x1f\x7f]")  # a note may hold "\n"

# section -> key -> (CLI flag, kind). "list" flags repeat, one per item; an "any-list" may be
# empty (sent as one empty flag, which jobhunt reads as "not set").
FIELDS: dict[str, dict[str, tuple[str, str]]] = {
    "schedule": {
        "mode": ("mode", "text"),
        "times": ("time", "list"),
        "days": ("day", "list"),
        "every_hours": ("every-hours", "int"),
        "start": ("start", "text"),
        "end": ("end", "text"),
    },
    "pause": {"paused": ("paused", "bool"), "until": ("paused-until", "date")},
    "run": {
        "per_run": ("per-run", "int"),
        "search_rounds": ("search-rounds", "int"),
        "model": ("model", "text"),
        "locations": ("location", "any-list"),
        "roles": ("role", "any-list"),
        "field": ("field", "text"),
        "level": ("level", "text"),
        "sources": ("source", "any-list"),
    },
    "scan": {
        "title_words": ("title-word", "any-list"),
        "exclude_words": ("exclude-word", "any-list"),
        "searches": ("search", "any-list"),
    },
}


class SettingsRefused(ToolReadError):
    """The CLI refused the change (exit 1); the route answers 400 with its words."""


def is_available(repo_root: Path) -> bool:
    """True when this edition has the settings CLI (the public edition has none yet)."""
    return (repo_root / "tools" / JOBHUNT_PROJECT / "pyproject.toml").is_file()


def _text(value: Any, where: str) -> str:
    """`value` as checked text (at most 200 chars, no control characters)."""
    if not isinstance(value, str) or len(value) > MAX_TEXT_CHARS or CONTROL_CHARS.search(value):
        raise ValueError(f"{where} must be text of at most {MAX_TEXT_CHARS} characters")
    return value


def _flags(flag: str, kind: str, value: Any, where: str) -> list[str]:
    """The `--flag=value` arguments for one field (several for a list)."""
    if kind in ("list", "any-list"):
        least = 1 if kind == "list" else 0
        if not isinstance(value, list) or not least <= len(value) <= MAX_LIST_ITEMS:
            raise ValueError(f"{where} must be a list of {least} to {MAX_LIST_ITEMS} items")
        return [f"--{flag}={_text(item, where)}" for item in value or [""]]
    if kind == "bool" and isinstance(value, bool):
        return [f"--{flag}={'true' if value else 'false'}"]
    # bool is an int in Python: refuse it for a number.
    if kind == "int" and isinstance(value, int) and not isinstance(value, bool):
        return [f"--{flag}={value}"]
    if kind == "date" and value is None:
        return [f"--{flag}="]
    if kind in ("text", "date") and value is not None:
        return [f"--{flag}={_text(value, where)}"]
    raise ValueError(f"{where} has the wrong type")


def settings_argv(body: dict) -> list[str]:
    """`config set` arguments for a `{schedule?, pause?, run?, scan?}` body.

    Raises:
        ValueError: With the words, for an unknown key, a wrong type, a list over 30 items,
            text over 200 characters or with control characters, or nothing to save.
    """
    args: list[str] = []
    for section, values in body.items():
        fields = FIELDS.get(section)
        if fields is None or not isinstance(values, dict):
            raise ValueError(f"unknown or malformed section '{section}'")
        for key, value in values.items():
            if key not in fields:
                raise ValueError(f"unknown setting '{section}.{key}'")
            flag, kind = fields[key]
            args += _flags(flag, kind, value, f"{section}.{key}")
    if not args:
        raise ValueError("nothing to save")
    return ["config", "set", *args]


async def run_jobhunt(cwd: Path, *args: str) -> CliResult:
    """Run `jobhunt <args>` (an argv list, no shell) in `cwd` and return what it printed.

    Raises:
        ToolReadError: uv is missing, or the command didn't answer in time.
    """
    argv = tool_argv(JOBHUNT_PROJECT, "jobhunt", *args)
    return await run_tool_cli(argv, cwd=cwd, timeout_s=CLI_TIMEOUT_S)


def reply_object(result: CliResult) -> dict:
    """The one JSON object a finished `jobhunt` command printed.

    Raises:
        SettingsRefused: Exit 1 (the CLI's words).
        ToolReadError: Any other failure, or output that isn't a JSON object.
    """
    line = last_line(result.stderr) or last_line(result.stdout) or "it printed nothing"
    if result.code == EXIT_REFUSED:
        raise SettingsRefused(line.removeprefix("jobhunt: "))
    if result.code != 0:
        raise ToolReadError(f"jobhunt failed: {line.removeprefix('jobhunt: ')}")
    try:
        reply = json.loads(result.stdout)
    except ValueError:
        reply = None
    if not isinstance(reply, dict):
        raise ToolReadError("jobhunt printed something the console can't read")
    return reply


async def _run(ctx: ProviderContext, *args: str) -> dict:
    """Run `jobhunt <args>` and return its one JSON object (errors as `reply_object`)."""
    return reply_object(await run_jobhunt(ctx.repo_root, *args))


async def read_settings(ctx: ProviderContext) -> dict:
    """`jobhunt show --json`: the page's data."""
    return await _run(ctx, "show", "--json")


async def save_settings(ctx: ProviderContext, body: dict) -> dict:
    """Save a `{schedule?, pause?, run?, scan?}` body with `jobhunt config set`; its show JSON.

    Raises:
        ValueError: The body is wrong (no CLI call is made).
        SettingsRefused: The CLI refused it.
    """
    return await _run(ctx, *settings_argv(body))


async def add_note(ctx: ProviderContext, text: str, file: str | None) -> dict:
    """Add a note (1 to 500 chars) with an optional attachment name; `{notes, notes_unreadable}`.

    Raises:
        ValueError: The text or file name is wrong (no CLI call is made).
        SettingsRefused: The CLI refused it.
    """
    clean = text.strip() if isinstance(text, str) else ""
    if not 1 <= len(clean) <= MAX_NOTE_CHARS or NOTE_CONTROL_CHARS.search(clean):
        raise ValueError(f"a note is 1 to {MAX_NOTE_CHARS} characters of plain text")
    args = ["notes", "add", f"--text={clean}"]
    if file is not None:
        if not isinstance(file, str) or not NOTE_FILE.fullmatch(file):
            raise ValueError("the attached file's name isn't one the console saved")
        args.append(f"--file={file}")
    return await _run(ctx, *args)


async def remove_note(ctx: ProviderContext, note_id: str) -> dict:
    """Remove a note by id; `{notes, notes_unreadable}`.

    Raises:
        ValueError: The id isn't `n-` plus 8 hex digits (no CLI call is made).
        SettingsRefused: The CLI refused it (unknown or already removed).
    """
    if not isinstance(note_id, str) or not NOTE_ID.fullmatch(note_id):
        raise ValueError("that isn't a note id")
    return await _run(ctx, "notes", "remove", note_id)
