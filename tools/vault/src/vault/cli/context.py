"""`CliContext`: the files, prompts and streams a CLI command uses, injectable for tests."""

import getpass
import sys
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

from signal_confirm import confirm_async

from vault.audit import AuditLog
from vault.dialogs.requests import LoginDialogRequest, LoginDialogResult
from vault.paths import default_audit_path, default_lock_path, default_store_path
from vault.unlock import Unlocker, unlocker_for


@dataclass(frozen=True)
class CliContext:
    """Collaborators of the CLI commands.

    Attributes:
        store_path: The vault's store.json.
        audit: The audit log.
        unlocker_for: Returns the unlocker for a provider name.
        stdin: Checked with isatty() before any management command.
        read_secret: No-echo prompt (getpass).
        ask_line: Echoing prompt for confirmations (input).
        out: Writes one line of normal output.
        lock_path: The file lock that allows one vault window at a time.
        ask_login: Shows the add / change-password window (tkinter in a real run).
        ask_owner: Shows the Allow/Deny dialog: (title, message, *, timeout_s) -> allowed.
    """

    store_path: Path
    audit: AuditLog
    unlocker_for: Callable[[str], Unlocker]
    stdin: TextIO
    read_secret: Callable[[str], str]
    ask_line: Callable[[str], str]
    out: Callable[[str], None]
    # No defaults: a test must pass fakes, so a forgotten one fails instead of opening a window.
    lock_path: Path
    ask_login: Callable[[LoginDialogRequest], LoginDialogResult]
    ask_owner: Callable[..., Awaitable[bool]]


def _ask_login(request: LoginDialogRequest) -> LoginDialogResult:
    """Show the real window. Imported here so `vault list` never loads tkinter."""
    from vault.dialogs.login_window import ask_login

    return ask_login(request)


def default_context() -> CliContext:
    """Return the context for a real run: default paths, real unlockers, the real terminal."""
    return CliContext(
        store_path=default_store_path(),
        audit=AuditLog(default_audit_path()),
        unlocker_for=unlocker_for,
        stdin=sys.stdin,
        read_secret=getpass.getpass,
        ask_line=input,
        out=print,
        lock_path=default_lock_path(),
        ask_login=_ask_login,
        ask_owner=confirm_async,
    )
