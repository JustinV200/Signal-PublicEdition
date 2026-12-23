"""Data-key lifecycle: create a vault's wrapped data key, and unwrap it for one operation.

KEK (from the unlocker) --AES-GCM, AAD = header--> DEK --AES-GCM, AAD = record--> credentials.

The DEK only exists inside `unlocked_dek` (which wipes it on exit) and the
re-key in `rotation`. Callers decrypt what they need inside the block and leave
before any slow or exception-prone work (like a Playwright fill).
"""

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from vault.crypto import DecryptionError, generate_key, open_sealed, seal, wipe
from vault.store.schema import CHALLENGE_BYTES, FORMAT_VERSION, VaultData, VaultHeader, header_aad
from vault.unlock import Unlocker


async def create_vault_data(unlocker: Unlocker) -> VaultData:
    """Enroll the unlocker and return an empty vault whose DEK is wrapped by its KEK.

    Raises:
        UnlockError: The owner cancelled or the factor is unavailable.
    """
    challenge = os.urandom(CHALLENGE_BYTES)
    enrollment = await unlocker.enroll(challenge)
    dek = generate_key()
    try:
        aad = header_aad(FORMAT_VERSION, unlocker.provider, challenge, enrollment.unlock_params)
        wrapped = seal(enrollment.kek, dek, aad)
        # The KEK just wrapped the data key, so `init` then `add` asks only once.
        await unlocker.remember(challenge, enrollment.kek)
    finally:
        wipe(enrollment.kek)
        wipe(dek)
    header = VaultHeader(
        version=FORMAT_VERSION,
        provider=unlocker.provider,
        challenge=challenge,
        unlock_params=enrollment.unlock_params,
        wrapped_dek=wrapped,
    )
    return VaultData(header=header)


async def open_dek(header: VaultHeader, unlocker: Unlocker) -> tuple[bytearray, bytearray]:
    """Get the KEK from `unlocker` and unwrap the DEK with it.

    For a KEK that doesn't open it the unlocker may offer another one (the
    passphrase typed again); the one that does is handed to `remember`.

    Returns:
        (kek, dek), both for the caller to wipe.

    Raises:
        UnlockError: The owner cancelled or the factor is unavailable.
        DecryptionError: Wrong factor, or the header was tampered with.
    """
    kek = await unlocker.derive_kek(header.challenge, header.unlock_params)
    dek = None
    try:
        while dek is None:
            try:
                dek = bytearray(open_sealed(kek, header.wrapped_dek, header.aad()))
            except DecryptionError:
                wipe(kek)
                kek = await _another_kek(header, unlocker)
        await unlocker.remember(header.challenge, kek)
    except BaseException:
        # A cancel included: nothing is returned, so nobody else would wipe them.
        wipe(kek)
        wipe(dek)
        raise
    return kek, dek


async def _another_kek(header: VaultHeader, unlocker: Unlocker) -> bytearray:
    """The next KEK to try; DecryptionError when the unlocker has none."""
    kek = await unlocker.derive_again(header.challenge, header.unlock_params)
    if kek is None:
        raise DecryptionError("the key did not open the vault")
    return kek


@asynccontextmanager
async def unlocked_dek(header: VaultHeader, unlocker: Unlocker) -> AsyncIterator[bytearray]:
    """Prompt the owner via `unlocker`, unwrap the DEK, yield it, then wipe it.

    Raises:
        UnlockError: The owner cancelled or the factor is unavailable.
        DecryptionError: Wrong factor, or the header was tampered with.
    """
    kek, dek = await open_dek(header, unlocker)
    wipe(kek)
    try:
        yield dek
    finally:
        wipe(dek)
