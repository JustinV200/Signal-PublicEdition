"""Run one `sleepmode` CLI command (sleep or wake) for a console button and return its output.

Same idea as whiteboard_cli.py: an argument list from the repo root, never a shell. The CLI's
refusal line (`sleepmode: the wake time ... has already passed`) becomes the error the console
shows. A `sleep` starts the keeper, OpenRGB's server and maybe the whiteboard daemon as its
descendants, so a timeout or cancel kills only the direct process, never its tree.
"""

import asyncio
import contextlib
import logging
import shutil
from collections.abc import Sequence

from signal_console.actions.cli_process import StepFailed, decode, start_cli

# As in .mcp.json for sleepmode. --no-sync: the venv is synced separately (see whiteboard_cli).
SLEEPMODE_ARGS = ("run", "--project", "tools/sleepmode", "--frozen", "--no-sync", "sleepmode")
# Under the page's 120 s PENDING_MAX_MS, so the button stops working before the page gives up.
TIMEOUT_S = 110.0
ERROR_PREFIX = "sleepmode: "
MAX_ERROR_CHARS = 400

log = logging.getLogger(__name__)


async def run_sleepmode(args: Sequence[str], base_command: Sequence[str] | None = None) -> str:
    """Run `sleepmode <args>` from the repo root and return its stdout.

    Args:
        args: The fixed arguments after `sleepmode` (a checked `--wake=<time>` at most).
        base_command: The program to run instead of `uv run ... sleepmode` (tests).

    Raises:
        StepFailed: uv is missing, it couldn't start, it timed out, or it exited non-zero
            (the CLI's refusal line).
        asyncio.CancelledError: The action was cancelled; the CLI's process was killed first.
    """
    process = await start_cli([*(base_command or _uv_sleepmode()), *args])
    try:
        stdout, stderr = await asyncio.wait_for(process.communicate(), TIMEOUT_S)
    except TimeoutError as error:
        await _kill(process)
        raise StepFailed(f"sleep mode didn't finish within {TIMEOUT_S:g} s") from error
    except asyncio.CancelledError:
        await _kill(process)
        raise
    out, err = decode(stdout), decode(stderr)
    if process.returncode != 0:
        log.warning("sleepmode %s exited %s: %s", list(args), process.returncode, err)
        raise StepFailed(_failure_text(err, process.returncode))
    return out


async def _kill(process: asyncio.subprocess.Process) -> None:
    # shortcut: kills only the direct `uv` process, so the CLI's python child may run on to
    # its own deadlines; upgrade if that child ever outlives a timeout in practice.
    with contextlib.suppress(ProcessLookupError):  # Already gone.
        process.kill()
    await process.wait()


def _uv_sleepmode() -> list[str]:
    uv = shutil.which("uv")
    if uv is None:
        raise StepFailed("uv isn't on PATH")
    return [uv, *SLEEPMODE_ARGS]


def _failure_text(err: str, code: int | None) -> str:
    # The CLI's own refusal line (stderr also carries its log lines), else stderr's tail.
    lines = err.splitlines()
    refusals = [line.removeprefix(ERROR_PREFIX) for line in lines if line.startswith(ERROR_PREFIX)]
    text = refusals[0] if refusals else (lines[-1] if lines else f"sleepmode exited {code}")
    return text[:MAX_ERROR_CHARS]
