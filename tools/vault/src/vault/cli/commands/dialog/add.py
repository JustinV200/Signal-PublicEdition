"""`vault dialog add`: the vault's own window takes a new login's username and password."""

import argparse
import asyncio

from vault.cli.context import CliContext
from vault.cli.exclusions import excluded_category
from vault.cli.lock import dialog_lock
from vault.cli.meta_fields import validated_meta_fields
from vault.cli.terminal import CliError
from vault.dialogs.reply import REASON_ADDED, REASON_EXISTS, DialogReply
from vault.dialogs.requests import (
    MODE_ADD,
    OUTCOME_SAVED,
    VIA_AGENT,
    LoginDialogRequest,
    LoginDialogResult,
)
from vault.store import (
    POLICY_CONFIRM_KEY,
    POLICY_CONFIRM_NEVER,
    CredentialMeta,
    CredentialRecord,
    VaultData,
    load_vault,
    save_vault,
    seal_credential,
    unlocked_dek,
    username_hint,
)


def checked_meta_fields(args: argparse.Namespace) -> tuple[str, str, tuple[str, ...]]:
    """Validate id, name, origins and the agent/never rule (shared with `edit`).

    Raises:
        CliError: Anything invalid; no window is shown.
    """
    if args.via == VIA_AGENT and args.confirm == POLICY_CONFIRM_NEVER:
        raise CliError("an agent can't choose to fill without asking")
    return validated_meta_fields(args.id, args.name, args.origin, note=lambda _line: None)


async def _seal(
    context: CliContext, data: VaultData, meta: CredentialMeta, result: LoginDialogResult
) -> CredentialRecord:
    """Unlock (Hello) and seal the typed username and password into a record."""
    assert result.username is not None and result.password is not None
    async with unlocked_dek(data.header, context.unlocker_for(data.header.provider)) as dek:
        # The only place the typed values are revealed.
        return seal_credential(
            dek, data.header, meta, result.username.reveal(), result.password.reveal()
        )


def run_add(args: argparse.Namespace, context: CliContext) -> DialogReply:
    """Show the window, then seal and save the new login. Never prints a secret."""
    credential_id, name, origins = checked_meta_fields(args)
    is_never = args.confirm == POLICY_CONFIRM_NEVER
    with dialog_lock(context.lock_path):
        if load_vault(context.store_path).find(credential_id) is not None:
            return DialogReply(REASON_EXISTS, credential_id, name)
        warning = excluded_category(credential_id, name, origins)
        request = LoginDialogRequest(
            MODE_ADD, credential_id, name, origins, is_never, args.via, warning=warning
        )
        result = context.ask_login(request)
        if result.outcome != OUTCOME_SAVED:
            return DialogReply(result.outcome, credential_id, name)
        data = load_vault(context.store_path)  # the store may have changed meanwhile
        if data.find(credential_id) is not None:
            return DialogReply(REASON_EXISTS, credential_id, name)
        assert result.username is not None
        hint = username_hint(result.username.reveal())
        meta = CredentialMeta(
            credential_id, name, origins, hint, {POLICY_CONFIRM_KEY: args.confirm}
        )
        try:
            record = asyncio.run(_seal(context, data, meta, result))
        finally:
            del result, hint  # drop the secret wrappers as soon as they are sealed
        save_vault(context.store_path, data.with_record(record))
    return DialogReply(REASON_ADDED, credential_id, name)
