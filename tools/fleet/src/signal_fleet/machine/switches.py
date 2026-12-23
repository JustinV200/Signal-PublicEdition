"""Signal's switches on this PC: what Task Scheduler and systemd must do, and the shared restore.

windows_tasks.py and systemd_units.py implement Switches; default_switches picks one by platform.
"""

import json
import sys
from collections.abc import Callable
from typing import Protocol

from signal_fleet.errors import FleetError
from signal_fleet.move import WasOn
from signal_fleet.paths import FleetPaths
from signal_fleet.proc import Done, run_program, tool_argv

# A job run: fleet never starts one and never ends one (the jobs contract).
JOB_NAMES = ("Signal job applications", "signal-jobhunt.service")
SESSIONS = "sessions"
SETUP_TIMEOUT_S = 600
SESSIONS_TIMEOUT_S = 120

Run = Callable[..., Done]  # run_program's shape; tests pass a fake


class Switches(Protocol):
    """One platform's tasks or units."""

    def what_is_on(self) -> WasOn:
        """Read only."""

    def all_off(self) -> None:
        """Turn every Signal switch off and stop what it runs, the console first. Repeatable."""

    def restore(
        self, was_on: WasOn, held: tuple[str, ...] = (), also: tuple[str, ...] = ()
    ) -> list[str]:
        """Turn `was_on` back on without the held tools, then the `also` tools (also.py).

        Returns:
            Words on what stayed off.

        Raises:
            FleetError: a switch that exists couldn't be turned on; run it again.
        """

    def not_setups(self, known: set[str]) -> list[tuple[str, str]]:
        """(name, script path) of each Signal task or unit whose name isn't in `known`."""

    def still_on(self) -> list[str]:
        """What is on or running, in words; empty when everything is off."""

    def ancestors_it_would_stop(self) -> list[str]:
        """The processes above this one that all_off or a sessions shutdown would end."""

    # What restore_list and also.py act through.
    def exists(self, name: str) -> bool: ...
    def is_running(self, name: str) -> bool: ...
    def enable(self, name: str) -> None: ...
    def start(self, name: str) -> None: ...


def default_switches(paths: FleetPaths, run: Run = run_program) -> Switches:
    """This OS's Switches."""
    # Imported here: each backend imports this file.
    if sys.platform == "win32":
        from signal_fleet.machine.windows_tasks import WindowsSwitches

        return WindowsSwitches(paths, run)
    from signal_fleet.machine.systemd_units import SystemdSwitches

    return SystemdSwitches(paths, run)


def autostart_rows(paths: FleetPaths, run: Run) -> list[dict]:
    """`setup autostart`'s rows: which task or unit each tool has here.

    Raises:
        FleetError: setup failed or printed something else.
    """
    return setup_rows(paths, run, "autostart")


def setup_rows(paths: FleetPaths, run: Run, *args: str) -> list[dict]:
    """The JSON array a `setup` command prints."""
    argv = tool_argv(paths.repo_root, "setup", *args)
    done = run(argv, cwd=paths.repo_root, timeout_s=SETUP_TIMEOUT_S)
    try:
        rows = json.loads(done.out)
        if done.code != 0 or not isinstance(rows, list):
            raise ValueError
    except ValueError:
        raise FleetError(f"`setup {' '.join(args)}` failed: {done.err.strip()[-500:]}") from None
    return rows


def was_on_from(enabled: list[str], running: list[str], sessions: bool, rows: list[dict]) -> WasOn:
    """The WasOn of these names, each mapped to its tool by setup's rows."""
    tools = {}
    for row in rows:
        tools[row["task"]] = row["tool"]
        if row["task"].endswith(".timer"):  # its service runs under the same switch
            tools[row["task"].removesuffix(".timer") + ".service"] = row["tool"]
    return WasOn(
        enabled=tuple(sorted(enabled)),
        running=tuple(sorted(name for name in running if name not in JOB_NAMES)),
        sessions=sessions,
        tools={name: tools[name] for name in {*enabled, *running} if name in tools},
    )


def start_sessions(paths: FleetPaths, run: Run) -> None:
    """Start the sessions daemon where it has no task or unit: `sessions list` does it.

    Raises:
        FleetError: it failed.
    """
    argv = tool_argv(paths.repo_root, SESSIONS, "list")
    done = run(argv, cwd=paths.repo_root, timeout_s=SESSIONS_TIMEOUT_S)
    if done.code != 0:
        raise FleetError(f"the sessions daemon didn't start: {done.err.strip()[-500:]}")


def restore_list(
    switches: Switches, paths: FleetPaths, run: Run, was_on: WasOn, held: tuple[str, ...]
) -> list[str]:
    """Put back the saved list without the held tools; every one is tried before any failure.

    Returns:
        Words on what stayed off.

    Raises:
        FleetError: something that exists couldn't be turned on, so the list must be kept.
    """
    words = [f"{tool} stays off until its checklist line is ticked" for tool in held]
    failed: list[str] = []
    wanted = [(name, switches.enable) for name in was_on.enabled]
    wanted += [(name, switches.start) for name in was_on.running if name not in JOB_NAMES]
    for name, act in wanted:
        if was_on.tools.get(name) in held:
            continue
        try:
            if not switches.exists(name):
                words.append(f"{name} no longer exists, so it wasn't turned on")
            elif act == switches.enable or not switches.is_running(name):
                act(name)
        except FleetError as error:
            # A task that ran while switched off can't be started again; that loses nothing.
            if act == switches.start and name not in was_on.enabled:
                words.append(f"{name} was running but switched off, and wasn't started")
            else:
                failed.append(f"{name}: {error}")
    has_switch = any(was_on.tools.get(name) == SESSIONS for name in was_on.running)
    if was_on.sessions and not has_switch and SESSIONS not in held:
        try:
            start_sessions(paths, run)
        except FleetError as error:
            failed.append(str(error))
    if failed:
        raise FleetError("couldn't turn everything back on:\n" + "\n".join(failed))
    return list(dict.fromkeys(words))  # a name both enabled and running is told once
