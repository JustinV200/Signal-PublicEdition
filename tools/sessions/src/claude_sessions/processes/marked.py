"""Agent and room run processes found by their marker, for systems without job objects.

A room run's CLI (and an ACP agent's) gets SIGNAL_ROOM_RUN=<run or agent id>, and everything it
starts inherits it, wherever it moves in the process tree. Claude's shell tool puts children in
groups of their own, so a process group wouldn't find them. A process that clears its own
environment is missed; only a run with a shell could do that.
"""

import contextlib
import os
import time

import psutil

RUN_MARKER_ENV = "SIGNAL_ROOM_RUN"
# How long kill_marked keeps at it before reporting that something is left.
KILL_WAIT_S = 5.0
_POLL_S = 0.05


def marked_processes(run_ids: set[str]) -> list[psutil.Process]:
    """The live processes marked with one of run_ids (only this user's can be read)."""
    found = []
    for process in psutil.process_iter():
        try:
            if process.environ().get(RUN_MARKER_ENV) not in run_ids:
                continue
            if process.status() != psutil.STATUS_ZOMBIE:
                found.append(process)
        except (psutil.Error, OSError):
            continue  # Gone meanwhile, or another user's.
    return found


def stop_command(pid: int, run_id: str) -> bool:
    """Kill one marked process and its children (a command that ran past its time limit).

    Args:
        pid: The command's process, as the agent reported it; 0 or less is never ours.
        run_id: The marker it must carry.

    Returns:
        True when it is gone, also when it already was. False when it isn't marked with
        run_id (nothing is touched then) or won't die. Blocks up to KILL_WAIT_S.
    """
    if pid <= 0:
        return False
    try:
        process = psutil.Process(pid)
        if process.environ().get(RUN_MARKER_ENV) != run_id:
            return False
        tree = [*process.children(recursive=True), process]
    except psutil.NoSuchProcess:  # A zombie too.
        return True
    except (psutil.Error, OSError, ValueError, OverflowError):
        return False
    for member in tree:
        with contextlib.suppress(psutil.Error):
            member.kill()
    _, alive = psutil.wait_procs(tree, timeout=KILL_WAIT_S)
    return not any(_is_running(member) for member in alive)


def _is_running(process: psutil.Process) -> bool:
    """False for a process that is gone or only waits to be collected."""
    try:
        return process.status() != psutil.STATUS_ZOMBIE
    except psutil.Error:
        return False


def kill_marked(run_ids: set[str]) -> bool:
    """Kill every marked process, repeating until two looks in a row find none.

    This process and its parents are never killed, marked or not: a daemon started from an
    agent's shell carries that agent's marker.

    One empty look isn't trusted: on Linux a process that just started shows no environment
    for a few milliseconds.

    Returns:
        False when some were still alive KILL_WAIT_S after the first kill. Blocks that long,
        plus the scans, and at least _POLL_S.
    """
    # Counted from the first kill: on a busy Windows PC one scan can outlast the limit, and
    # what it found must still be killed.
    deadline = None
    empty_looks = 0
    spared = {os.getpid(), *(parent.pid for parent in psutil.Process().parents())}
    while empty_looks < 2:
        if processes := [p for p in marked_processes(run_ids) if p.pid not in spared]:
            empty_looks = 0
            if deadline is not None and time.monotonic() > deadline:
                return False
            for process in processes:
                with contextlib.suppress(psutil.Error):  # Gone already; the next look tells.
                    process.kill()
            deadline = deadline or time.monotonic() + KILL_WAIT_S
        else:
            empty_looks += 1
        if empty_looks < 2:
            time.sleep(_POLL_S)
    return True
