"""Re-read the ask rules before each action, so a Browser-page save applies at once.

Only [gates] always_confirm, patterns and no_confirm_origins are swapped live. [policy]
is baked into Edge's launch flags (host-resolver rules, the request guard) and the
dialog wait is built at start, so those, and allow_secret_fields, keep their start
values until the browser tool next starts. The file is read through
governed_settings, so a hand edit that loosens the approved record changes nothing.
"""

import logging
import os
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from browser_tool.actions import ActionContext
from browser_tool.config import ConfigError, GateSettings, load_settings
from browser_tool.rules import DEFAULT_FILES, RulesFiles, governed_settings, profile_for_path
from browser_tool.rules.governed import NO_RECORD
from browser_tool.rules.profiles import DESKTOP_PROFILE

logger = logging.getLogger(__name__)

# (mtime_ns, size) of a file, or None when it can't be read.
Stamp = tuple[int, int] | None


class LiveGates:
    """Notices a changed config file or approved record and swaps the ask rules in."""

    def __init__(
        self,
        config_path: Path | None,
        started: GateSettings,
        files: RulesFiles = DEFAULT_FILES,
        stat: Callable[[Path], os.stat_result] = os.stat,
    ) -> None:
        """Remember the start-time gates; the first refresh re-reads unconditionally.

        Args:
            config_path: The `--config` value (None is the desktop file).
            started: The gates the server started with; their dialog wait and
                allow_secret_fields stay in force for the whole run.
            files: Where the files and records live (tests pass a tmp folder).
            stat: os.stat, replaceable in tests.
        """
        self._config_path = config_path
        self._started = started
        self._files = files
        self._stat = stat
        self._profile = profile_for_path(config_path, files)
        # No stamp yet: the first refresh always re-reads, so a save that landed between
        # main's read and this constructor is still applied.
        self._stamp: tuple[Stamp, Stamp] | None = None

    def refresh(self, ctx: ActionContext) -> None:
        """Swap in the file's ask rules when the file or record changed. Never raises."""
        try:
            stamp = self._read_stamp()
            if stamp == self._stamp:
                return
            # Stored first, so a broken file logs once instead of before every action.
            self._stamp = stamp
            gates = self._load_gates()
            if gates is not None and gates != ctx.settings.gates:
                ctx.replace_gates(gates)
                logger.info(
                    "ask rules re-read: asks before %s; %d own patterns; Enter trusted on %d sites",
                    ", ".join(gates.always_confirm) or "nothing",
                    len(gates.patterns),
                    len(gates.no_confirm_origins),
                )
        except Exception as error:  # noqa: BLE001 - a re-read must never fail a browser action
            logger.warning("kept the ask rules in force: %s", type(error).__name__)

    def _load_gates(self) -> GateSettings | None:
        """The in-force gates from the file, or None to keep the current ones."""
        try:
            settings = load_settings(self._config_path)
            governed = governed_settings(
                settings, self._config_path, adopt=False, files=self._files
            )
        except (ConfigError, ValueError, OSError) as error:
            logger.warning("kept the ask rules in force: %s", error)
            return None
        if self._profile is not None and governed.approval == NO_RECORD:
            # The record vanished mid-run: don't trust the file blindly.
            logger.warning("kept the ask rules in force: the allowed-rules record is missing")
            return None
        # confirm_timeout_s and allow_secret_fields are fixed at start.
        return replace(
            governed.settings.gates,
            confirm_timeout_s=self._started.confirm_timeout_s,
            allow_secret_fields=self._started.allow_secret_fields,
        )

    def _read_stamp(self) -> tuple[Stamp, Stamp]:
        """Stamps of the config file and the record."""
        config = self._config_path or self._files.config_path(DESKTOP_PROFILE)
        record = self._files.record_path(self._profile) if self._profile else None
        return self._stamp_of(config), self._stamp_of(record)

    def _stamp_of(self, path: Path | None) -> Stamp:
        if path is None:
            return None
        try:
            info = self._stat(path)
        except OSError:
            return None
        return info.st_mtime_ns, info.st_size
