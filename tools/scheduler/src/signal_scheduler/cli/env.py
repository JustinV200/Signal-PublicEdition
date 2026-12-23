"""CliEnv: everything a CLI command reads from outside, gathered so tests can swap it."""

import os
import sys
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, tzinfo
from pathlib import Path
from typing import TextIO

from signal_scheduler.checks import CheckContext
from signal_scheduler.commands import AskOwner, ask_owner
from signal_scheduler.config import Settings, load_settings
from signal_scheduler.paths import STATE_DIR


@dataclass
class CliEnv:
    """The CLI's inputs and outputs.

    Attributes:
        state_dir: The .state folder (items, history, token, run queue).
        environ: Environment variables (the write token comes from here).
        stdin, stdout: Where JSON input is read and results are printed.
        now: The time of this command (aware).
        tz: The zone wall times are in; None means this PC's zone.
        settings: Caps and minimums; loaded from config when not given.
        config_file: The config holding the allowed commands; None means the default.
        ask_owner: Shows the desktop Allow/Deny dialog (`commands set`; tests fake it).
    """

    state_dir: Path = STATE_DIR
    environ: Mapping[str, str] = field(default_factory=lambda: os.environ)
    stdin: TextIO = field(default_factory=lambda: sys.stdin)
    stdout: TextIO = field(default_factory=lambda: sys.stdout)
    now: datetime = field(default_factory=lambda: datetime.now().astimezone())
    tz: tzinfo | None = None
    settings: Settings | None = None
    config_file: Path | None = None
    ask_owner: AskOwner = ask_owner

    def check_context(self) -> CheckContext:
        """The validator's context for this command (loads config on first use)."""
        if self.settings is None:
            self.settings = load_settings()
        return CheckContext(
            now=self.now, settings=self.settings, tz=self.tz, config_file=self.config_file
        )
