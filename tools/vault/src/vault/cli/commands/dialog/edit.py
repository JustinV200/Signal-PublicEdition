"""`vault dialog edit`: change a login's name, sites and fill policy after Allow and Hello."""

import argparse
import asyncio
import dataclasses

from vault.cli.commands.dialog.add import checked_meta_fields
from vault.cli.commands.dialog.rotate import ask_then_rotate
from vault.cli.commands.dialog.texts import EDIT_TITLE, edit_text
from vault.cli.context import CliContext
from vault.cli.exclusions import excluded_category
from vault.cli.lock import dialog_lock
from vault.dialogs.reply import REASON_EDITED, REASON_NOT_FOUND, REASON_UNCHANGED, DialogReply
from vault.store import POLICY_CONFIRM_KEY, CredentialMeta, load_vault, save_vault


def run_edit(args: argparse.Namespace, context: CliContext) -> DialogReply:
    """Ask Allow/Deny with every change spelled out, then re-key with the new metadata.

    The id never changes (it is bound into the ciphertext and used by callers).
    """
    credential_id, name, origins = checked_meta_fields(args)
    with dialog_lock(context.lock_path):
        record = load_vault(context.store_path).find(credential_id)
        if record is None:
            return DialogReply(REASON_NOT_FOUND, credential_id)
        old = record.meta
        policy = {**old.policy, POLICY_CONFIRM_KEY: args.confirm}
        new = dataclasses.replace(old, name=name, origins=origins, policy=policy)
        if new == old:
            return DialogReply(REASON_UNCHANGED, credential_id, name)
        text = edit_text(old, new, args.via, excluded_category(credential_id, name, origins))

        def edit_meta(meta: CredentialMeta) -> CredentialMeta:
            # Applied to the record as reloaded after Allow, so a change made meanwhile
            # (e.g. a new username hint) isn't overwritten with the stale copy.
            if meta.id != credential_id:
                return meta
            changed = {**meta.policy, POLICY_CONFIRM_KEY: args.confirm}
            return dataclasses.replace(meta, name=name, origins=origins, policy=changed)

        outcome = asyncio.run(ask_then_rotate(context, credential_id, EDIT_TITLE, text, edit_meta))
        if isinstance(outcome, str):
            return DialogReply(outcome, credential_id, name)
        save_vault(context.store_path, outcome)
    return DialogReply(REASON_EDITED, credential_id, name)
