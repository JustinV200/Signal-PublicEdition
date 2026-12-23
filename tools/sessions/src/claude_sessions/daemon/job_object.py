"""kill_children_with_daemon: puts the daemon in a Windows job object that dies with it.

Each session runs a claude.exe, which starts its own MCP servers. If the
daemon is killed hard (Task Manager, a crash), nothing would stop them. A job
object with JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE fixes that: the daemon holds
the only handle, children join the job automatically, and when the daemon's
process ends Windows closes the handle and kills every process in the job.
Nested jobs (Windows 8+) let this work even when the daemon was started
inside another job.

The job also sets JOB_OBJECT_LIMIT_BREAKAWAY_OK, so a child created with
CREATE_BREAKAWAY_FROM_JOB (the console, started by tools/console launch.py)
can leave the job and outlive a daemon restart. Without it Windows refuses
the breakaway and the console dies with the daemon. SILENT_BREAKAWAY_OK is
deliberately not set: ordinary children are still killed on close.

On POSIX there is no job object. Each session's claude is started through
agents/claude/pdeathsig_exec.py, which has the kernel SIGKILL it when the daemon (the
thread that spawned it) dies, however the daemon dies. serve() also turns
SIGTERM into a shutdown request, so it stops its sessions cleanly first.
"""

import logging
import os

from claude_sessions.processes import BREAKAWAY_OK, KILL_ON_JOB_CLOSE, JobObject

logger = logging.getLogger(__name__)

# The daemon's job: held here, and never closed, so it lives exactly as long as the process.
_held: list[JobObject] = []


def kill_children_with_daemon() -> bool:
    """Put this process in a kill-on-close job, so its children die with it.

    Returns:
        True when the cleanup is in place; False (with a warning) when it couldn't
        be set up. The daemon still runs either way.
    """
    if os.name != "nt":
        return True  # POSIX: the kernel does it (see the module docstring)
    try:
        # BREAKAWAY_OK lets only CREATE_BREAKAWAY_FROM_JOB children leave (the console).
        job = JobObject(KILL_ON_JOB_CLOSE | BREAKAWAY_OK)
        _held.append(job)
        job.assign_current()
    except OSError as error:
        logger.warning(
            "Couldn't put the daemon in a job (%s); a hard daemon crash may leave claude.exe "
            "processes running",
            error,
        )
        return False
    logger.info("Daemon is in a kill-on-close job; its sessions die with it")
    return True
