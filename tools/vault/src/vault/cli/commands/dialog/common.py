"""Shared runner for `vault dialog`: exceptions to reasons, one audit line, one reply."""

import sys
from collections.abc import Callable

from vault.cli.context import CliContext
from vault.cli.lock import DialogBusy
from vault.cli.terminal import CliError
from vault.crypto import DecryptionError
from vault.dialogs.reply import (
    REASON_BUSY,
    REASON_CANCELLED,
    REASON_ERROR,
    REASON_INVALID,
    REASON_LOCKED,
    REASON_MALFORMED,
    REASON_NO_VAULT,
    REASON_NOT_FOUND,
    REASON_TAMPERED,
    DialogReply,
    reply_line,
)
from vault.origin import OriginError
from vault.store import TamperedRecordError, VaultFormatError, VaultNotInitializedError
from vault.unlock import UnlockError

EXIT_OK = 0
EXIT_FAILED = 1
# (exception types, reason), checked in order. The exception's message is never used.
_REASONS: tuple[tuple[tuple[type[BaseException], ...], str], ...] = (
    ((DialogBusy,), REASON_BUSY),
    ((CliError, OriginError), REASON_INVALID),
    ((VaultNotInitializedError,), REASON_NO_VAULT),
    ((VaultFormatError,), REASON_MALFORMED),
    ((UnlockError, DecryptionError), REASON_LOCKED),
    ((TamperedRecordError,), REASON_TAMPERED),
    # The record vanished between the window and the save.
    ((KeyError,), REASON_NOT_FOUND),
    ((KeyboardInterrupt,), REASON_CANCELLED),
)


def _reason_for(error: BaseException) -> str:
    """Map an exception to a reply reason; anything unknown is `error`."""
    for types, reason in _REASONS:
        if isinstance(error, types):
            return reason
    return REASON_ERROR


def run_dialog_command(
    context: CliContext,
    event: str,
    credential_id: str,
    via: str,
    body: Callable[[], DialogReply],
) -> int:
    """Run `body`, write ONE audit line, print the reply line and return the exit code.

    Args:
        context: The CLI collaborators.
        event: The audit event (EVENT_ADD, EVENT_EDIT, ...).
        credential_id: The id from the command line (the audit log sanitises it).
        via: "page", "agent" or "" (who asked).
        body: Does the work and returns its reply; may raise.

    Returns:
        0 when the reply is ok, else 1.
    """
    try:
        reply = body()
    except (Exception, KeyboardInterrupt) as error:
        reply = DialogReply(_reason_for(error), credential_id)
        if reply.reason == REASON_ERROR:
            # The type name only: an exception message could quote a secret.
            print(f"vault: {type(error).__name__}", file=sys.stderr)
    context.audit.record(event, credential_id, reply.reason, via=via)
    context.out(reply_line(reply))
    return EXIT_OK if reply.ok else EXIT_FAILED
