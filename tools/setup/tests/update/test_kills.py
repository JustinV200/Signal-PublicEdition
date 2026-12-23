"""`setup update` killed at random steps, or its git killed: nothing of the owner's is lost, what
it says is true, and a later run finishes with the services started."""

import json
import os
import random
import re
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

from .conftest import World, commit, git

DRIVER = Path(__file__).with_name("kill_driver.py")
UNITS = ("signal.target", "signal-sessions.service")
FILES = 150  # enough that a kill can hit git while it writes them
LAST_STEP = 30  # about as many commands as an update runs
MAX_DELAY_MS = 25
LATER_RUNS = 5
SEEDS = 3 if os.name == "nt" else 8  # starting git is slow on Windows
# On Windows git.exe is a wrapper: killing it leaves the real git going.
VICTIMS = ("update",) if os.name == "nt" else ("update", "git", "checkout")


class Killed:
    """The owner's checkout with work in every state, and runs of the update on it."""

    def __init__(self, world: World, tmp_path: Path) -> None:
        self.root, self.units = world.root, tmp_path / "units.json"
        self.units.write_text(json.dumps(dict.fromkeys(UNITS, "active")))
        for folder, text in ((world.upstream, "old\n"), (world.upstream, "new\n" * 2000)):
            for number in range(FILES):
                (folder / f"file{number}.txt").write_text(text)
            commit(folder, "last.txt", text)
            if text == "old\n":
                git(self.root, "pull", "-q")
        self.new = {f"file{number}.txt": "new\n" * 2000 for number in range(FILES)}
        commit(self.root, "life/log.md", "committed\n")
        (self.root / "life/log.md").write_text("an edit\n")
        (self.root / "life/staged.md").write_text("staged\n")
        git(self.root, "add", "life/staged.md")
        (self.root / "life/loose.md").write_text("loose\n")

    def files(self) -> dict[str, str]:
        return {path: (self.root / path).read_text() for path in self.new if self.exists(path)}

    def exists(self, path: str) -> bool:
        return (self.root / path).exists()

    def run(self, step: int = -1, victim: str = "", delay_ms: int = 0) -> tuple[int, str]:
        """One run, checked: the exit code and what it said."""
        before = self.files()
        argv = (sys.executable, DRIVER, self.root, self.units, step, victim, delay_ms)
        done = subprocess.run([str(arg) for arg in argv], capture_output=True, text=True)
        said = done.stdout
        assert "Traceback" not in done.stderr, done.stderr
        assert git(self.root, "show", "HEAD:life/log.md") == "committed\n"
        assert git(self.root, "show", ":life/staged.md") == "staged\n"
        assert (self.root / "life/log.md").read_text() == "an edit\n"
        assert (self.root / "life/loose.md").read_text() == "loose\n"
        if "Nothing was changed" in said:
            assert self.files() == before
        if "Signal is up to date" in said:
            assert self.files() == self.new
        if done.returncode != 9:  # it wasn't the one killed
            assert set(json.loads(self.units.read_text()).values()) == {"active"}
        return done.returncode, said

    def follow(self, said: str) -> None:
        """Do what it says to do."""
        for locks in re.findall(r"^In the way: (.*?)\. Another git", said, re.MULTILINE):
            for lock in locks.split(", "):
                Path(lock).unlink()
        for line in re.findall(r"^  (git -C .*|rm -- .*)$", said, re.MULTILINE):
            subprocess.run(shlex.split(line), cwd=self.root.parent, check=True)
        if os.name == "nt":  # no /proc there to see that the lock's process has gone
            (self.root / ".git/signal-main-checkout.lock").unlink(missing_ok=True)


@pytest.mark.parametrize("seed", range(SEEDS))
def test_no_kill_loses_work_or_leaves_signal_off(world: World, tmp_path: Path, seed: int) -> None:
    pick = random.Random(seed)
    killed = Killed(world, tmp_path)
    for _ in range(2):
        kill = pick.randint(1, LAST_STEP), pick.choice(VICTIMS), pick.randint(0, MAX_DELAY_MS)
        print(f"seed {seed}: kill {kill}")  # shown when it fails
        killed.follow(killed.run(*kill)[1])
    for _ in range(LATER_RUNS):
        code, said = killed.run()
        if code == 0:
            break
        killed.follow(said)
    assert code == 0 and "Signal is up to date" in said, said
