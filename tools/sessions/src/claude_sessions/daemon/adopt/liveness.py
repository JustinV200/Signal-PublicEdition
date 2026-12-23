"""Is the process a registry entry names still the one that wrote it? (pids get reused)

Claude Code records its process start time as `procStart`. Its format
depends on the platform:
- Windows: a FILETIME, 100 ns ticks since 1601-01-01 (Claude Code 2.1.341).
- Linux: field 22 of /proc/<pid>/stat, clock ticks since boot (checked on
  the Ubuntu 26.04 and Arch VMs with Claude Code 2.1.347).
Both are turned into seconds since the epoch and compared with psutil's
creation time for the pid. A process we may not inspect counts as stale, and
so does every entry on another platform (macOS), whose format is unknown.
"""

import os
import sys

import psutil

FILETIME_TICKS_PER_S = 10_000_000
# Seconds from the FILETIME epoch (1601-01-01) to the Unix epoch.
FILETIME_EPOCH_OFFSET_S = 11_644_473_600
# The research spike found every live entry within this of psutil's time (s02, evidence 7).
MATCH_TOLERANCE_S = 1.0


def recorded_start_epoch(proc_start: int) -> float | None:
    """A registry procStart as seconds since the epoch, or None where its format isn't known.

    Args:
        proc_start: The parsed procStart (or a key file's start time).
    """
    if sys.platform == "win32":
        return proc_start / FILETIME_TICKS_PER_S - FILETIME_EPOCH_OFFSET_S
    if sys.platform.startswith("linux"):
        # psutil computes create_time the same way (boot time + ticks / CLK_TCK).
        return psutil.boot_time() + proc_start / os.sysconf("SC_CLK_TCK")
    return None


def is_same_process(pid: int, proc_start: int) -> bool:
    """True when pid is alive and started when the registry says (within MATCH_TOLERANCE_S).

    Args:
        pid: The process id from the registry.
        proc_start: Its recorded start time.
    """
    recorded = recorded_start_epoch(proc_start)
    if recorded is None:
        return False
    try:
        created = psutil.Process(pid).create_time()
    except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
        return False
    return abs(created - recorded) <= MATCH_TOLERANCE_S
