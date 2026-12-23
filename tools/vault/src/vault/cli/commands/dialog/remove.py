"""`vault dialog remove`: delete a login after Allow and Hello (re-keys the rest)."""

import argparse
import asyncio

from vault.cli.commands.dialog.rotate import ask_then_rotate
from vault.cli.commands.dialog.texts import REMOVE_TITLE, remove_text
from vault.cli.context import CliContext
from vault.cli.lock import dialog_lock
from vault.cli.terminal import CliError
from vault.dialogs.reply import REASON_NOT_FOUND, REASON_REMOVED, DialogReply
from vault.store import CREDENTIAL_ID_PATTERN, load_vault, save_vault


def run_remove(args: argparse.Namespace, context: CliContext) -> DialogReply:
    """Ask Allow/Deny, then remove the login and re-key the others."""
    if not CREDENTIAL_ID_PATTERN.fullmatch(args.id):
        raise CliError("bad id")
    with dialog_lock(context.lock_path):
        record = load_vault(context.store_path).find(args.id)
        if record is None:
            return DialogReply(REASON_NOT_FOUND, args.id)
        meta = record.meta
        text = remove_text(meta, args.via)
        outcome = asyncio.run(ask_then_rotate(context, args.id, REMOVE_TITLE, text, None))
        if isinstance(outcome, str):
            return DialogReply(outcome, args.id, meta.name)
        save_vault(context.store_path, outcome)
    return DialogReply(REASON_REMOVED, args.id, meta.name)
