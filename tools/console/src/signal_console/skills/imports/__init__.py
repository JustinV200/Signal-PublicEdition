"""Skill import, review and Approve (spec 7.5a, plan D9): untrusted until the owner allows it.

An import (a folder, or an https git URL) is read, checked and copied into the
quarantine (`.state/skills-pending/<name>/`). Opening the review hashes every
file; Approve re-reads the quarantine, installs only a snapshot that still has
the reviewed hash, and only after Allow in the desktop dialog (packages/confirm),
into `~/.claude/skills/<name>/`. The repo's `.claude/skills/` is never written.

Public API:
    ImportContext, default_context(daemon): where things live and the outside calls.
    ImportRequest: the name and replace choices an import carries.
    import_folder, import_git, open_review, approve, list_pending, discard.
    ImportRefused, NameClash, ChangedSinceReview: refusals, each with `payload()`.
    os_error_words(error): a disk error in our words.

Depends on skills/catalog, actions, agents (the daemon client) and packages/confirm.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from signal_confirm import confirm_async

from signal_console.agents import DaemonClient
from signal_console.paths import REPO_ROOT, STATE_DIR
from signal_console.skills.catalog import default_sources, list_skills
from signal_console.skills.imports.approve import approve
from signal_console.skills.imports.commands import CommandSource, daemon_command_names
from signal_console.skills.imports.limits import ChangedSinceReview, ImportRefused, NameClash
from signal_console.skills.imports.pending import PendingStore
from signal_console.skills.imports.review import discard, list_pending, open_review
from signal_console.skills.imports.sources import (
    GitRunner,
    ImportRequest,
    import_folder,
    import_git,
    run_git,
)
from signal_console.skills.imports.words import os_error_words

__all__ = [
    "ChangedSinceReview",
    "ImportContext",
    "ImportRefused",
    "ImportRequest",
    "NameClash",
    "approve",
    "default_context",
    "discard",
    "import_folder",
    "import_git",
    "list_pending",
    "open_review",
    "os_error_words",
]

PENDING_DIR_NAME = "skills-pending"
# Asks the owner Allow/Deny: (title, message) -> True only for a click on Allow.
Confirm = Callable[[str, str], Awaitable[bool]]


@dataclass(frozen=True)
class ImportContext:
    """Where an import reads and writes, and the calls it makes outside the console.

    Attributes:
        pending: The quarantine.
        repo_root: The Signal repo (its skills are a catalog source; Approve never writes there).
        home: The user's home folder; Approve installs under `home/.claude/skills/`.
        commands: The agent's command names (the daemon's `commands` op).
        confirm: The desktop Allow/Deny dialog.
        run_git: Runs a git argv (git.py); tests pass a fake.
    """

    pending: PendingStore
    repo_root: Path
    home: Path
    commands: CommandSource
    confirm: Confirm
    run_git: GitRunner

    @property
    def user_skills(self) -> Path:
        """The user's own skills folder, the only place Approve installs."""
        return self.home / ".claude" / "skills"

    def catalog_rows(self) -> list[dict[str, Any]]:
        """Every installed skill (repo, user, plugins), for the name clash check."""
        return list_skills(default_sources(self.repo_root, self.home))


def default_context(daemon: DaemonClient) -> ImportContext:
    """The real context: the console's .state, the real home, the daemon and the dialog."""
    return ImportContext(
        pending=PendingStore(STATE_DIR / PENDING_DIR_NAME),
        repo_root=REPO_ROOT,
        home=Path.home(),
        commands=lambda: daemon_command_names(daemon),
        confirm=confirm_async,
        run_git=run_git,
    )
