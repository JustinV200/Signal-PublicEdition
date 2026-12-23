"""Edit and remove: ask the owner Allow/Deny, then unlock and re-key (like `vault policy`)."""

from collections.abc import Callable

from vault.cli.context import CliContext
from vault.confirm import CONFIRM_TIMEOUT_S
from vault.dialogs.reply import REASON_DENIED, REASON_NOT_FOUND
from vault.store import CredentialMeta, VaultData, load_vault, remove_and_rotate, rotate_records


async def ask_then_rotate(
    context: CliContext,
    credential_id: str,
    title: str,
    text: str,
    edit_meta: Callable[[CredentialMeta], CredentialMeta] | None,
) -> VaultData | str:
    """Ask Allow/Deny; on Allow reload the vault and re-key it with the change.

    Args:
        context: The CLI collaborators.
        credential_id: The login being changed.
        title: Dialog title.
        text: Dialog body.
        edit_meta: New metadata for each record (only this id's should change), or None to
            remove `credential_id`.

    Returns:
        The new vault, or a reply reason (denied, or not_found if the record vanished while
        the dialog was open). Unlock and verification errors propagate.
    """
    if not await context.ask_owner(title, text, timeout_s=CONFIRM_TIMEOUT_S):
        return REASON_DENIED
    data = load_vault(context.store_path)
    if data.find(credential_id) is None:
        return REASON_NOT_FOUND
    unlocker = context.unlocker_for(data.header.provider)
    if edit_meta is None:
        return await remove_and_rotate(data, credential_id, unlocker)
    return await rotate_records(data, data.records, unlocker, edit_meta)
