"""Randomized: at most one PC applies to jobs, through moves, cancels, crashes and copies.

Two PCs are temp folders, each Windows or Linux. A Linux PC's checks are the runner's own
(`runner._refusals`), a Windows PC's are `may_run` as run-context uses it, and claims go through
`take`. A fake move tool follows the contract in the jobhunt plan. Git and the machine id are
fakes. Each seed replays exactly; a failure prints it.
"""

import json
import random
import shutil

import pytest

from jobhunt_tool import paths
from jobhunt_tool.errors import Refused
from jobhunt_tool.one_pc import claim, may_run, take
from jobhunt_tool.run import past_list, runner

SEEDS = 300
STEPS = 60
HEADER = "date,company,title,location,url,ats,status,notes\n"
MOVE_STEPS = ("away", "wait", "let_go", "copying", "placed", "done")


def csv_text(rows):
    lines = [f"2026-12-01,C{i},T,,https://x.example/{i},,applied,\n" for i in sorted(rows)]
    return HEADER + "".join(lines)


class Pc:
    def __init__(self, root, name, platform):
        self.name, self.platform, self.root = name, platform, root / name
        self.state = self.root / "tools" / "jobhunt" / ".state"
        self.fleet = self.root / "tools" / "fleet" / ".state"
        self.list_path = self.root / past_list.LIST_REL
        for folder in (self.state, self.fleet, self.list_path.parent):
            folder.mkdir(parents=True)
        self.phase = "idle"  # idle, locked, checked, running
        self.installed = platform == "linux"  # a Windows PC gets the task when a move arrives
        self.has_let_go = False
        self.write_list(set())

    def rows(self):
        text = self.list_path.read_text("utf-8")
        return {int(line.split("/")[-1].split(",")[0]) for line in text.splitlines()[1:] if line}

    def write_list(self, rows):
        self.list_path.write_text(csv_text(rows), encoding="utf-8")

    def claim_file(self):
        path = self.state / "runner.json"
        return json.loads(path.read_text("utf-8")) if path.exists() else None

    def holds_permission(self):
        """Would this PC apply once no move is in the way? What an honest owner looks at."""
        if not self.installed:
            return False
        data = self.claim_file()
        if data is None:
            return self.platform == "win32"
        return self.platform == "linux" and data.get("machine") == self.name


