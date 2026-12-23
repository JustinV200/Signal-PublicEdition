"""The `console` subcommands other than `open`: serve and hub start|stop|status.

Each takes the parsed arguments and returns an exit code; errors propagate to
cli/main.py, which prints them.
"""

import argparse
import asyncio
import contextlib
import logging
import signal
import sys
from pathlib import Path

from signal_console.cli.server_log import log_to_server_log
from signal_console.hub import find_console_hub, start_hub, stop_hub
from signal_console.paths import HUB_LOG_FILE, STATE_DIR, WEB_DIST_DIR
from signal_console.server import serve
from signal_console.status import is_hub_listening

log = logging.getLogger(__name__)


def run_serve(args: argparse.Namespace) -> int:
    """Run the server in the foreground until Ctrl+C or SIGTERM, logging to .state/server.log too.

    Returns 1 when the server couldn't start or stopped on an error (say the port is
    taken), after logging why; under the logon task that shows as the task's last result.
    """
    log_to_server_log(STATE_DIR)
    try:
        # Ctrl+C is how a foreground server is meant to stop.
        with contextlib.suppress(KeyboardInterrupt, asyncio.CancelledError):
            asyncio.run(_serve_until_stopped(args.port, STATE_DIR, WEB_DIST_DIR))
    except Exception:
        # Under pythonw (the logon task) there's no stderr: the log is the only trace.
        log.exception("The console server on port %d stopped", args.port)
        return 1
    return 0


def _cancel_once(task: "asyncio.Task[None]") -> None:
    if not task.cancelling():
        task.cancel()


async def _serve_until_stopped(port: int, state_dir: Path, web_dir: Path) -> None:
    """Serve, with SIGTERM (how systemd stops a service) as clean a stop as Ctrl+C.

    Without this it would leave daemon.json behind, naming a port that is no longer the console's.
    """
    task = asyncio.current_task()
    assert task is not None  # asyncio.run always runs a task
    if sys.platform != "win32":
        # Only the first counts: systemd and uv both send SIGTERM, and a second cancel would
        # cut the clean-up short.
        asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, _cancel_once, task)
    await serve(port, state_dir, web_dir)


def run_hub(args: argparse.Namespace) -> int:
    """Start, stop or report the voice hub."""
    if args.hub_command == "start":
        record = start_hub(STATE_DIR)
        print(f"Voice is starting (pid {record.pid}); output in {STATE_DIR / HUB_LOG_FILE}")
    elif args.hub_command == "stop":
        print(
            "Voice stopped."
            if stop_hub(STATE_DIR)
            else "Voice isn't running, so there was nothing to stop."
        )
    else:
        print(_describe_hub())
    return 0


def _describe_hub() -> str:
    process = find_console_hub(STATE_DIR)
    if asyncio.run(is_hub_listening()):
        started = f"by the console (pid {process.pid})" if process else "outside the console"
        return f"Voice is running, started {started}."
    if process is not None:
        return f"Voice is starting (pid {process.pid}), not listening yet."
    return "Voice isn't running."
