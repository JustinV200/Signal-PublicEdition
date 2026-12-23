"""Whatever the person does, a mass delete doesn't reach the room without a yes.

The check reads only the disk and what the room was told, never the brake's state: at the scan
that posts a delete, the files gone and unposted must be fewer than 20, or fewer than half of the
files that were in the room when the deleting began and still are. Real thresholds, a real
FileSync, a simulated clock.
`SIGNAL_ROOMS_RANDOM_SEEDS=900` runs more histories.
"""

import os
import random
import shutil

from fakes.brake_room import Room
from fakes.transfer_env import sha_of

from signal_rooms import owner_only
from signal_rooms.files import FILE_VERSION, parse_version, tombstone_fields, version_fields
from signal_rooms.files.brake import HeldError

SEEDS = int(os.environ.get("SIGNAL_ROOMS_RANDOM_SEEDS", "2"))
IN_DIR = OUTSIDE = 25  # enough for 20 and half to differ
STEPS = 10
MASS = 20
ACTIONS = ("bulk", "slow", "replace", "take", "return", "return", "yes", "yes", "yes")
ACTIONS += ("wait", "wait", "wait", "restart", "arrive", "arrive")
ACTIONS += ("others", "others", "trickle", "trickle")
# (seed, history) of failures, run every time: others deleted first, and a trickle then a wipe.
KEPT = ((1, ("others", "wipe", "wait")), (1, ("trickle",)))


