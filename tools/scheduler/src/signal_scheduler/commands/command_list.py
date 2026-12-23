"""The allowed commands list: `[commands]` in config.toml, its checks and its hash.

Each entry is a name and an argv, such as `todo-board-sync = ["whiteboard", "todo",
"sync", "--if-running"]`. Items and the MCP tools name an entry, never an argv. The hash
is taken over the parsed table, so comments and spacing don't change it but any change
to a name or an argv does.
"""

import hashlib
import json
import re
import tomllib
import unicodedata
from pathlib import Path

from signal_scheduler.checks import Errors
from signal_scheduler.commands.tool_clis import TOOL_CLIS, is_tool_cli
from signal_scheduler.paths import CONFIG_FILE, EXAMPLE_CONFIG_FILE

SECTION = "commands"
ENTRY_NAME = re.compile(r"[a-z0-9][a-z0-9_-]{0,39}")
MAX_ENTRIES = 20
MAX_ARGV_ITEMS = 20
MAX_ARG_CHARS = 200

# name -> argv
CommandList = dict[str, list[str]]


class CommandListError(ValueError):
    """The list can't be read or has a bad entry; the message says why in words."""


def config_path(config_file: Path | None = None) -> Path:
    """The config file the scheduler reads: `config_file`, else config.toml, else the
    shipped example (the same choice as config.load_settings)."""
    if config_file is not None:
        return config_file
    return CONFIG_FILE if CONFIG_FILE.exists() else EXAMPLE_CONFIG_FILE


def read_raw_table(config_file: Path | None = None) -> object:
    """`[commands]` as parsed, unchecked ({} when the file or the section is missing).

    Raises:
        CommandListError: The file isn't valid TOML or can't be read.
    """
    path = config_path(config_file)
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, tomllib.TOMLDecodeError) as error:
        raise CommandListError(f"couldn't read {path.name}: {error}") from error
    return data.get(SECTION, {})


def load_command_list(config_file: Path | None = None) -> CommandList:
    """The checked list.

    Raises:
        CommandListError: It can't be read, or any entry breaks a rule (the loader
            refuses the whole list rather than run part of it).
    """
    return checked_list(read_raw_table(config_file))


def checked_list(raw: object) -> CommandList:
    """`raw` (a table already read) as a checked list.

    Raises:
        CommandListError: Any entry breaks a rule.
    """
    errors = check_command_list(raw)
    if errors:
        words = "; ".join(f"{field}: {error}" for field, error in sorted(errors.items()))
        raise CommandListError(f"the allowed commands list isn't valid: {words}")
    return raw  # type: ignore[return-value]  # checked just above


def check_command_list(raw: object) -> Errors:
    """Field errors for a list (keys "commands" or "commands.<name>"); {} when it's fine."""
    if not isinstance(raw, dict):
        return {SECTION: "Send the list as an object of name: argv."}
    if len(raw) > MAX_ENTRIES:
        return {SECTION: f"Keep it to {MAX_ENTRIES} commands or fewer."}
    errors: Errors = {}
    for name, argv in raw.items():
        error = _check_entry(name, argv)
        if error:
            errors[f"{SECTION}.{name}"] = error
    return errors


def list_hash(raw: object) -> str:
    """The SHA-256 of the list's canonical JSON (what `.state/commands.approved` holds)."""
    # default=str: a hand-edited table may hold TOML dates; they hash, then fail the checks.
    canonical = json.dumps(raw, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _check_entry(name: str, argv: object) -> str | None:
    if not ENTRY_NAME.fullmatch(name):
        return "Name it with lowercase letters, digits, '-' or '_' (up to 40)."
    if not isinstance(argv, list) or not 1 <= len(argv) <= MAX_ARGV_ITEMS:
        return f"Give a list of 1 to {MAX_ARGV_ITEMS} words, the CLI's name first."
    if not all(isinstance(arg, str) and _is_plain(arg) for arg in argv):
        return (
            f"Each word must be text of up to {MAX_ARG_CHARS} characters, with no control "
            "or invisible characters."
        )
    if not is_tool_cli(argv[0]):
        return f"It must start with a Signal tool CLI: {', '.join(sorted(TOOL_CLIS))}."
    return None


def _is_plain(arg: str) -> bool:
    """No control, format or separator characters but a plain space, so what the dialog
    shows (it blanks those) is exactly what runs, and the TOML writer needs no escapes."""
    if len(arg) > MAX_ARG_CHARS:
        return False
    return all(char == " " or unicodedata.category(char)[0] not in ("C", "Z") for char in arg)
