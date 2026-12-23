"""Linux unlock: a passphrase once per desktop login, its key cached in the OS keyring.

KEK = HKDF-SHA256(scrypt(passphrase)), both salted with the per-vault
challenge. There is no DPAPI counterpart, so a copied store.json rests on the
passphrase and scrypt. Only the KEK is cached (see login_cache), only after it
opened the data key (the caller says so through `remember`) and only when it
came from a freshly typed passphrase. A wrong passphrase is asked for again, a
few times and within one time limit.
"""

import asyncio
import time
from collections.abc import Callable, Mapping
from typing import Any

from vault.crypto import ScryptParams, hkdf_sha256, scrypt_key, wipe
from vault.unlock.base import PROVIDER_PASSPHRASE, Enrollment, UnlockError
from vault.unlock.login_cache import LoginKeyCache
from vault.unlock.passphrase_child import ask_in_child
from vault.unlock.passphrase_dialog import (
    DEFAULT_TIMEOUT_S,
    MIN_PASSPHRASE_LENGTH,
    PassphrasePrompt,
    PassphraseRequest,
    ask,
)

LOGIN_KEK_INFO = b"signal-vault/v1/kek/login-passphrase"
ENROLL_MESSAGE = (
    f"Choose a passphrase for the Signal vault (at least {MIN_PASSPHRASE_LENGTH} characters).\n"
    "It is asked once each time you log in. It can't be recovered."
)
UNLOCK_MESSAGE = "Enter the Signal vault passphrase to unlock it until you log out."
RETRY_MESSAGE = "That passphrase didn't open the vault. Enter it again."
WINDOWS_VAULT_MESSAGE = "this vault was made on Windows and only opens there"
MAX_TRIES = 3
# All the windows of one unlock together, so retries can't add up without end.
UNLOCK_TIME_LIMIT_S = 240


class LoginPassphraseUnlocker:
    """`Unlocker` that asks for the passphrase once per login."""

    provider = PROVIDER_PASSPHRASE

    def __init__(
        self,
        prompt: PassphrasePrompt = ask_in_child,
        scrypt_params: ScryptParams | None = None,
        cache: LoginKeyCache | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """Create the unlocker.

        Args:
            prompt: Passphrase prompt (the window in a child process).
            scrypt_params: Cost parameters for new vaults (defaults to ScryptParams()).
            cache: Where the KEK of this login is kept.
            clock: Seconds that only move forward, for the time limit.
        """
        self._prompt = prompt
        self._scrypt_params = (scrypt_params or ScryptParams()).validated()
        self._cache = cache or LoginKeyCache()
        self._clock = clock
        # The unlock in progress: passphrases asked for, and when to stop asking.
        self._tries = 0
        self._deadline = 0.0

    async def enroll(self, challenge: bytes) -> Enrollment:
        """Ask for a new passphrase (twice) and return the first KEK.

        Raises:
            UnlockError: Cancelled, too short, or the window couldn't be shown.
        """
        request = PassphraseRequest(ENROLL_MESSAGE, confirm=True, min_length=MIN_PASSPHRASE_LENGTH)
        passphrase = await ask(self._prompt, request)
        try:
            if len(passphrase) < MIN_PASSPHRASE_LENGTH:
                raise UnlockError(
                    f"the passphrase must be at least {MIN_PASSPHRASE_LENGTH} characters"
                )
            kek = await asyncio.to_thread(_stretch, passphrase, challenge, self._scrypt_params)
        finally:
            wipe(passphrase)
        # Typed just now, so `remember` may keep it.
        self._tries = 1
        return Enrollment(unlock_params={"scrypt": self._scrypt_params.to_json()}, kek=kek)

    async def derive_kek(self, challenge: bytes, unlock_params: Mapping[str, Any]) -> bytearray:
        """Return this login's cached KEK, else ask for the passphrase and derive it.

        A wrong passphrase isn't detected here; the data-key unwrap then fails.

        Raises:
            UnlockError: A Windows vault, invalid params, or the prompt was cancelled.
        """
        params = _params_from_json(unlock_params)
        self._tries = 0
        cached = await asyncio.to_thread(self._cache.get, challenge)
        if cached is not None:
            return cached
        return await self._ask_and_derive(challenge, params, UNLOCK_MESSAGE)

    async def derive_again(
        self, challenge: bytes, unlock_params: Mapping[str, Any]
    ) -> bytearray | None:
        """Ask again after a key that didn't open the vault; None once tries or time run out.

        Raises:
            UnlockError: The prompt was cancelled or timed out.
        """
        params = _params_from_json(unlock_params)
        if not self._tries:
            # The cached key was the bad one: drop it, and the owner hasn't had a try yet.
            await asyncio.to_thread(self._cache.forget, challenge)
            return await self._ask_and_derive(challenge, params, UNLOCK_MESSAGE)
        if self._tries >= MAX_TRIES or self._deadline - self._clock() < 1:
            return None
        return await self._ask_and_derive(challenge, params, RETRY_MESSAGE)

    async def _ask_and_derive(
        self, challenge: bytes, params: ScryptParams, message: str
    ) -> bytearray:
        """Show one passphrase window, inside the time left, and derive the KEK."""
        if not self._tries:
            self._deadline = self._clock() + UNLOCK_TIME_LIMIT_S
        self._tries += 1
        timeout_s = min(DEFAULT_TIMEOUT_S, int(self._deadline - self._clock()))
        # The minimum keeps a stray or held Enter from using up a try: the window stays open.
        # No vault is shut out by it: enrolling requires the same length.
        request = PassphraseRequest(message, timeout_s=timeout_s, min_length=MIN_PASSPHRASE_LENGTH)
        passphrase = await ask(self._prompt, request)
        try:
            return await asyncio.to_thread(_stretch, passphrase, challenge, params)
        finally:
            wipe(passphrase)

    async def remember(self, challenge: bytes, kek: bytearray) -> None:
        """Cache `kek`, which has just opened the data key, if it was freshly typed."""
        # A cached key is left alone: saving it again could file it under a newer login.
        if not self._tries:
            return
        # A copy: a cancelled caller wipes `kek` while the thread may still be reading it.
        copy = bytearray(kek)

        def store() -> None:
            try:
                self._cache.put(challenge, copy)
            finally:
                wipe(copy)

        await asyncio.to_thread(store)


def _stretch(passphrase: bytearray, challenge: bytes, params: ScryptParams) -> bytearray:
    """KEK = HKDF(scrypt(passphrase)), wiping the stretched key."""
    stretched = scrypt_key(passphrase, salt=challenge, params=params)
    try:
        return hkdf_sha256(stretched, salt=challenge, info=LOGIN_KEK_INFO)
    finally:
        wipe(stretched)


def _params_from_json(unlock_params: Mapping[str, Any]) -> ScryptParams:
    """Parse and bounds-check the stored unlock params (they come from a file on disk)."""
    # Checked first, so a copied Windows vault is named as such without a prompt.
    if "dpapi_blob" in unlock_params:
        raise UnlockError(WINDOWS_VAULT_MESSAGE)
    try:
        if set(unlock_params) != {"scrypt"}:
            raise ValueError("unexpected parameters")
        return ScryptParams.from_json(unlock_params["scrypt"])
    except (KeyError, TypeError, ValueError):
        raise UnlockError("invalid passphrase parameters in the vault file") from None
