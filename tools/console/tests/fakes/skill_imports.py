"""Fakes for the skill import tests: a temp repo, home and quarantine, a fake command
list, a fake git and a fake Allow/Deny dialog. Nothing touches the real ~/.claude or the repo."""

import subprocess
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from signal_console.agents import DaemonError
from signal_console.skills.imports import ImportContext
from signal_console.skills.imports import pending as pending_module
from signal_console.skills.imports.commands import CommandNames
from signal_console.skills.imports.pending import PendingStore

# What the fake agent reports: d01's session commands, with clear's aliases, and a skill
# the CLI bundles (no catalog row). Installed skills are added per call, as the CLI does.
SESSION_COMMANDS = {"clear", "reset", "new", "compact", "model", "stop", "help", "context", "cost"}
COMMANDS = SESSION_COMMANDS | {"code-review"}


@dataclass
class ImportEnv:
    """The context under test and what its fakes saw.

    `commands` is the command list the fake daemon returns, or a DaemonError it raises;
    `allow` is the dialog's answer; `dialogs` records each (title, message) shown.
    """

    tmp: Path
    commands: set[str] | DaemonError = field(default_factory=lambda: set(COMMANDS))
    allow: bool = True
    dialogs: list[tuple[str, str]] = field(default_factory=list)
    git_calls: list[tuple[list[str], dict[str, str]]] = field(default_factory=list)
    git_reply: dict[str, object] = field(default_factory=dict)

    @property
    def repo(self) -> Path:
        return self.tmp / "repo"

    @property
    def home(self) -> Path:
        return self.tmp / "home"

    @property
    def user_skills(self) -> Path:
        return self.home / ".claude" / "skills"

    def context(self, home: Path | None = None) -> ImportContext:
        return ImportContext(
            pending=PendingStore(self.tmp / "pending"),
            repo_root=self.repo,
            home=home or self.home,
            commands=self._commands,
            confirm=self._confirm,
            run_git=self._run_git,
        )

    async def _commands(self) -> CommandNames:
        """The command list plus every installed skill's name: the CLI lists loaded skills too."""
        if isinstance(self.commands, DaemonError):
            raise self.commands
        skill_folders = (self.user_skills, self.repo / ".claude" / "skills")
        installed = {
            p.name for folder in skill_folders if folder.is_dir() for p in folder.iterdir()
        }
        every = self.commands | installed
        return CommandNames(frozenset(every), frozenset(every & SESSION_COMMANDS))

    async def _confirm(self, title: str, message: str) -> bool:
        self.dialogs.append((title, message))
        return self.allow

    def _run_git(self, argv: list[str], env: dict[str, str]) -> subprocess.CompletedProcess[str]:
        """Clone: writes a skill into the destination, or fails with `git_reply["error"]` as its
        stderr. ls-files: answers `git_reply["ls"]`."""
        self.git_calls.append((argv, env))
        if "clone" in argv:
            if "error" in self.git_reply:
                return subprocess.CompletedProcess(argv, 128, "", str(self.git_reply["error"]))
            write_skill(Path(argv[-1]), "from-git")
            (Path(argv[-1]) / ".git").mkdir()
            return subprocess.CompletedProcess(argv, 0, "", "")
        return subprocess.CompletedProcess(argv, 0, str(self.git_reply.get("ls", "")), "")


def write_skill(folder: Path, name: str, **files: str | bytes) -> Path:
    """A skill folder with a SKILL.md naming `name`, plus any extra files (path=content)."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "SKILL.md").write_text(f"---\nname: {name}\ndescription: demo\n---\nDo it.\n")
    for relative, content in files.items():
        target = folder / relative.replace("__", "/")
        target.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            target.write_bytes(content)
        else:
            target.write_text(content)
    return folder


def during_read(monkeypatch: pytest.MonkeyPatch, action: Callable) -> list[threading.Thread]:
    """Run `action` in another thread while the quarantine's next read of files is under way."""
    return during(monkeypatch, "read_tree", action)


def during(monkeypatch: pytest.MonkeyPatch, step: str, action: Callable) -> list[threading.Thread]:
    """On the next call of pending.py's `step`, start `action`, give it 0.05 s, then go on.

    Returns the list the thread is added to, to join once the caller's own step is done. A
    lock held over `step` leaves the action waiting; without one it finishes first.
    """
    real = getattr(pending_module, step)
    started: list[threading.Thread] = []

    def hooked(*args, **kwargs):
        if not started:
            started.append(threading.Thread(target=action))
            started[0].start()
            started[0].join(0.05)
        return real(*args, **kwargs)

    monkeypatch.setattr(pending_module, step, hooked)
    return started