class World:
    """One member's folder, what the person did to it, and what the room was told."""

    def __init__(self, tmp_path, seed: int) -> None:
        self.rng = random.Random(seed)
        tmp_path.mkdir()
        self.room = Room(tmp_path, IN_DIR)
        for n in range(OUTSIDE):
            self.room.write(f"top{n:02}.txt")
        self.room.sync.tick(self.room.content)
        self.tracked = self.on_disk()  # recorded: there, or gone and not yet posted
        # In the room when the deleting began, and still there.
        self.originals: set[str] | None = None
        self.deleted_by_others: set[str] = set()
        self.texts = {name: name for name in self.tracked}
        self.old_lists = []
        self.serial = 0
        self.posts = self.holds = self.said_yes = 0

    def on_disk(self) -> set[str]:
        folder = self.room.folder
        return {
            path.relative_to(folder).as_posix()
            for path in folder.rglob("*")
            if path.is_file() and not path.name.startswith(".signal-")
        }

    def write(self, name: str, text: str | None = None) -> None:
        """A file the person makes; refused when something else has a folder's name."""
        path = self.room.folder / name
        if path.is_dir() or (path.parent.exists() and not path.parent.is_dir()):
            return
        path.parent.mkdir(exist_ok=True)
        self.serial += 1
        self.deleted_by_others.discard(name)  # written again, so we share it again
        self.texts[name] = text or f"text {self.serial}"
        self.room.write(name, self.texts[name])

    def tick(self, wait: float) -> None:
        room = self.room
        posted = set(room.tick(wait))
        now = self.on_disk()
        gone = self.tracked - now
        if gone and self.originals is None:
            self.originals = self.tracked - self.deleted_by_others
        forgotten = gone & self.deleted_by_others  # gone here, and nothing left to tell the room
        if posted:
            assert posted <= gone - forgotten, posted - gone
            lost = gone & self.originals
            assert len(lost) < MASS or 2 * len(lost) < len(self.originals), (
                f"{len(lost)} of {len(self.originals)} gone, {len(posted)} posted with no yes"
            )
            self.posts += len(posted)
            self.originals -= posted
        gone -= forgotten
        blocked = {
            name
            for name in now - self.tracked
            if any(g.startswith(f"{name}/") or name.startswith(f"{g}/") for g in gone)
        }
        self.tracked = (now - blocked) | (gone - posted)
        if not gone - posted:
            self.originals = None
        if held := room.sync.brake.held:
            self.holds += 1
            self.old_lists.append(held)

    def step(self, action: str) -> None:
        getattr(self, f"do_{action}")()
        if self.rng.random() < 0.7:
            self.tick(self.rng.choice((0, 2, 5, 11, 30)))

    def pick(self, names: set[str]) -> list[str]:
        """Some of `names`: often all or most of them, sometimes a few."""
        ordered = sorted(names)
        size = self.rng.choice((len(ordered), len(ordered) // 2 + 1, 25, 19, 3, 1))
        return self.rng.sample(ordered, min(size, len(ordered)))

    def do_bulk(self) -> None:
        self.room.delete(self.pick(self.on_disk()))

    def do_slow(self) -> None:
        """Delete over up to three minutes, with other things happening meanwhile."""
        names = self.pick(self.on_disk())
        longest = min(2.5, 180 / max(len(names), 1))
        for name in names:
            if (self.room.folder / name).is_file():
                self.room.delete([name])
            self.tick(self.rng.uniform(0.2, longest))
            if self.rng.random() < 0.06:
                getattr(self, f"do_{self.rng.choice(('restart', 'arrive', 'return', 'yes'))}")()

    def do_wipe(self) -> None:
        self.room.delete(sorted(self.on_disk()))

    def do_replace(self) -> None:
        old = self.on_disk()
        self.room.delete(old)
        for _ in range(len(old) + self.rng.choice((0, 1, 20))):
            self.serial += 1
            self.write(f"{self.rng.choice(('', 'dir/'))}new{self.serial}.txt")

    def do_take(self) -> None:
        """A file takes the folder's name, or gives it back."""
        folder = self.room.folder / "dir"
        if folder.is_dir():
            shutil.rmtree(folder)
            self.write("dir")
        else:
            folder.unlink(missing_ok=True)
            self.write("dir/again.txt")

    def do_return(self) -> None:
        for name in self.pick(self.tracked - self.on_disk()):
            self.write(name, self.texts[name])

    def do_yes(self) -> None:
        current = self.room.sync.brake.held
        if not self.old_lists and not current.items:
            return
        old = not current.items or (self.old_lists and self.rng.random() < 0.3)
        shown = self.rng.choice(self.old_lists) if old else current
        before = self.room.posted()
        try:
            self.room.yes(shown)
        except HeldError:
            assert self.room.posted() == before
            return
        posted = set(self.room.posted())
        for name in before:
            posted.discard(name)
        assert posted <= {item.path for item in shown.items} - self.on_disk()
        self.said_yes += 1
        self.tracked -= posted
        if self.originals is not None:
            self.originals -= posted
        if not self.tracked - self.on_disk():
            self.originals = None

    def do_others(self) -> None:
        """Another member deletes files. Our copies stay: nothing removes them yet."""
        room = self.room
        current = room.sync.manifest(room.content)
        live = {n for n in self.tracked if n.casefold() in current} - self.deleted_by_others
        for name in self.pick(live):
            fields = tombstone_fields(name, [current[name.casefold()].current.item])
            room.content.post(room.sync.room_id, FILE_VERSION, fields)
            self.deleted_by_others.add(name)
            if self.originals is not None:
                self.originals.discard(name)

    def do_trickle(self) -> None:
        """Delete one file at a time, slowly enough to go out, then all the rest at once."""
        names = sorted(self.on_disk())
        for name in self.rng.sample(names, max(len(names) - self.rng.randint(8, 24), 0)):
            if (self.room.folder / name).is_file():
                self.room.delete([name])
            self.tick(5)
        self.room.delete(sorted(self.on_disk()))
        self.tick(2)
        self.tick(11)

    def do_wait(self) -> None:
        self.tick(self.rng.choice((5, 11, 30, 70)))

    def do_restart(self) -> None:
        self.room.restart()

    def do_arrive(self) -> None:
        """Files another member shared, placed in our folder."""
        room = self.room
        for _ in range(self.rng.choice((1, 5, 25))):
            self.serial += 1
            name, data = f"theirs{self.serial}.txt", f"theirs {self.serial}".encode()
            fields = version_fields(name, (sha_of(data), len(data), False), [])
            record = room.content.post(room.sync.room_id, FILE_VERSION, fields)
            (room.folder / name).write_bytes(data)
            with room.sync.lock:
                st = (room.folder / name).stat()
                room.sync.record_placed(parse_version(record, fields), st)
            self.tracked.add(name)
            self.texts[name] = data.decode()


def test_no_mass_delete_without_a_yes(tmp_path, monkeypatch):
    monkeypatch.setattr(owner_only, "restrict_to_owner", lambda path: None)  # icacls is slow
    posts = holds = said_yes = 0
    for run, (seed, kept) in enumerate([*((n, None) for n in range(SEEDS)), *KEPT]):
        world = World(tmp_path / str(run), seed)
        history = kept or [world.rng.choice(ACTIONS) for _ in range(STEPS)] + ["wait", "wait"]
        for index, action in enumerate(history):
            try:
                world.step(action)
            except AssertionError as error:
                raise AssertionError(f"seed {seed}: {history[: index + 1]}: {error}") from error
        posts, holds = posts + world.posts, holds + world.holds
        said_yes += world.said_yes
    # Not vacuous: deletes went out on their own, lists were held, and some were answered.
    assert posts > SEEDS and holds > SEEDS and said_yes > SEEDS / 5, (posts, holds, said_yes)