class World:
    def __init__(self, root, seed, monkeypatch, platforms=None):
        self.random = random.Random(seed)
        drawn = [self.random.choice(["win32", "linux"]) for _ in range(2)]
        platforms = platforms or drawn
        self.pcs = [Pc(root, name, plat) for name, plat in zip("ab", platforms, strict=True)]
        home = self.pcs[0]
        home.installed = True
        # Three applications already made, the last one never pushed.
        home.write_list({1, 2, 3})
        self.github = {1, 2}
        self.next_row = 3
        self.move = None  # (src, dst, index of the next move step)
        self.current = home
        self.log = []
        monkeypatch.setattr(claim, "machine_id", lambda: self.current.name)
        monkeypatch.setattr(runner, "may_run", lambda r, s: may_run(r, s, "linux"))
        monkeypatch.setattr(runner, "readable_vault", lambda _folders: None)
        monkeypatch.setattr(
            runner,
            "past_list_words",
            lambda repo: past_list.past_list_words(repo, self.git, lambda _s: None),
        )
        self.monkeypatch = monkeypatch
        if home.platform == "linux":
            self.take_on(home, True)

    def git(self, argv, _timeout):
        if argv[-1].endswith(past_list.OWNER_REL):
            return 0, "", ""  # GitHub has no owner-applied.csv here
        if "ls-tree" in argv:
            return 0, "blob\n", ""
        if "show" in argv:
            return 0, csv_text(self.github), ""
        return 0, "", ""

    def take_on(self, pc, flag):
        """`runner take`: the owner types the sentence only when it's true."""
        other = self.pcs[1 - self.pcs.index(pc)]
        true = not other.holds_permission()

        def ask(_prompt):
            return claim.SENTENCE if true else "yes"

        self.current = pc
        try:
            take(pc.root, pc.state, flag, ask, pc.platform)
        except Refused:
            return
        pc.has_let_go = False
        pc.installed = True

    # Runs -----------------------------------------------------------------------------

    def lock(self, pc):
        if pc.installed and pc.phase == "idle":
            pc.phase = "locked"

    def check(self, pc):
        if pc.phase != "locked":
            return
        self.current = pc
        if pc.platform == "linux":
            self.monkeypatch.setattr(paths, "REPO_ROOT", pc.root)
            self.monkeypatch.setattr(paths, "STATE_DIR", pc.state)
            words = next(runner._refusals(dry_run=False), None)
        else:
            words = may_run(pc.root, pc.state, "win32")
        if words:
            pc.phase = "idle"
            return
        self.assert_may_start(pc)
        pc.phase = "checked"

    def assert_may_start(self, pc):
        assert not pc.has_let_go, f"rule 2: {pc.name} let go and still starts"
        assert not (pc.fleet / "away.json").exists(), f"rule 3: {pc.name} starts while away"
        if pc.platform != "linux":
            return
        data = pc.claim_file()
        assert data and data["machine"] == pc.name, f"rule 2: {pc.name} starts with no claim"
        needed = set(self.github)
        old = pc.fleet / "old-applications.csv"
        if (pc.fleet / "arrival.json").exists() and old.exists():
            lines = old.read_text("utf-8").splitlines()[1:]
            needed |= {int(line.split("/")[-1].split(",")[0]) for line in lines if line}
        assert needed <= pc.rows(), f"rule 4: {pc.name} starts without {needed - pc.rows()}"

    def go(self, pc):
        if pc.phase == "checked":
            pc.phase = "running"

    def end(self, pc):
        if pc.phase == "running":
            self.add_row(pc, push=self.random.random() < 0.7)
        pc.phase = "idle"

    def crash(self, pc):
        if pc.phase == "running" and self.random.random() < 0.5:
            self.add_row(pc, push=False)
        pc.phase = "idle"

    def add_row(self, pc, push):
        self.next_row += 1
        pc.write_list(pc.rows() | {self.next_row})
        if push:
            self.github |= pc.rows()

    # The move tool ---------------------------------------------------------------------

    def move_start(self, src):
        if not self.move and src.installed and not (src.fleet / "away.json").exists():
            self.move = (src, self.pcs[1 - self.pcs.index(src)], 0)

    def move_step(self, _pc=None):
        if not self.move:
            return
        src, dst, index = self.move
        step = MOVE_STEPS[index]
        if step == "away":
            self.write(src.fleet / "away.json", {"other": dst.name})
        elif step == "wait" and src.phase != "idle":
            return  # `jobhunt status` says going
        elif step == "let_go":
            self.write(src.state / "runner.json", {"v": 1, "machine": None})
            src.has_let_go = True
        elif step == "copying":
            self.write(dst.fleet / "arrival.json", {"phase": "copying"})
        elif step == "placed":
            (dst.state / "runner.json").unlink(missing_ok=True)
            (dst.fleet / "old-applications.csv").write_text(csv_text(src.rows()), "utf-8")
            (dst.fleet / "away.json").unlink(missing_ok=True)
            self.write(dst.fleet / "arrival.json", {"phase": "placed"})
            dst.installed, dst.has_let_go = True, False
            # The list reaches the new PC through git, unless that step failed.
            if self.random.random() < 0.6:
                self.github |= src.rows()
                dst.write_list(dst.rows() | self.github)
        elif step == "done":
            self.write(dst.fleet / "arrival.json", {"phase": "done"})
        self.move = (src, dst, index + 1) if index + 1 < len(MOVE_STEPS) else None

    def move_crash(self, _pc=None):
        if self.move:
            src, dst, index = self.move
            self.move = (src, dst, self.random.randint(0, index))

    def move_cancel(self, _pc=None):
        if self.move:
            (self.move[0].fleet / "away.json").unlink(missing_ok=True)
            self.move = None

    def take_back(self, pc):
        if not self.move:
            (pc.fleet / "away.json").unlink(missing_ok=True)

    def take(self, pc):
        self.take_on(pc, self.random.random() < 0.8)

    # Mishaps ---------------------------------------------------------------------------

    def copy_state(self, pc):
        other = self.pcs[1 - self.pcs.index(pc)]
        if (pc.state / "runner.json").exists():
            shutil.copy(pc.state / "runner.json", other.state / "runner.json")

    def old_list(self, pc):
        rows = sorted(pc.rows())
        pc.write_list(set(rows[: self.random.randint(0, len(rows))]))

    def pull(self, pc):
        pc.write_list(pc.rows() | self.github)

    def push(self, pc):
        self.github |= pc.rows()

    def pushed_elsewhere(self, _pc):
        """GitHub gains a row from somewhere else (the owner's own edit, say)."""
        self.next_row += 1
        self.github.add(self.next_row)

    @staticmethod
    def write(path, data):
        path.write_text(json.dumps(data), encoding="utf-8")


# (step, weight): runs and the move happen often, mishaps now and then.
STEP_WEIGHTS = (
    (World.lock, 14),
    (World.check, 14),
    (World.go, 10),
    (World.end, 7),
    (World.crash, 2),
    (World.move_start, 3),
    (World.move_step, 14),
    (World.move_crash, 2),
    (World.move_cancel, 1),
    (World.take_back, 2),
    (World.take, 6),
    (World.copy_state, 1),
    (World.old_list, 2),
    (World.pull, 3),
    (World.push, 1),
    (World.pushed_elsewhere, 2),
)


def run_seed(root, seed):
    with pytest.MonkeyPatch.context() as monkeypatch:
        world = World(root, seed, monkeypatch)
        steps, weights = zip(*STEP_WEIGHTS, strict=True)
        for _ in range(STEPS):
            step = world.random.choices(steps, weights)[0]
            step(world, world.random.choice(world.pcs))
            world.log.append(step.__name__)
            running = [pc.name for pc in world.pcs if pc.phase in ("checked", "running")]
            assert len(running) <= 1, "rule 1: two PCs have a run going"
    return world


def test_one_pc_rules(tmp_path):
    started = 0
    for seed in range(SEEDS):
        try:
            world = run_seed(tmp_path / str(seed), seed)
        except AssertionError as err:
            raise AssertionError(f"seed {seed}: {err}") from err
        started += world.log.count("go")
        shutil.rmtree(tmp_path / str(seed))
    assert started  # the runs do happen


def test_an_arrived_pc_that_never_took_cannot_claim_with_yes(tmp_path, monkeypatch):
    world = World(tmp_path, 0, monkeypatch, platforms=("linux", "linux"))
    old, new = world.pcs
    world.move_start(old)
    for _ in MOVE_STEPS:
        world.move_step()
    world.take_back(old)
    world.take_on(old, True)
    assert old.holds_permission()

    with pytest.raises(Refused):
        take(new.root, new.state, False, lambda _p: "yes", "linux")

    assert not new.holds_permission()
