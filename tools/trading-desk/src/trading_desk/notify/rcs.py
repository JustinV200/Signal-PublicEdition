"""kind "rcs" (private config): text the owner through this repo's `rcs notify` CLI.

Mechanism: `uv run [--env-file .env] --project tools/rcs --frozen --no-sync rcs notify ...`
from the repo root, as an argument list with no shell (the same pattern rcs's own fast path uses
to call other tools). The text goes after `--` so a leading "-" is never read as an option.
The rcs CLI does the sleep-mode, rate-cap and brief-hold rules itself.
"""

import logging
import os
import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path

from trading_desk.config import REPO_ROOT
from trading_desk.notify.base import Notifier

log = logging.getLogger(__name__)
SOURCE = "trading-desk"
TIMEOUT_S = 60.0  # uv may need a moment to start; rcs itself sends in a few seconds

# argv -> exit code. Tests pass a fake.
Runner = Callable[[Sequence[str]], int]


def rcs_argv(text: str, repo_root: Path = REPO_ROOT) -> list[str]:
    """The uv command line for `rcs notify`; --env-file only when the repo .env exists."""
    env_file = ["--env-file", ".env"] if (repo_root / ".env").is_file() else []
    return [
        "uv", "run", *env_file, "--project", "tools/rcs", "--frozen", "--no-sync",
        "rcs", "notify", "--source", SOURCE, "--", text,
    ]  # fmt: skip


def _run(argv: Sequence[str]) -> int:
    """Run argv from the repo root, no shell; output is dropped (it holds no secrets, no need)."""
    env = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}
    done = subprocess.run(  # noqa: S603 - argv list, fixed program
        list(argv),
        cwd=REPO_ROOT,
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=TIMEOUT_S,
        check=False,
    )
    return done.returncode


class RcsNotifier(Notifier):
    """Texts the owner via `rcs notify`."""

    def __init__(self, runner: Runner = _run) -> None:
        self._runner = runner

    def send(self, text: str) -> bool:
        """True if rcs accepted the text (it may hold or rate-cap it, so not "delivered")."""
        try:
            code = self._runner(rcs_argv(text))
        except Exception as exc:  # noqa: BLE001 - incl. ValueError (NUL in text): never raise
            log.warning("rcs notify couldn't run: %s", type(exc).__name__)
            return False
        if code != 0:
            log.warning("rcs notify exited %s", code)
        return code == 0
