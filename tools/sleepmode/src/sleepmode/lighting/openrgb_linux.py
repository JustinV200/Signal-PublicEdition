"""OpenRgbCliBackend: the Linux OpenRGB backend, through the `openrgb` command alone.

`openrgb` always exits 0, so each result is read from its output. Sleep sets every
device black; wake loads the `day` profile, else the snapshot. With a `day` profile no
server is needed. Without one, a snapshot can only be taken from a running OpenRGB server:
a lone command sees "Direct, all black" for devices it can't read back, and saving that
would restore black. So with no server, or one that reports everything dark and no
earlier snapshot, the lights are left alone.
"""

import logging
import re
import socket
import subprocess
from collections.abc import Callable, Sequence

from sleepmode.config import (
    DAY_PROFILE,
    OPENRGB_CLI_TIMEOUT_S,
    OPENRGB_HOST,
    OPENRGB_PORT,
    SNAPSHOT_PROFILE,
)
from sleepmode.lighting.backend import LightingReport
from sleepmode.lighting.openrgb_backend import (
    NO_DAY_NOTE,
    NOTHING_TO_LOAD_NOTE,
    server_looks_dark,
)
from sleepmode.lighting.step_guard import StepGuard

log = logging.getLogger(__name__)

# `-l` and `-lp` print one "0: name" line per device or profile; warnings look different.
_LISTED = re.compile(r"^\d+: (.+?)\s*$", re.MULTILINE)
_LOADED = "Profile loaded successfully"
_SERVER_CHECK_S = 0.5
LEFT_ALONE_NOTE = (
    f"OpenRGB has no `{DAY_PROFILE}` profile and the current look can't be saved, so the "
    f"lights were left alone. Set them in OpenRGB and save the look as `{DAY_PROFILE}`."
)

# Takes the whole argv and returns the output; raises OSError.
RunOpenRgb = Callable[[Sequence[str]], str]


def run_openrgb(argv: Sequence[str]) -> str:
    """Run one openrgb command and return what it printed (both streams).

    Without a server on the SDK port, `--noautoconnect` is added so it doesn't look for one.

    Raises:
        OSError: It couldn't be run or hung.
    """
    command = list(argv) if _is_server_up() else [argv[0], "--noautoconnect", *argv[1:]]
    try:
        completed = subprocess.run(
            command,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=OPENRGB_CLI_TIMEOUT_S,
            check=False,
        )
    except subprocess.SubprocessError as error:
        raise OSError(f"openrgb {' '.join(argv[1:])} failed: {error}") from error
    return f"{completed.stdout}\n{completed.stderr}"


def _is_server_up() -> bool:
    try:
        with socket.create_connection((OPENRGB_HOST, OPENRGB_PORT), timeout=_SERVER_CHECK_S):
            return True
    except OSError:
        return False


class OpenRgbCliBackend:
    """The OpenRGB backend on Linux (see the module doc)."""

    name = "OpenRGB"

    def __init__(
        self,
        exe: str | None,
        run: RunOpenRgb = run_openrgb,
        looks_dark: Callable[[], bool | None] = server_looks_dark,
    ) -> None:
        """Args: exe is the openrgb program (None: not installed, so it's skipped);
        looks_dark is openrgb_backend.server_looks_dark in real use."""
        self._exe = exe
        self._run = run
        self._looks_dark = looks_dark

    def off(self, may_snapshot: bool, guard: StepGuard) -> LightingReport:
        """Set all black, if wake has a way back: the `day` profile, or a snapshot. A new
        snapshot is saved over an old one only when may_snapshot says the lights may still
        be the daytime ones, and only from a server that reports something lit.

        Raises:
            OSError: openrgb couldn't be run, or a needed snapshot wasn't saved (then no
                light is turned off, so none is left dark without a way back).
        """
        if self._exe is None:
            log.info("lighting: openrgb isn't installed; skipping")
            return LightingReport()
        if not _LISTED.search(self._call("-l")):
            log.info("lighting: OpenRGB lists no devices; skipping")
            return LightingReport()
        notes: list[str] = []
        has_snapshot = False
        profiles = self._profiles()
        if DAY_PROFILE not in profiles:
            looks_dark = self._looks_dark()
            has_old = SNAPSHOT_PROFILE in profiles
            if looks_dark is None or (looks_dark and not has_old):
                return LightingReport(notes=(LEFT_ALONE_NOTE,))
            notes.append(NO_DAY_NOTE)
            if not looks_dark and (may_snapshot or not has_old):
                has_snapshot = self._save_snapshot(guard)
        if guard.is_abandoned:
            return LightingReport(notes=tuple(notes))
        self._call("-c", "000000")
        line = "OpenRGB turned off the lights"
        if has_snapshot:
            line += f", after saving their look as `{SNAPSHOT_PROFILE}`"
        return LightingReport((line,), tuple(notes))

    def restore(self, guard: StepGuard) -> LightingReport:
        """Load the `day` profile, else the snapshot.

        Raises:
            OSError: openrgb couldn't be run.
        """
        if self._exe is None:
            log.info("lighting: openrgb isn't installed; skipping")
            return LightingReport()
        profiles = self._profiles()
        profile = next((p for p in (DAY_PROFILE, SNAPSHOT_PROFILE) if p in profiles), None)
        if profile is None:
            # With no devices either, there's nothing to tell: sleep changed nothing.
            if not _LISTED.search(self._call("-l")):
                return LightingReport()
            return LightingReport(notes=(NOTHING_TO_LOAD_NOTE,))
        if guard.is_abandoned:
            return LightingReport()
        if _LOADED not in self._call("-p", profile):
            note = f"OpenRGB failed to load the `{profile}` profile"
            return LightingReport(notes=(note,), has_failed=True)
        return LightingReport((f"OpenRGB loaded the `{profile}` profile",))

    def _save_snapshot(self, guard: StepGuard) -> bool:
        if guard.is_abandoned:
            return False
        self._call("-sp", SNAPSHOT_PROFILE)
        if SNAPSHOT_PROFILE not in self._profiles():
            raise OSError(f"OpenRGB didn't save the {SNAPSHOT_PROFILE} profile")
        return True

    def _profiles(self) -> set[str]:
        """The saved profiles' names, lower case (OpenRGB matches them that way)."""
        return {name.lower() for name in _LISTED.findall(self._call("-lp"))}

    def _call(self, *args: str) -> str:
        return self._run([self._exe or "openrgb", *args])
