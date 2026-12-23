"""A checkout with an upstream for `setup update`: real git, with the units, uv and npm faked."""

import subprocess
from pathlib import Path

import pytest

from signal_setup.autostart.scheduler import TaskState
from signal_setup.update import command, plan

DESK = "signal-trading-desk.service"
SESSIONS = "signal-sessions.service"
JOB = plan.JOB_HUNT
JOB_SERVICE = "signal-jobhunt.service"
TARGET = "signal.target"
STOP = f"systemctl --user stop {TARGET} {DESK} {JOB_SERVICE} {JOB} {SESSIONS}"
START = f"systemctl --user start --job-mode=ignore-dependencies {JOB} {SESSIONS} {DESK} {TARGET}"
RELOAD = "systemctl --user daemon-reload"
LISTED = "s-1  working (live)  Signal  $0.10  now\ns-2  idle (live)  Signal  $0.10  now"


def git(folder: Path, *args: str) -> str:
    identity = ("-c", "user.name=T", "-c", "user.email=t@example.com")
    done = subprocess.run(["git", *identity, *args], cwd=folder, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    return done.stdout


def commit(folder: Path, path: str, text: str) -> None:
    (folder / path).parent.mkdir(parents=True, exist_ok=True)
    (folder / path).write_text(text)
    git(folder, "add", "-A")
    git(folder, "commit", "-qm", path)


class World:
    """An upstream repo, the checkout, and fakes that note what was done to Signal."""

    def __init__(self, tmp_path: Path) -> None:
        self.upstream, self.root = tmp_path / "upstream", tmp_path / "signal"
        self.upstream.mkdir()
        git(self.upstream, "init", "-qb", "main")
        commit(self.upstream, "life/notes.md", "one\n")
        commit(self.upstream, "tools/mail/pyproject.toml", "")
        commit(self.upstream, "tools/mail/uv.lock", "old")
        commit(self.upstream, ".gitignore", ".venv\nnode_modules\n.setup\n")
        git(tmp_path, "clone", "-q", str(self.upstream), "signal")
        git(self.root, "config", "user.name", "T")
        git(self.root, "config", "user.email", "t@example.com")
        (self.root / "tools/mail/.venv").mkdir()
        self.units = {name: TaskState(True, True) for name in (DESK, SESSIONS, JOB)}
        # What systemd says of each unit that isn't off.
        self.up = dict.fromkeys((TARGET, DESK, JOB_SERVICE, JOB, SESSIONS), "active")
        self.did: list[str] = []
        self.said: list[str] = []
        self.answer, self.fails, self.is_inside = "y", "", False
        # What a fake `systemctl show` says per unit, a tool's own output per program, and what
        # to do around the real switch.
        self.show: dict[str, str] = {}
        self.tools = {
            "trading-desk": (0, '{"rows": [{"open": 2}, {"open": 1}]}'),
            "jobhunt": (1, ""),
        }
        self.before_switch = self.after_switch = None
        self.stays_up = False  # a unit that is still shutting down after the stop

    def states(self) -> dict[str, TaskState]:
        return self.units

    def run(self, argv, cwd, is_shown):
        if argv[0] == "git":
            is_switch = argv[1:2] == ("checkout",)
            if is_switch and self.before_switch:
                self.before_switch()
            done = command.run_command(argv, cwd, is_shown)
            if is_switch and self.after_switch:
                self.after_switch()
            return done
        line = " ".join(argv)
        if "sessions list" in line:
            return 0, LISTED
        for program, answer in self.tools.items():
            if f"tools/{program} {program}" in line:
                return answer
        if argv[2:3] == ("show",):
            return 0, self.show.get(argv[-1], "SubState=running\nNRestarts=0")
        if argv[2:3] == ("list-units",):
            return 0, "".join(
                f"{name} loaded {state} x  A unit\n" for name, state in self.up.items()
            )
        self.did.append(line)
        if argv[2:3] == ("stop",):
            self.up = {SESSIONS: "deactivating"} if self.stays_up else {}
        if argv[2:3] == ("start",):
            self.up |= dict.fromkeys(argv[4:], "active")
        return (1, "") if self.fails and self.fails in line else (0, "")

    def sync(self, root, name):
        self.did.append(f"sync {name}")
        return 1 if self.fails == "sync" else 0

    def update(self, is_check=False, is_yes=False) -> int:
        deps = command.Deps(self.run, self, lambda _: self.answer, self.said.append, self.sync)
        deps.is_inside, deps.settle_s, deps.steady_s = (lambda: self.is_inside), 0, 0
        deps.stop_wait_s = 0
        return command.run_update(self.root, is_check, is_yes, deps)


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> World:
    monkeypatch.setattr(command.platforms, "current", lambda: "linux")
    return World(tmp_path)


def snapshot(root: Path) -> tuple[str, ...]:
    """Everything of the owner's: the commit, what is staged, every edit, and other files."""
    others = git(root, "ls-files", "--others", "--exclude=.setup", "--exclude=.venv").split()
    return (
        git(root, "rev-parse", "HEAD"),
        git(root, "diff", "--cached"),
        git(root, "diff"),
        git(root, "stash", "list"),
        git(root, "worktree", "list"),
        *(f"{path}: {(root / path).read_text()}" for path in others),
    )
