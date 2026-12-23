"""FullAutoSwitch: the local full-auto toggle, kept in the daemon's state (spec 7.4, plan D6).

One global flag for main and every manager. Off by default. The daemon owns
it because the daemon enforces it, and rcs and voice reach main without the
console; the console reads and sets it through the `set_full_auto` op. It is
saved to `.state/full-auto.json` (atomic write) so a daemon restart keeps it.
An unreadable or odd file reads as off: failing closed means asking again.
"""

import json
import logging
import os
from pathlib import Path

logger = logging.getLogger(__name__)

FULL_AUTO_KEY = "full_auto"


class FullAutoSwitch:
    """The full-auto flag, read from and saved to one JSON file."""

    def __init__(self, path: Path) -> None:
        """Load the flag from path; a missing or unreadable file means off.

        Args:
            path: The state file (config.full_auto_file).
        """
        self._path = path
        self._is_on = _load(path)

    @property
    def is_on(self) -> bool:
        """Whether full auto is on now. The approval gate reads this on every call."""
        return self._is_on

    def set(self, is_on: bool) -> None:
        """Turn full auto on or off and save it.

        The new value applies at once, including to sessions already running:
        the gate reads it on each call, never at session start.

        Raises:
            OSError: The file couldn't be written. Turning on then leaves it
                off; turning off still takes effect for this daemon (fail closed).
        """
        if not is_on:
            # Off applies before the save, so a failed write can never keep it on.
            self._is_on = False
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = self._path.with_name(self._path.name + ".tmp")
        temp_path.write_text(json.dumps({FULL_AUTO_KEY: is_on}), encoding="utf-8")
        os.replace(temp_path, self._path)
        self._is_on = is_on
        logger.warning("Local full auto is now %s", "ON" if is_on else "off")


def _load(path: Path) -> bool:
    """The saved flag; False for a missing, unreadable or malformed file."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return False
    except (OSError, ValueError) as error:
        logger.warning("Couldn't read %s (%s); full auto stays off", path, error)
        return False
    # Only a literal true turns it on; anything else is off.
    return isinstance(data, dict) and data.get(FULL_AUTO_KEY) is True
