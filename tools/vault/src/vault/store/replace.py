"""Re-seal one record with a new password (and optionally a new username), keeping the data key."""

import dataclasses

from vault.store.hints import username_hint
from vault.store.keys import unlocked_dek
from vault.store.schema import VaultData
from vault.store.sealing import open_credential, seal_credential
from vault.unlock import Unlocker


async def replace_secrets(
    data: VaultData, credential_id: str, unlocker: Unlocker, password: str, username: str | None
) -> VaultData:
    """Return `data` with one record re-sealed under the current data key.

    Its meta keeps everything but `username_hint`. No re-key: an old copy of
    the record would still decrypt, but only to the old, replaced password.

    Args:
        data: The loaded vault.
        credential_id: The record to change.
        unlocker: The vault's unlocker (prompts the owner once).
        password: The new password.
        username: The new username, or None to keep the stored one.

    Raises:
        KeyError: No such id.
        UnlockError: The owner cancelled or the factor is unavailable.
        DecryptionError: Wrong factor, or the header was tampered with.
        TamperedRecordError: The old record doesn't verify.
    """
    old = data.find(credential_id)
    if old is None:
        raise KeyError(credential_id)
    async with unlocked_dek(data.header, unlocker) as dek:
        kept = open_credential(dek, data.header, old).username.reveal()
        chosen = kept if username is None else username
        meta = dataclasses.replace(old.meta, username_hint=username_hint(chosen))
        record = seal_credential(dek, data.header, meta, chosen, password)
    return data.with_replaced(record)
