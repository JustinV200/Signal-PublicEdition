"""Runs the usage tool's CLI as its own process (the tools stay standalone: no import of usage).

Shared by the reporter (`usage record`) and the guard (`usage check`).
"""

import asyncio
import os

from claude_sessions.config import REPO_ROOT

USAGE_COMMAND = (
    "uv", "run", "--project", str(REPO_ROOT / "tools" / "usage"), "--frozen", "--no-sync", "usage",
)  # fmt: skip


async def run_usage_command(args: list[str], stdin: bytes, timeout_s: float) -> bytes:
    """Run `usage <args>` with `stdin`, and return its stdout.

    Args:
        args: The usage subcommand and its flags.
        stdin: Bytes piped to the command.
        timeout_s: Seconds before it is killed.

    Returns:
        What the command printed on stdout.

    Raises:
        RuntimeError: It exited non-zero (the message has its last stderr line).
        TimeoutError: It took longer than timeout_s (it is killed).
        asyncio.CancelledError: The caller was cancelled (it is killed).
        OSError: It couldn't be started (no uv on PATH).
    """
    process = await asyncio.create_subprocess_exec(
        *USAGE_COMMAND,
        *args,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env={**os.environ, "PYTHONUTF8": "1"},
    )
    try:
        async with asyncio.timeout(timeout_s):
            stdout, stderr = await process.communicate(stdin)
    except (TimeoutError, asyncio.CancelledError):  # Nobody is left to read it.
        process.kill()
        raise
    if process.returncode != 0:
        lines = stderr.decode("utf-8", "replace").strip().splitlines()
        message = lines[-1] if lines else ""
        raise RuntimeError(f"usage {args[0]} exited {process.returncode}: {message}")
    return stdout
