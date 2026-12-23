"""What every step of `setup update` shares: its error, the outside world and two helpers.

Lives apart from command.py so the pull, the lock and the report can use it without a cycle.
"""

import contextlib
import os
import re
import shutil
import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from signal_setup.autostart.scheduler import Scheduler, default_scheduler
from signal_setup.sync.command import run_sync

CGROUP_FILE = Path("/proc/self/cgroup")
# The main checkout's own lock in .git (see lock.py); every other *.lock there is git's.
LOCK_NAME = "signal-main-checkout.lock"
# How long started services get to come up (a slow stop can delay a start), and then how long
# they get to show they crash again, before the ones that aren't well are named.
SETTLE_S = 30.0
STEADY_S = 3.0
POLL_S = 0.5
# How long the stopped services get to end (systemd stops those named PartOf a target in the
# background, and a slow one must not still be running while the files change).
STOP_WAIT_S = 60.0
# How long a command gets to end after SIGTERM before it's killed.
TERMINATE_WAIT_S = 10.0

# Runs a command in a folder; its exit code and output (empty when it was shown as it ran).
Run = Callable[[Sequence[str], Path, bool], tuple[int, str]]


class UpdateError(RuntimeError):
    """A step that failed, in words."""


def run_command(argv: Sequence[str], cwd: Path, is_shown: bool) -> tuple[int, str]:
    """Run `argv` in `cwd`; 127 when the program isn't installed.

    A `git checkout` runs in a session of its own, so Ctrl+C and a closing terminal never reach
    it mid-way; the caller waits for it (see pull.py). When this process is interrupted meanwhile,
    any other command gets SIGTERM first (git removes its
    lock files on it; a kill would leave them) and is killed only if it doesn't end.
    """
    program = shutil.which(argv[0])
    if program is None:
        return 127, f"{argv[0]} isn't installed or isn't on PATH"
    # In English, since git's words are read.
    env = os.environ | {"LC_ALL": "C"}
    pipe = None if is_shown else subprocess.PIPE
    with subprocess.Popen(
        [program, *argv[1:]],
        cwd=cwd,
        env=env,
        stdout=pipe,
        stderr=pipe,
        # A file name can be any bytes on Linux; this way each survives the trip to git and back.
        encoding="utf-8",
        errors="surrogateescape",
        start_new_session=argv[1:2] == ("checkout",),
    ) as child:
        try:
            out, err = child.communicate()
        except BaseException:
            child.terminate()
            try:
                child.wait(TERMINATE_WAIT_S)
            except subprocess.TimeoutExpired:
                child.kill()
            raise
    return child.returncode, (out or "") + (err or "")


def runs_inside_signal() -> bool:
    """True when one of Signal's own services started this process, which stopping it would end."""
    try:
        return re.search(r"/signal-[^/]*\.service", CGROUP_FILE.read_text()) is not None
    except OSError:
        return False


@dataclass
class Deps:
    """The outside world, so tests can fake it."""

    run: Run = run_command
    scheduler: Scheduler = field(default_factory=default_scheduler)
    ask: Callable[[str], str] = input
    say: Callable[[str], None] = print
    sync: Callable[[Path, str], int] = lambda root, name: run_sync(root, name, False)
    is_inside: Callable[[], bool] = runs_inside_signal
    settle_s: float = SETTLE_S
    steady_s: float = STEADY_S
    stop_wait_s: float = STOP_WAIT_S


def git(root: Path, deps: Deps, *args: str) -> str:
    """The output of `git <args>`.

    Raises:
        UpdateError: git exited non-zero.
    """
    code, out = deps.run(("git", *args), root, False)
    if code != 0:
        raise UpdateError(f"git {args[0]} failed.\n{out.strip()}{lock_hint(root)}")
    return out


def lock_hint(root: Path) -> str:
    """What to do about lock files git left behind (index.lock, or a branch's), or ""."""
    folder = root / ".git"
    locks = {*folder.glob("*.lock"), *(folder / "refs").rglob("*.lock")} - {folder / LOCK_NAME}
    if not locks:
        return ""
    return (
        f"\nIn the way: {', '.join(sorted(map(str, locks)))}. Another git is at work, or one was "
        "killed and left that. When no git runs, it's safe to remove. Then run this again."
    )


def say_quietly(say: Callable[[str], None]) -> Callable[[str], None]:
    """`say` that ignores a terminal that has gone and can show any file name: no output may
    stand between a stop and the start of Signal."""

    def quiet(text: str) -> None:
        with contextlib.suppress(OSError):
            say(text.encode("utf-8", "backslashreplace").decode("utf-8"))

    return quiet


def run_step(cwd: Path, deps: Deps, *argv: str, shown: bool = True) -> None:
    """Run a command, shown as it runs unless `shown` is False.

    Raises:
        UpdateError: it exited non-zero.
    """
    code, out = deps.run(argv, cwd, shown)
    if code != 0:
        raise UpdateError(f"`{' '.join(argv)}` failed (exit {code}). {out.strip()}".strip())
