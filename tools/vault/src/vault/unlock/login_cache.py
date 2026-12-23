"""Linux: keep the KEK in the keyring's in-memory session collection for one desktop login.

gnome-keyring's session collection is always unlocked and is never written to
disk. Each entry is tagged with the vault's challenge and the desktop session
id (logind's active session on seat0, which SSH sessions don't hold), so a new
login never matches an old entry, even when lingering keeps the keyring alive.

Every failure (no secret-tool, a hung keyring, no session) just means the owner
is asked again. Nothing here raises, and the KEK never goes on argv or to disk.
"""

import base64
import binascii
import logging
import subprocess
from collections.abc import Callable

from vault.crypto import KEY_BYTES

SESSION_COLLECTION = "/org/freedesktop/secrets/collection/session"
ITEM_LABEL = "Signal vault (this login)"
SESSION_ID_COMMAND = ("loginctl", "show-seat", "seat0", "-p", "ActiveSession", "--value")
# A hung keyring or logind must not hang a fill.
COMMAND_TIMEOUT_S = 5
# Enough of the challenge to tell vaults apart.
CHALLENGE_HEX_CHARS = 32

_logger = logging.getLogger(__name__)


class LoginKeyCache:
    """The KEK of one login, in the keyring's session collection."""

    def __init__(self, run: Callable[..., subprocess.CompletedProcess] = subprocess.run) -> None:
        """Create the cache; `run` is `subprocess.run` (tests pass a fake)."""
        self._run = run

    def get(self, challenge: bytes) -> bytearray | None:
        """Return this login's KEK for the vault, or None (caller wipes it)."""
        session_id = self._session_id()
        if session_id is None:
            return None
        done = self._call(["secret-tool", "lookup", *_vault(challenge), "login", session_id])
        if done is None or done.returncode != 0:
            return None
        try:
            kek = bytearray(base64.b64decode(done.stdout.strip(), validate=True))
        except (binascii.Error, ValueError):
            return None
        return kek if len(kek) == KEY_BYTES else None

    def put(self, challenge: bytes, kek: bytearray) -> None:
        """Store `kek` for this login, replacing any entry of this vault from earlier logins."""
        session_id = self._session_id()
        if session_id is None:
            return
        self.forget(challenge)
        command = [
            "secret-tool",
            "store",
            f"--collection={SESSION_COLLECTION}",
            f"--label={ITEM_LABEL}",
            *_vault(challenge),
            "login",
            session_id,
        ]
        # On stdin: argv is visible to every process of this user.
        self._call(command, base64.b64encode(kek))

    def forget(self, challenge: bytes) -> None:
        """Remove every entry of this vault."""
        self._call(["secret-tool", "clear", *_vault(challenge)])

    def _session_id(self) -> str | None:
        """The desktop login's session id; None with no seat or no active session."""
        done = self._call(list(SESSION_ID_COMMAND))
        if done is None or done.returncode != 0:
            return None
        return done.stdout.decode("ascii", errors="ignore").strip() or None

    def _call(
        self, command: list[str], stdin: bytes | None = None
    ) -> subprocess.CompletedProcess | None:
        """Run a command; None if it couldn't run or hung."""
        try:
            return self._run(
                command,
                input=stdin,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                timeout=COMMAND_TIMEOUT_S,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            # The type only: the exception can carry the command's output.
            _logger.warning("vault keyring call failed (%s)", type(error).__name__)
            return None


def _vault(challenge: bytes) -> list[str]:
    """The attributes naming this vault's entries."""
    return ["app", "signal-vault", "vault", challenge.hex()[:CHALLENGE_HEX_CHARS]]
