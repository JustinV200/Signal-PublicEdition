"""Run one outside program (restic, git, the Proton CLI, icacls) and collect its output.

Every child the backup starts goes through here, so tests can put fakes in one place:
callers use `proc.run_program`, not a name imported from this module.
"""

import contextlib
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

from signal_backup.errors import BackupError, NotFinished
from signal_backup.proc_tree import SPAWN_OPTIONS, ProcessTree

# How long the output is waited for once the tree has been killed.
DRAIN_TIMEOUT_S = 10.0


@dataclass(frozen=True)
class Done:
    """A program that ran to its end: exit code and both streams as text."""

    code: int
    out: str
    err: str


def run_program(
    argv: list[str],
    *,
    env: dict[str, str] | None = None,
    cwd: Path | None = None,
    timeout_s: float,
) -> Done:
    """Run `argv` without a shell, window or stdin and wait for it.

    Args:
        argv: The program and its arguments.
        env: Variables set on top of this process's environment.
        cwd: Where it runs; this process's folder if None.
        timeout_s: It and everything it started are killed after this long.

    Returns:
        Its exit code and output; a non-zero code is the caller's to judge.

    Raises:
        NotFinished: It didn't finish in time.
        BackupError: It couldn't be started.
    """
    name = Path(argv[0]).name
    try:
        process = subprocess.Popen(
            argv,
            env=None if env is None else {**os.environ, **env},
            cwd=cwd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            encoding="utf-8",
            errors="replace",
            **SPAWN_OPTIONS,
        )
    except OSError as error:
        raise BackupError(f"{name} couldn't be started: {error}") from error
    tree = ProcessTree(process)
    try:
        out, err = process.communicate(timeout=timeout_s)
    except subprocess.TimeoutExpired as error:
        words = f"{name} didn't finish in {timeout_s:.0f} s and was stopped"
        raise NotFinished(words) from error
    finally:
        if process.returncode is None or process.stdout and not process.stdout.closed:
            _end(process, tree)
        tree.close()
    return Done(process.returncode, out, err)


def _end(process: subprocess.Popen, tree: ProcessTree) -> None:
    """Kill the whole tree after a time limit or an interrupt, and don't wait long for it."""
    tree.kill()
    # A timeout here means something outside the tree holds the output; its reader threads are
    # left behind.
    with contextlib.suppress(subprocess.TimeoutExpired):
        process.communicate(timeout=DRAIN_TIMEOUT_S)
