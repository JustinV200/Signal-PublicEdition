"""The approved-hash check: is config.toml's `[commands]` the list the owner last allowed?

`.state/commands.approved` holds one line, "<sha256> <ISO time>": the latest approval,
written only by the guarded setter after the desktop dialog's Allow. Each approval
replaces the last, so a list the owner approved earlier and has since changed (a command they
removed) never runs again without a new dialog. Before a tool command runs, the daemon
hashes `[commands]` as it read it: no approval yet means "not yet approved"; an approval
that doesn't match means the list was "changed outside the dialog". So a write to
config.toml from anywhere else (an agent's shell) changes nothing that runs. The file sits
in `.state`, kept from agents by the same deny rules as the token (D14, same gap).
"""

import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from signal_scheduler.commands.command_list import list_hash
from signal_scheduler.store import write_atomic

APPROVED_FILE_NAME = "commands.approved"
APPROVED_LINE = re.compile(r"([0-9a-f]{64}) (\S+)")

APPROVED = "approved"
NOT_APPROVED = "not_approved"
CHANGED = "changed"
REASONS = {
    NOT_APPROVED: "not yet approved: open Scheduler > Advanced > Allowed commands",
    CHANGED: "allowed commands changed outside the dialog",
}


@dataclass(frozen=True)
class Approval:
    """Where the list stands.

    Attributes:
        state: APPROVED, NOT_APPROVED or CHANGED.
        approved_at: When the current list was approved (ISO), or None.
    """

    state: str
    approved_at: str | None = None

    @property
    def reason(self) -> str | None:
        """Why a tool command can't run, in words, or None when the list is approved."""
        return REASONS.get(self.state)


def read_approval(state_dir: Path) -> tuple[str, str] | None:
    """The latest approval as (hash, ISO time), or None if there's none.

    Only the last well-formed line counts, so even a hand-made file with old lines can't
    bring an older list back.

    Raises:
        OSError: The file exists but couldn't be read.
    """
    try:
        text = (state_dir / APPROVED_FILE_NAME).read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    found = [APPROVED_LINE.fullmatch(line.strip()) for line in text.splitlines()]
    matches = [match for match in found if match]
    return (matches[-1][1], matches[-1][2]) if matches else None


def check_approval(raw: object, state_dir: Path) -> Approval:
    """Whether `raw`, the `[commands]` table exactly as the caller read it, is approved.

    The caller then uses that same object, never a second read of the file, so the list
    that runs is the list that was checked.

    Raises:
        OSError: The approvals file can't be read.
    """
    latest = read_approval(state_dir)
    if latest is None:
        return Approval(NOT_APPROVED)
    digest, approved_at = latest
    return Approval(APPROVED, approved_at) if list_hash(raw) == digest else Approval(CHANGED)


def set_approval(state_dir: Path, digest: str, now: datetime) -> None:
    """Make `digest` the one approved list, as of `now` (the guarded setter, after Allow).

    Raises:
        OSError: The file couldn't be written.
    """
    write_atomic(state_dir / APPROVED_FILE_NAME, f"{digest} {now.isoformat()}\n")
