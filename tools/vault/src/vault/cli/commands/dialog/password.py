"""`vault dialog password`: the vault's own window takes a new password for an existing login."""

import argparse
import asyncio

from vault.cli.context import CliContext
from vault.cli.lock import dialog_lock
from vault.cli.terminal import CliError
from vault.dialogs.reply import REASON_NOT_FOUND, REASON_PASSWORD_CHANGED, DialogReply
from vault.dialogs.requests import MODE_PASSWORD, OUTCOME_SAVED, LoginDialogRequest
from vault.store import (
    CREDENTIAL_ID_PATTERN,
    POLICY_CONFIRM_KEY,
    POLICY_CONFIRM_NEVER,
    load_vault,
    replace_secrets,
    save_vault,
)


def run_password(args: argparse.Namespace, context: CliContext) -> DialogReply:
    """Show the window, then re-seal that one login with the new password (no re-key)."""
    if not CREDENTIAL_ID_PATTERN.fullmatch(args.id):
        raise CliError("bad id")
    with dialog_lock(context.lock_path):
        record = load_vault(context.store_path).find(args.id)
        if record is None:
            return DialogReply(REASON_NOT_FOUND, args.id)
        meta = record.meta
        is_never = meta.policy.get(POLICY_CONFIRM_KEY) == POLICY_CONFIRM_NEVER
        result = context.ask_login(
            LoginDialogRequest(
                MODE_PASSWORD,
                args.id,
                meta.name,
                meta.origins,
                is_never,
                args.via,
                username_hint=meta.username_hint,
            )
        )
        if result.outcome != OUTCOME_SAVED:
            return DialogReply(result.outcome, args.id, meta.name)
        data = load_vault(context.store_path)  # the store may have changed meanwhile
        if data.find(args.id) is None:
            return DialogReply(REASON_NOT_FOUND, args.id)
        assert result.password is not None
        username = result.username.reveal() if result.username else None
        unlocker = context.unlocker_for(data.header.provider)
        replaced = asyncio.run(
            replace_secrets(data, args.id, unlocker, result.password.reveal(), username)
        )
        save_vault(context.store_path, replaced)
    return DialogReply(REASON_PASSWORD_CHANGED, args.id, meta.name)
