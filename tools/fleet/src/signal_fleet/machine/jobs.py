"""Job applications during a move (plan section 5, the jobs contract).

Wait for a run before anything is switched off, and never end one. jobhunt's runner.json says
which PC applies: {"v":1,"machine":null} is "let go".
"""

import json
import platform
import time
from collections.abc import Callable
from pathlib import Path

from signal_fleet.errors import FleetError, StillRunning
from signal_fleet.machine.switches import Run
from signal_fleet.paths import FleetPaths, save_json
from signal_fleet.proc import run_program, tool_argv

OLD_PC_LIMIT_S = 3 * 3600 + 15 * 60  # a run ends by itself within 3 hours
POLL_S = 10
STATUS_TIMEOUT_S = 120
LET_GO = {"v": 1, "machine": None}
WAITING_WORDS = (
    "A job run is going. It ends by itself within 3 hours, or press Stop run on the Job hunt page."
)


def wait_for_job_run(
    paths: FleetPaths,
    limit_s: float,
    sleep: Callable[[float], None] = time.sleep,
    run: Run = run_program,
    say: Callable[[str], None] = print,
) -> None:
    """Return once no job run is going. `limit_s` 0 doesn't wait at all (the new PC).

    Raises:
        StillRunning: one is still going after `limit_s`, or whether one is can't be told.
    """
    if not (paths.repo_root / "tools" / "jobhunt" / ".venv").is_dir():
        return
    waited = 0.0
    while _is_going(paths, run):
        if limit_s <= 0:
            raise StillRunning(
                f"a job run is going on {platform.node()}; run this again when it has ended"
            )
        if waited >= limit_s:
            raise StillRunning("a job run is still going; run this again when it has ended")
        if not waited:
            say(WAITING_WORDS)
        sleep(POLL_S)
        waited += POLL_S


def _is_going(paths: FleetPaths, run: Run) -> bool:
    """`jobhunt status`'s `going`. Its exit code says how the last run went, so it's ignored."""
    argv = [*tool_argv(paths.repo_root, "jobhunt", "status")]
    argv.insert(argv.index("--frozen") + 1, "--no-sync")
    try:
        done = run(argv, cwd=paths.repo_root, timeout_s=STATUS_TIMEOUT_S)
        going = json.loads(done.out)["going"]
        if not isinstance(going, bool):
            raise ValueError("`going` isn't true or false")
    except (FleetError, ValueError, KeyError, TypeError) as error:
        # Never guess that nothing is running.
        detail = error if isinstance(error, FleetError) else done.err.strip()[-500:] or error
        raise StillRunning(f"can't tell whether a job run is going: {detail}") from None
    return going


def _runner_file(paths: FleetPaths) -> Path:
    return paths.repo_root / "tools" / "jobhunt" / ".state" / "runner.json"


def let_go_of_jobs(paths: FleetPaths) -> None:
    """Write runner.json as "let go", whether it was there or not.

    Raises:
        FleetError: it can't be written.
    """
    try:
        save_json(_runner_file(paths), LET_GO)
    except OSError as error:
        raise FleetError(f"couldn't write {_runner_file(paths)}: {error.strerror}") from None


def jobs_let_go(paths: FleetPaths) -> bool:
    """Whether runner.json says this PC let go; unreadable counts as no."""
    try:
        return json.loads(_runner_file(paths).read_text(encoding="utf-8")) == LET_GO
    except (OSError, ValueError):
        return False


def clear_job_claim(paths: FleetPaths) -> None:
    """Delete runner.json; missing is fine.

    Raises:
        FleetError: it's there and can't be deleted.
    """
    try:
        _runner_file(paths).unlink(missing_ok=True)
    except OSError as error:
        raise FleetError(f"couldn't delete {_runner_file(paths)}: {error.strerror}") from None
