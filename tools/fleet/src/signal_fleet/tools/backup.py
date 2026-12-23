"""The two things fleet asks backup: what this PC has, and to record the handover."""

from collections.abc import Callable
from pathlib import Path

from signal_fleet.errors import FleetError
from signal_fleet.machine.switches import Run
from signal_fleet.payload import Sources, read_sources
from signal_fleet.tools.call import last_words, run_tool

RUN_TIMEOUT_S = 3600
# `backup run`: 0 good, 3 some files left out (both recorded), 4 another run is going.
RECORDED, BUSY = (0, 3), 4
BUSY_RETRIES = 3
BUSY_WAIT_S = 60
RUN_WORDS = "`uv run --project tools/backup backup run`"


def backup_sources(root: Path, run: Run) -> Sources:
    """`backup sources --json`.

    Raises:
        FleetError: backup didn't run.
        Refused: it printed something fleet can't read.
    """
    done = run_tool(root, run, "backup", "sources", "--json")
    if done.code != 0:
        raise FleetError(f"`backup sources` failed: {last_words(done)}")
    return read_sources(done.out.decode("utf-8", "replace"))


def record_handover(root: Path, run: Run, sleep: Callable[[float], None]) -> str | None:
    """Run a backup on a PC that just handed over, if backup is set up here.

    Returns:
        Words for the owner, or None when backup isn't set up.
    """
    if not (root / "tools" / "backup" / ".state" / "repo" / "config").is_file():
        return None
    for attempt in range(BUSY_RETRIES + 1):
        try:
            done = run_tool(root, run, "backup", "run", timeout_s=RUN_TIMEOUT_S)
        except FleetError:
            break
        if done.code in RECORDED:
            return "Backup has recorded the handover."
        if done.code != BUSY or attempt == BUSY_RETRIES:
            break
        sleep(BUSY_WAIT_S)
    return f"The backup run didn't go through. Run {RUN_WORDS} on this PC later, so it knows."
