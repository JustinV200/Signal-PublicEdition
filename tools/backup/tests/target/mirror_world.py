"""A PC and a misbehaving target in memory; the target checks every removal against the rules."""

import random
from datetime import UTC, datetime, timedelta

from target.memory_repo import CONFIG, MemPath, Repo, intact, restorable

from signal_backup.errors import BackupError, TargetError
from signal_backup.target import RemoteFile, delete_extras, mirror_up, read_back


class Crash(BaseException):
    """The process died. Not an Exception, so nothing in the code under test catches it."""


class Target:
    """An in-memory target that misbehaves, and checks every removal against the rules."""

    label = "memory"

    def __init__(self, rng: random.Random, world) -> None:
        self.rng = rng
        self.world = world
        self.files: dict = {}
        self.flipped: dict = {}  # key: what the file held before the target changed it
        self.served: dict = {}  # key: what the last download of it gave
        self.overwrites = False
        self.odds = 0.0
        self.crash_at = 0
        self.ops = 0

    def _fault(self, *kinds: str) -> str:
        """Count an operation and pick what goes wrong with it."""
        self.ops += 1
        if self.ops == self.crash_at:
            raise Crash
        if self.rng.random() >= self.odds:
            return ""
        fault = self.rng.choice(["crash", "flip", *kinds])
        if fault == "crash":
            raise Crash
        if fault in ("flip", "rot"):
            # "rot" hits a file that was read before, which a single read-back would trust.
            self.damage(self.served if fault == "rot" else self.files)
        return fault

    def damage(self, keys) -> None:
        """Change one of these files where it lies."""
        others = [key for key in keys if key in self.files and key not in self.flipped]
        if others:
            key = self.rng.choice(others)
            self.flipped[key] = self.files[key]
            self.files[key] = b"?" + self.files[key][1:]

    def list(self, kind):
        self._fault()
        return {n: RemoteFile(n, len(d)) for (k, n), d in self.files.items() if k == kind}

    def upload(self, files):
        fault = self._fault("drop", "cut", "refuse", "land")
        if fault == "refuse":
            raise TargetError("refused")
        for index, file in enumerate(files):
            key = file.kind, file.name
            if (key in self.files and not self.overwrites) or (fault == "drop" and index == 0):
                continue
            data = file.path.read_bytes()
            if fault == "cut" and index == 0:
                data = data[: len(data) // 2]
            if key in self.files and self.files[key] != data:
                self._check_removal(key)  # replacing a file removes it
                if self.flipped.get(key) is not None:
                    self.world.claim = None
            self.files[key] = data
            self.flipped.pop(key, None)
            self._fault()
        if fault == "land":
            raise TargetError("it says no")

    def download(self, kind, names, into):
        fault = self._fault("rot", "short", "garble")
        into.mkdir(parents=True, exist_ok=True)
        for name in names:
            if (kind, name) not in self.files:
                raise TargetError("not there")
            self.served[kind, name] = self.files[kind, name]
            data = self.files[kind, name]
            if fault == "short":
                data = data[: len(data) // 2]
            elif fault == "garble":
                data = f"{self.rng.random()}".encode() + data[8:]
            (into / name).write_bytes(data)

    def remove(self, kind, names):
        self._fault()
        for name in names:
            self._check_removal((kind, name))
            del self.files[kind, name]
            if self.flipped.pop((kind, name), None) is not None:
                self.world.claim = None  # damage caught: the claim is void till the next pass
            self._fault()

    def _check_removal(self, key) -> None:
        kind, name = key
        if key == CONFIG:
            # Only a damaged one of our own goes, and only for a local one restic opens.
            assert self.files[key] != self.world.local.files[key], "a good config was removed"
            assert not self.world.foreign(), "(e) another repo's config removed"
            self.world.opens_repo()
        local = self.world.local.files.get(key)
        have_it = local is not None and intact(key, local)
        good = intact(key, self.files[key])
        if kind == "snapshots":
            assert name in self.world.forgotten or (not good and have_it), "(b) snapshot removed"
        if key != CONFIG:
            assert not (good and local is not None), "a good file we still have was removed"
        if good and not have_it:
            # A change nobody has read back yet can't be known, as in check_claim.
            view = {**self.files, **self.flipped}
            rest = {k: v for k, v in view.items() if k != key}
            broken = restorable(view) - restorable(rest) - {name}
            assert not broken, "(a) a needed file was removed"


class World:
    """One PC, its forgotten list and its target."""

    def __init__(self, seed: int) -> None:
        self.rng = random.Random(seed)
        self.tmp = MemPath({})
        self.local = self.ours = Repo(self.rng, "ours")
        self.other = Repo(self.rng, "other")
        self.other.add_snapshot()
        self.target = Target(self.rng, self)
        self.forgotten: set[str] = set()
        self.seen: dict = {}
        self.report = None
        self.claim: tuple[int, str] | None = None  # newest snapshot a passed mirror covered
        self.now = datetime(2026, 1, 1, tzinfo=UTC)
        self.passed = self.deleted = 0

    def opens_repo(self) -> None:
        """What restic would do: a changed `config` doesn't open."""
        if self.local.files[CONFIG] != self.local.config:
            raise BackupError("the repo doesn't open")

    def foreign(self) -> bool:
        """Whether the target's files are another repo's: its keys file says whose it is."""
        keys = {**self.target.files, **self.target.flipped}
        return any(key[0] == "keys" and key not in self.local.files for key in keys)

    def nightly(self) -> None:
        """What a run does: mirror, forget what was sent, read back. A raise is a bad night."""
        self.mirror()
        self.seen = {n: w for n, w in self.seen.items() if n not in self.report.sent}
        self.read()

    def opens_target(self) -> bool:
        """Whether real restic could open the target: config, a key, every index and snapshot."""
        there = self.target.files
        needed = [k for k in self.local.files if k[0] in ("index", "snapshots")]
        keys = [k for k in self.local.files if k[0] == "keys"]
        return (
            there.get(CONFIG) == self.local.config
            and any(k in there and intact(k, there[k]) for k in keys)
            and all(k in there and intact(k, there[k]) for k in needed)
        )

    def mirror(self) -> None:
        self.report = None
        self.report = mirror_up(self.local, self.target, self.tmp, self.opens_repo)
        self.passed += 1
        for key, data in self.local.files.items():
            assert len(self.target.files.get(key, b"")) == len(data), "(d) missing after a pass"
        view = {**self.target.files, **self.target.flipped}
        assert view[CONFIG] == self.local.config, "passed with a wrong config"
        newest = max(((s, n) for n, (s, _) in self.local.snapshots.items()), default=None)
        if newest and ("snapshots", newest[1]) in self.local.files:
            self.claim = max(newest, self.claim or newest)

    def delete(self) -> None:
        if self.report:
            self.deleted += delete_extras(self.local, self.target, self.report, self.forgotten)

    def read(self) -> None:
        self.now += timedelta(days=1)
        budget = self.rng.randrange(400)
        self.seen = read_back(self.local, self.target, self.seen, budget, self.tmp, self.now)
        for key, data in self.target.served.items():
            if self.seen.get(key[1]) == self.now.isoformat():
                assert intact(key, data), "read back a changed file and said nothing"

    def flip_local(self) -> None:
        key = self.rng.choice(list(self.local.files))
        self.local.files[key] = b"!" + self.local.files[key][1:]

    def lose_snapshot(self) -> None:
        names = [k for k in self.local.files if k[0] == "snapshots"]
        if names:
            key = self.rng.choice(names)
            del self.local.files[key]
            del self.local.snapshots[key[1]]

    def step(self) -> None:
        actions = {
            self.local.add_snapshot: 5,
            lambda: self.local.retention(self.forgotten): 3,
            self.mirror: 8,
            self.delete: 5,
            self.read: 3,
            lambda: setattr(self, "report", None): 1,
            self.flip_local: 0.4,
            self.lose_snapshot: 0.4,
            lambda: setattr(self, "local", self.other if self.local is self.ours else self.ours): 1,
        }
        action = self.rng.choices(list(actions), list(actions.values()))[0]
        before = dict(self.target.files)
        foreign = self.foreign()
        try:
            action()
        except Crash:
            self.report = None
        except BackupError:
            pass
        if foreign:
            # The target's own flips aren't the backup's doing.
            flips = self.target.flipped
            assert {**self.target.files, **flips} == {**before, **flips}, "(e) another repo's files"
        self.check_claim()

    def check_claim(self) -> None:
        if self.claim:
            view = {**self.target.files, **self.target.flipped}
            assert self.claim[1] in restorable(view), "(c) the covered snapshot is incomplete"
