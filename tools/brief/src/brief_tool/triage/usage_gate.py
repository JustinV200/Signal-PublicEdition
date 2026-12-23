"""The usage gate: may triage spend a model turn right now?

The scheduler's usage guard covers agent-work actions, not tool commands, so triage asks
`usage check --json --refresh` itself. It fails closed: anything but a clean, non-"pause"
verdict (a pause, the command missing, an error, a timeout) means rules-only.
"""

import json
import os
import subprocess
from collections.abc import Callable
from pathlib import Path

USAGE_TIMEOUT_S = 60
# .../tools/brief/src/brief_tool/triage/usage_gate.py -> the repo root
REPO_ROOT = Path(__file__).resolve().parents[5]
USAGE_ARGV = (
    "uv", "run", "--project", "tools/usage", "--frozen", "--no-sync",
    "usage", "check", "--json", "--refresh",
)  # fmt: skip
PAUSE = "pause"
# The scheduler runs this windowless; without the flag a console window would flash.
NO_WINDOW = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
UNAVAILABLE = "usage check unavailable"


def model_gate(run: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run) -> str | None:
    """None when usage says the model may run, else words why not.

    Args:
        run: subprocess.run, swapped for a fake in tests.

    Returns:
        None for a clean non-pause verdict; "usage check said pause" or "usage check
        unavailable" otherwise. The usage tool's own reason is never printed.
    """
    try:
        done = run(
            list(USAGE_ARGV),
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            timeout=USAGE_TIMEOUT_S,
            creationflags=NO_WINDOW,
        )
        answer = json.loads(done.stdout) if done.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return UNAVAILABLE
    verdict = answer.get("verdict") if isinstance(answer, dict) else None
    if not isinstance(verdict, str):
        return UNAVAILABLE
    return "usage check said pause" if verdict == PAUSE else None
