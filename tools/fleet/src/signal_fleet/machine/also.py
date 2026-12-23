"""`sender_on`: turning on here the tools the old PC had on (plan section 5).

This rule is newer than the rest of the move, so all of it lives here.
"""

from signal_fleet.errors import FleetError
from signal_fleet.machine.switches import (
    JOB_NAMES,
    SESSIONS,
    Run,
    Switches,
    autostart_rows,
    setup_rows,
    start_sessions,
)
from signal_fleet.paths import FleetPaths

LOGON = "logon"
MISSING = "missing"


def turn_on_also(
    switches: Switches,
    paths: FleetPaths,
    run: Run,
    also: tuple[str, ...],
    held: tuple[str, ...],
    old_name: str = "the old PC",
) -> list[str]:
    """Enable each tool's task or unit here, and start the ones that start at logon.

    One that waits for its time is only enabled, so no job run or digest is started.

    Returns:
        Words on what stayed off, one per tool.

    Raises:
        FleetError: a task that exists couldn't be turned on; run it again.
    """
    wanted = [tool for tool in also if tool not in held]  # held ones are told by restore_list
    if not wanted:
        return []
    rows = [row for row in autostart_rows(paths, run) if row["state"] != MISSING]
    switched_off = _switched_off(paths, run, wanted, rows)
    words: list[str] = []
    failed: list[str] = []
    for tool in wanted:
        own = [row for row in rows if row["tool"] == tool]
        if tool in switched_off:
            words.append(f"{tool} is switched off here with `setup active`, so it stays off")
            continue
        try:
            if own:
                for row in own:
                    _turn_on_row(switches, row)
            elif tool == SESSIONS and (paths.repo_root / "tools" / SESSIONS / ".venv").is_dir():
                start_sessions(paths, run)
            else:
                words.append(f"{tool} was on on {old_name} and isn't set up here")
        except FleetError as error:
            failed.append(f"{tool}: {error}")
    if failed:
        raise FleetError("couldn't turn everything on:\n" + "\n".join(failed))
    return words


def _switched_off(paths: FleetPaths, run: Run, wanted: list[str], rows: list[dict]) -> set[str]:
    """The wanted tools with their Active switch off."""
    # Only tools this install knows: `--only` refuses an id it doesn't.
    known = sorted({row["tool"] for row in rows} & set(wanted) | ({SESSIONS} & set(wanted)))
    if not known:
        return set()
    status = setup_rows(paths, run, "status", "--json", "--only", ",".join(known))
    return {row["id"] for row in status if row.get("active") is False}


def _turn_on_row(switches: Switches, row: dict) -> None:
    name = row["task"]
    switches.enable(name)
    if name in JOB_NAMES:
        return
    # Starting a timer only arms it; its service still waits for its time.
    if (row["trigger"] == LOGON or name.endswith(".timer")) and not switches.is_running(name):
        switches.start(name)
