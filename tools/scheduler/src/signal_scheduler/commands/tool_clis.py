"""The Signal tool CLIs an allowed command may start, and the uv line that starts one.

An allowed command's argv must start with a name in TOOL_CLIS, so a shell or an
interpreter (`powershell`, `cmd`, `python`, `bash`) can never be an entry. The CLIs
aren't on PATH: each name maps to its project folder and runs as
`uv run [--env-file .env] --project tools/<folder> --frozen --no-sync <cli> <args>` from
the repo root (the pattern in tools/rcs rcs_tool/fast/cli_runner.py), and only when that
folder has its venv, so a bare name never resolves through PATH.
"""

import os
from pathlib import Path

from signal_scheduler.client import uv_run_argv
from signal_scheduler.paths import REPO_ROOT
from signal_scheduler.store import TOKEN_ENV

# CLI name -> its project folder under tools/. Left out on purpose: scheduler (it would
# change its own schedules), sessions (start_manager is the way to start agents), setup
# (installs and removes tools), console, vault and keyforge (secrets), publish (pushes
# outward) and the browser's server CLIs.
TOOL_CLIS = {
    "analysis-chamber": "analysis-chamber",
    "audiohub": "audiohub",
    "brief": "brief",
    "calendar": "calendar",
    "mail": "mail",
    "mail-digest": "mail-digest",
    "rcs": "rcs",
    "sleepmode": "sleepmode",
    "trading-desk": "trading-desk",
    "usage": "usage",
    "whiteboard": "whiteboard",
}
VENV_DIR = ".venv"


def is_tool_cli(name: object) -> bool:
    """True if `name` is a Signal tool CLI an allowed command may start."""
    return isinstance(name, str) and name in TOOL_CLIS


def launch_argv(argv: list[str], repo_root: Path | None = None) -> list[str]:
    """The uv command line that runs an allowed command's argv, from the repo root.

    Args:
        argv: The entry's argv; argv[0] is a tool CLI name.
        repo_root: Where `.env` and `tools/` are; None means the real repo root.

    Raises:
        ValueError: argv[0] isn't in TOOL_CLIS (checked again here, right before a launch),
            or the tool isn't set up.
    """
    root = repo_root or REPO_ROOT
    if not argv or not is_tool_cli(argv[0]):
        raise ValueError(f"{argv[:1]} isn't a Signal tool CLI")
    folder = TOOL_CLIS[argv[0]]
    # Without the tool's venv, `uv run --no-sync` would look the name up on PATH instead.
    if not (root / "tools" / folder / VENV_DIR).is_dir():
        raise ValueError(f"{argv[0]} isn't set up (tools/{folder} has no {VENV_DIR})")
    return uv_run_argv(folder, argv, root)


def child_env() -> dict[str, str]:
    """The environment for a `uv run` child: ours, minus VIRTUAL_ENV (the scheduler's own
    venv; the child picks its project's) and the scheduler's write token, if a caller
    passed one in."""
    hidden = {"VIRTUAL_ENV", TOKEN_ENV}
    return {key: value for key, value in os.environ.items() if key not in hidden}
