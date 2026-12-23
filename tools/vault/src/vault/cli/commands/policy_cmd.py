"""`vault policy ID --confirm always|never`: choose whether fills show the Allow/Deny dialog.

The policy is bound into each record's ciphertext, so changing it re-keys the
whole vault (a fresh data key, like `vault remove`): an old copy of the record,
sealed under the previous policy, stops decrypting. Editing store.json by hand
just breaks the record. "never" leaves the unlock as the only gate. On Linux
the unlock is cached for the login, so loosening to "never" asks Allow/Deny first.
"""

import argparse
import asyncio
import dataclasses
import sys

from vault.audit import EVENT_POLICY
from vault.cli.commands.dialog.texts import EDIT_TITLE, edit_text
from vault.cli.context import CliContext
from vault.cli.exclusions import excluded_category
from vault.cli.lock import dialog_lock
from vault.cli.terminal import CliError, require_interactive_stdin
from vault.confirm import CONFIRM_TIMEOUT_S
from vault.crypto import DecryptionError
from vault.store import (
    POLICY_CONFIRM_ALWAYS,
    POLICY_CONFIRM_KEY,
    POLICY_CONFIRM_NEVER,
    CredentialMeta,
    TamperedRecordError,
    load_vault,
    rotate_records,
    save_vault,
)
from vault.unlock import UnlockError

NAME = "policy"
HELP = "Set whether fills of a credential ask first (always) or skip the dialog (never)."
CHOICES = (POLICY_CONFIRM_ALWAYS, POLICY_CONFIRM_NEVER)
EXIT_CANCELLED = 1
# Windows Hello asks on every unlock; a cached key leaves no owner step.
ASKS_BEFORE_LOOSENING = sys.platform != "win32"


def add_arguments(parser: argparse.ArgumentParser) -> None:
    """Add policy's arguments."""
    parser.add_argument("id", help="The credential id.")
    parser.add_argument("--confirm", required=True, choices=CHOICES, help="Dialog on each fill.")


def _owner_allows(context: CliContext, old: CredentialMeta, new: CredentialMeta) -> bool:
    """The Allow/Deny dialog spelling out the change; no answer is a no."""
    text = edit_text(old, new, "", excluded_category(old.id, old.name, old.origins))
    return asyncio.run(context.ask_owner(EDIT_TITLE, text, timeout_s=CONFIRM_TIMEOUT_S))


def run(args: argparse.Namespace, context: CliContext) -> int:
    """Set the policy and rotate the data key. Returns the exit code.

    Raises:
        CliError: Not a terminal, no such credential, or the vault didn't unlock or verify.
        DialogBusy: Another vault window or command is open.
    """
    require_interactive_stdin(context.stdin)

    def edit(meta: CredentialMeta) -> CredentialMeta:
        if meta.id != args.id:
            return meta
        return dataclasses.replace(meta, policy={**meta.policy, POLICY_CONFIRM_KEY: args.confirm})

    with dialog_lock(context.lock_path):
        data = load_vault(context.store_path)
        record = data.find(args.id)
        if record is None:
            raise CliError(f"no credential named {args.id!r}")
        old = record.meta.policy.get(POLICY_CONFIRM_KEY, POLICY_CONFIRM_ALWAYS)
        loosens = args.confirm == POLICY_CONFIRM_NEVER and old != POLICY_CONFIRM_NEVER
        asks = ASKS_BEFORE_LOOSENING and loosens
        if asks and not _owner_allows(context, record.meta, edit(record.meta)):
            context.out("not changed")
            return EXIT_CANCELLED
        try:
            unlocker = context.unlocker_for(data.header.provider)
            rotated = asyncio.run(rotate_records(data, data.records, unlocker, edit))
        except (UnlockError, DecryptionError, TamperedRecordError):
            raise CliError("could not unlock or verify the vault; nothing was changed") from None
        save_vault(context.store_path, rotated)
    context.audit.record(EVENT_POLICY, args.id, f"confirm={args.confirm}")
    context.out(f"{args.id}: confirm {old} -> {args.confirm}")
    return 0
