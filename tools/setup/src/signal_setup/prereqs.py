"""Checks for the programs Signal's tools need (uv, Edge, Node, Docker, Claude Code).

Each check only looks; nothing is installed. A failed check comes with a hint saying
where to get the program (on Windows, the command that installs it when there's one),
which setup shows before the tool's steps run.
"""

import os
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from signal_setup import platforms
from signal_setup.cli.browser import LINUX_BROWSERS

# Where Edge installs on Windows (the browser tool drives the installed Edge, not Playwright's).
EDGE_PATHS = (
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
)
# Where Linux packages put docker's CLI plugins (the owner's ~/.docker is checked too).
BUILDX_DIRS = (
    "/usr/lib/docker/cli-plugins",
    "/usr/libexec/docker/cli-plugins",
    "/usr/local/lib/docker/cli-plugins",
)


@dataclass(frozen=True)
class Prereq:
    """A program a tool needs: how to find it, where to get it, and (if there's one) the
    Windows command that installs it ("" when there isn't). `linux_name` is what to call
    it on Linux, where another program counts too ("" when the name is the same)."""

    name: str
    is_present: Callable[[], bool]
    hint: str
    install: str = ""
    linux_name: str = ""

    def shown_name(self) -> str:
        """The name to print on this OS."""
        if self.linux_name and platforms.current() == platforms.LINUX:
            return self.linux_name
        return self.name

    def how_to_get(self) -> str:
        """What to do when it's missing: the install command on Windows, else where to get it.

        The one wording for every list of missing programs (the window's checks and the
        terminal setup's list).
        """
        if self.install and platforms.current() == platforms.WINDOWS:
            return f"install it with: {self.install}, then open a new terminal"
        return f"get it from {self.hint}"


def _on_path(*names: str) -> Callable[[], bool]:
    """A check that passes when any of `names` is on PATH."""
    return lambda: any(shutil.which(n) for n in names)


def _on_linux_path(name: str) -> Callable[[], bool]:
    """A check for a program only Linux needs: it passes on any other OS."""
    return lambda: platforms.current() != platforms.LINUX or bool(shutil.which(name))


def _has_edge() -> bool:
    """True if Edge is installed; outside Windows any Chromium-family browser counts."""
    if platforms.current() != platforms.WINDOWS:
        return any(shutil.which(name) for name in LINUX_BROWSERS)
    return any(Path(p).exists() for p in EDGE_PATHS) or bool(
        shutil.which("microsoft-edge") or shutil.which("msedge")
    )


def _has_docker() -> bool:
    """True if docker is on PATH; on Linux it also needs the buildx plugin, since the
    legacy builder can't build the browser tool's Dockerfile."""
    if not shutil.which("docker"):
        return False
    if platforms.current() != platforms.LINUX:
        return True
    folders = (*BUILDX_DIRS, str(Path.home() / ".docker" / "cli-plugins"))
    return any(Path(folder, "docker-buildx").is_file() for folder in folders)


def _has_claude() -> bool:
    """True if the Claude Code CLI is on PATH or in npm's global folder."""
    appdata = os.environ.get("APPDATA", "")
    return bool(shutil.which("claude")) or Path(appdata, "npm", "claude.cmd").exists()


PREREQS: dict[str, Prereq] = {
    "uv": Prereq("uv", _on_path("uv"), "https://docs.astral.sh/uv/ (it brings Python 3.12)"),
    # KeyForge on Linux: gcc builds pynput's evdev during install, wtype types.
    "gcc": Prereq("gcc", _on_linux_path("gcc"), "pacman: sudo pacman -S --needed gcc"),
    "wtype": Prereq("wtype", _on_linux_path("wtype"), "pacman: sudo pacman -S --needed wtype"),
    # The vault on Linux keeps its key in the keyring for one login. Neither is required.
    "secret-tool": Prereq(
        "libsecret (without it the vault asks for its passphrase every time)",
        _on_linux_path("secret-tool"),
        "pacman: sudo pacman -S --needed libsecret",
    ),
    "gnome-keyring": Prereq(
        "gnome-keyring (without it the vault asks for its passphrase every time)",
        _on_linux_path("gnome-keyring-daemon"),
        "pacman: sudo pacman -S --needed gnome-keyring",
    ),
    # The setup window needs these two; winget ships with Windows 11.
    "edge": Prereq(
        "Microsoft Edge",
        _has_edge,
        "https://www.microsoft.com/edge (on Linux, Chromium works too)",
        "winget install Microsoft.Edge",
        "Chromium browser",
    ),
    "node": Prereq(
        "Node.js (npm)",
        _on_path("npm"),
        "https://nodejs.org (LTS)",
        "winget install OpenJS.NodeJS.LTS",
    ),
    "docker": Prereq(
        "Docker Desktop",
        _has_docker,
        "https://www.docker.com/products/docker-desktop/ "
        "(Arch: sudo pacman -S --needed docker docker-buildx)",
    ),
    "claude": Prereq(
        "Claude Code CLI", _has_claude, "https://docs.anthropic.com/en/docs/claude-code"
    ),
}


def missing(names: tuple[str, ...] | list[str]) -> list[Prereq]:
    """The prerequisites in `names` that aren't installed. Raises KeyError on an unknown name."""
    return [PREREQS[n] for n in dict.fromkeys(names) if not PREREQS[n].is_present()]
