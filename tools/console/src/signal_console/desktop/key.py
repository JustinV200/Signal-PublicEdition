"""DesktopKey: the lasting key a desktop shell (its bar, panel or launcher) uses, or none.

The key lives in .state/desktop-key, owner-only, and only after the owner ran
`console desktop enable`. It's read on every use, so `enable` and `disable` count at once
in a running server. It opens the /api/desktop/ routes and nothing else (server/security).
"""

import hmac
from pathlib import Path

from signal_console.paths import DESKTOP_KEY_FILE
from signal_console.state_files import new_secret, read_secret, write_secret


class DesktopKey:
    """The key file in one .state folder."""

    def __init__(self, state_dir: Path) -> None:
        """Point at `state_dir`'s key file; nothing is read or made yet."""
        self.path = state_dir / DESKTOP_KEY_FILE

    @property
    def is_on(self) -> bool:
        """Whether there is a key, so a desktop shell may connect."""
        return read_secret(self.path) is not None

    def matches(self, supplied: str) -> bool:
        """Whether `supplied` is the key (constant time); always False while there is none."""
        key = read_secret(self.path)
        # surrogatepass: a header that wasn't UTF-8 must fail to match, not raise.
        return key is not None and hmac.compare_digest(
            supplied.encode("utf-8", "surrogatepass"), key.encode("utf-8")
        )

    def enable(self) -> None:
        """Make the key, unless there is one.

        Raises:
            OSError: The file couldn't be locked to the current user or written.
        """
        if not self.is_on:
            write_secret(self.path, new_secret())

    def disable(self) -> bool:
        """Delete the key; open desktop streams end within seconds. Returns whether it was on."""
        was_on = self.is_on
        self.path.unlink(missing_ok=True)
        return was_on
