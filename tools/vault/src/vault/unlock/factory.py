"""Picks the unlocker named by a vault's header: the one platform switch of unlocking.

There is deliberately no fallback between providers.
"""

import sys

from vault.unlock.base import PROVIDER_HELLO, PROVIDER_PASSPHRASE, Unlocker, UnlockError


def unlocker_for(provider: str) -> Unlocker:
    """Return the real unlocker for `provider`.

    A Hello vault never falls back to the passphrase path (or the reverse); if
    its unlocker fails, the fill fails.

    Args:
        provider: PROVIDER_HELLO or PROVIDER_PASSPHRASE, as recorded at `vault init`.

    Returns:
        A new unlocker.

    Raises:
        UnlockError: Unknown provider, or Hello away from Windows.
    """
    if provider == PROVIDER_HELLO:
        if sys.platform != "win32":
            raise UnlockError("Windows Hello needs Windows")
        from vault.unlock.hello import HelloUnlocker

        return HelloUnlocker()
    if provider == PROVIDER_PASSPHRASE:
        if sys.platform == "win32":
            from vault.unlock.passphrase import PassphraseUnlocker

            return PassphraseUnlocker()
        from vault.unlock.login_passphrase import LoginPassphraseUnlocker

        return LoginPassphraseUnlocker()
    raise UnlockError(f"unknown unlock provider {provider!r}")
