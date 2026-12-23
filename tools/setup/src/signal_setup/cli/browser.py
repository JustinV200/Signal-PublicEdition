"""Finds a Chromium browser for the setup window (setup's own copy of the console's discovery).

Setup is standalone, so it can't import the console's `paths.find_browser`; this follows
the same logic: Windows tries absolute install paths (Edge first), Linux looks names up
on PATH. Used only to check a browser exists before the window opens.
"""

import os
import shutil
from collections.abc import Iterable
from pathlib import Path

from signal_setup import platforms

WINDOWS_BROWSER_SUBPATHS = (
    r"Microsoft\Edge\Application\msedge.exe",
    r"Google\Chrome\Application\chrome.exe",
    r"BraveSoftware\Brave-Browser\Application\brave.exe",
)
LINUX_BROWSERS = (
    "microsoft-edge-stable",
    "microsoft-edge",
    "google-chrome-stable",
    "google-chrome",
    "chromium",
    "chromium-browser",
    "brave",
    "brave-browser",
)


def _windows_browsers() -> list[Path]:
    """Install paths of each browser under each Program Files / LocalAppData root."""
    roots = (
        os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"),
        os.environ.get("PROGRAMFILES", r"C:\Program Files"),
        os.environ.get("LOCALAPPDATA", ""),
    )
    return [Path(root) / sub for sub in WINDOWS_BROWSER_SUBPATHS for root in roots if root]


def _first_found(candidates: Iterable[Path | str]) -> Path | None:
    """The first candidate that exists: a Path must be a file, a str is looked up on PATH."""
    for candidate in candidates:
        if isinstance(candidate, Path):
            if candidate.is_file():
                return candidate
        elif found := shutil.which(candidate):
            return Path(found)
    return None


def find_browser() -> Path | None:
    """The best installed Chromium browser for this OS, or None when there isn't one."""
    if platforms.current() == platforms.WINDOWS:
        return _first_found(_windows_browsers())
    return _first_found(LINUX_BROWSERS)
