"""set_commands: the guarded setter behind `scheduler commands set` (the page's Approve).

It checks the list, shows it in full in the desktop dialog, and only on Allow writes it
to config.toml's `[commands]` and makes its hash the one approval in
`.state/commands.approved`. Deny, a timeout or a broken dialog changes nothing. The
caller (the CLI) has already checked the write token.
"""

import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from signal_scheduler.checks import Errors
from signal_scheduler.commands.approval import set_approval
from signal_scheduler.commands.command_list import (
    SECTION,
    CommandList,
    check_command_list,
    list_hash,
)
from signal_scheduler.commands.config_writer import replace_commands
from signal_scheduler.commands.dialog import AskOwner, ask_owner
from signal_scheduler.paths import CONFIG_FILE, EXAMPLE_CONFIG_FILE
from signal_scheduler.store import file_lock, write_atomic

DIALOG_TITLE = "Signal scheduler: allowed commands"
# The dialog shortens longer text (signal_confirm's MAX_MESSAGE_CHARS); the owner must see
# every word they allow, so a longer list is refused instead.
MAX_DIALOG_CHARS = 2000
# One `commands set` writes config.toml at a time.
WRITE_LOCK_FILE_NAME = "commands-config.lock"


@dataclass(frozen=True)
class SetResult:
    """What the setter did: saved, or not (errors in words, or a denial)."""

    is_saved: bool
    errors: Errors = field(default_factory=dict)


@dataclass(frozen=True)
class CommandFiles:
    """Where the list and its approvals live (tests pass temporary ones).

    Attributes:
        state_dir: The .state folder.
        config_file: The file to write; None means config.toml (made from the example).
    """

    state_dir: Path
    config_file: Path | None = None


def set_commands(
    raw: object, files: CommandFiles, now: datetime, ask: AskOwner = ask_owner
) -> SetResult:
    """Ask on the desktop, then save the list and approve it, or change nothing.

    Args:
        raw: The list as the caller sent it (name -> argv).
        files: Where to write.
        now: The approval's time.
        ask: Shows the dialog (tests pass a fake).

    Raises:
        CommandListError: config.toml can't be read or rewritten cleanly.
        LockTimeoutError, OSError: The files couldn't be written.
    """
    errors = check_command_list(raw)
    message = "" if errors else describe_for_dialog(raw)  # type: ignore[arg-type]
    if len(message) > MAX_DIALOG_CHARS:
        errors = {SECTION: "This list is too long to show in the dialog in full; shorten it."}
    if errors:
        return SetResult(False, errors)
    if not ask(DIALOG_TITLE, message):
        return SetResult(False, {SECTION: "Not saved: the desktop dialog wasn't allowed."})
    target = files.config_file or CONFIG_FILE
    with file_lock(files.state_dir / WRITE_LOCK_FILE_NAME):
        # replace_commands refuses unless the new text parses back to exactly `raw`.
        write_atomic(target, replace_commands(_current_text(target), raw))  # type: ignore[arg-type]
        # Approve the list the owner was shown, never a re-read of the file: a write landing
        # in between then reads as "changed" and runs nothing.
        set_approval(files.state_dir, list_hash(raw), now)
    return SetResult(True)


def describe_for_dialog(commands: CommandList) -> str:
    """The dialog's body: what Allow does, then every entry with each word quoted."""
    lines = [
        f"{name}: {' '.join(json.dumps(arg, ensure_ascii=False) for arg in argv)}"
        for name, argv in commands.items()
    ]
    intro = (
        "Allow scheduled items to run these tool commands? Each runs as written, "
        "never through a shell."
    )
    return "\n".join([intro, "", *(lines or ["(no commands: tool command items stop)"])])


def _current_text(target: Path) -> str:
    """The file's text, or the shipped example's when setup hasn't copied it yet."""
    for source in (target, EXAMPLE_CONFIG_FILE):
        if source.exists():
            return source.read_text(encoding="utf-8")
    return ""
