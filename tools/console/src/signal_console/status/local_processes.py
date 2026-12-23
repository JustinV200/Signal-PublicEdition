"""Is the desktop browser or Docker Desktop running? One read-only scan of the process table.

The desktop browser is tools/browser's dedicated profile: an msedge.exe (on Linux any
Chromium-family browser) whose command line names that profile folder. Docker Desktop (which the
docker browser's containers need) is its backend process. Listing every
process costs tens of milliseconds, so callers run this in a thread and cache it.
"""

import sys
from dataclasses import dataclass
from pathlib import Path

import psutil

EDGE_EXES = frozenset({"msedge.exe", "msedge"})  # Windows
# On Linux the agents' browser can be any of these.
LINUX_BROWSER_EXES = frozenset(
    {
        "chromium",
        "chromium-browser",
        "google-chrome-stable",
        "google-chrome",
        "chrome",
        "microsoft-edge-stable",
        "microsoft-edge",
        "msedge",
        "brave",
        "brave-browser",
    }
)
# Docker's engine-side process names (the Windows UI alone isn't enough; dockerd is Linux's).
DOCKER_EXES = frozenset(
    {"com.docker.backend.exe", "com.docker.build.exe", "dockerd.exe", "dockerd"}
)


@dataclass(frozen=True)
class LocalProcesses:
    """What the scan found."""

    is_desktop_browser_running: bool
    is_docker_running: bool


def scan_processes(browser_profile: Path) -> LocalProcesses:
    """Scan the process table once.

    Args:
        browser_profile: tools/browser's profile folder.
    """
    profile = str(browser_profile).lower()
    browser_exes = EDGE_EXES if sys.platform == "win32" else LINUX_BROWSER_EXES
    is_browser = is_docker = False
    for process in psutil.process_iter(["name"]):
        name = (process.info.get("name") or "").lower()
        if name in DOCKER_EXES:
            is_docker = True
        elif name in browser_exes and not is_browser:
            is_browser = _names_profile(process, profile)
    return LocalProcesses(is_browser, is_docker)


def _names_profile(process: psutil.Process, profile: str) -> bool:
    # Only browser processes get their command line read: that's the slow part of a scan.
    try:
        return any(profile in part.lower() for part in process.cmdline())
    except (psutil.AccessDenied, psutil.NoSuchProcess, psutil.ZombieProcess):
        return False
