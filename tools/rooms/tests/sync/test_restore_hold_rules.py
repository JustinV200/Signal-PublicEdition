"""Randomized rule test of the restore hold: three members, a PC that keeps being restored.

After every post by the restored member, no other install may hold a different item of theirs
with the same number. The one excuse is `post anyway`: then a clash may only be with an item no
member it had caught up with held at that moment. Only one member is restored: two restored PCs
can lose the last copy of an item between them, which no catching up can notice.
"""

import json
import random
import shutil
from pathlib import Path

import pytest

from signal_rooms import owner_only
from signal_rooms.content import ItemError

SEEDS = range(100)
STEPS = 24
NAMES = "abc"
AUTHOR = "a"  # the PC that is copied and restored
MARKER = "restore-hold.json"
ACTIONS = {
    "post": 5, "share": 4, "pull": 7, "cut_pull": 2, "lying_pull": 2,
    "offline": 1, "copy": 2, "restore": 3,
    "restart": 1, "post_anyway": 2,
}  # fmt: skip


class World:
    """One cluster, put back to the same start for every seed."""

    def __init__(self, cluster, root: Path) -> None:
        self.cluster, self.root = cluster, root
        cluster.open_doors()
        cluster.settle()
        self.folders = {n: Path(cluster[n].room.folder) for n in NAMES}
        self.links = {n: cluster[n].install.link for n in NAMES}
        self._save_all(root / "start")
        self.start: dict[str, frozenset] = {}  # each install's files as the start puts them

    def _save(self, name: str, into: Path) -> None:
        shutil.rmtree(into, ignore_errors=True)
        shutil.copytree(self.cluster[name].install.state_dir, into / "state")
        shutil.copytree(self.folders[name], into / "folder")

    def _save_all(self, into: Path) -> None:
        for name in NAMES:
            self._save(name, into / name)

    def _load(self, name: str, copy: Path, marked: bool) -> None:
        state = self.cluster[name].install.state_dir
        shutil.rmtree(state)
        shutil.rmtree(self.folders[name])
        state.mkdir()
        if marked:  # backup writes it before any rooms file, and never uses the copy's own
            (state / MARKER).write_text(json.dumps({"v": 1}), encoding="utf-8")
        ignore = shutil.ignore_patterns(MARKER)
        shutil.copytree(copy / "state", state, dirs_exist_ok=True, ignore=ignore)
        shutil.copytree(copy / "folder", self.folders[name])
        self.restart(name)

    def restart(self, name: str) -> None:
        engine = self.cluster[name].engine
        engine.rooms._rooms.clear()
        engine.rooms.reload()

    def _stamp(self, name: str) -> frozenset:
        roots = (self.cluster[name].install.state_dir, self.folders[name])
        files = (path for root in roots for path in root.rglob("*") if path.is_file())
        return frozenset((path, (s := path.stat()).st_size, s.st_mtime_ns) for path in files)

    def reset(self) -> None:
        self.copies = [self.root / "start" / AUTHOR]
        self.offline: set[str] = set()
        self.vouched: set[str] = set()  # our items held by members when we caught up with them
        self.anyway = False
        self.posts = 0
        for name in NAMES:
            self.cluster.network.links[self.links[name].node_id] = self.links[name]
            self.cluster[name].engine.guard._records.clear()
            if self._stamp(name) == self.start.get(name):
                self.restart(name)  # copying an untouched install back is most of the time
            else:
                self._load(name, self.root / "start" / name, marked=False)
                self.start[name] = self._stamp(name)

    def ours(self, name: str) -> list:
        """The restored member's items as `name` holds them."""
        author = self.cluster[AUTHOR].signer.pub
        items = self.cluster[name].room.items.store.index.items()
        return [r for r in items if r.author == author]

    def post(self, name: str, _other: str) -> None:
        self.posts += 1
        try:
            item = self.cluster.post(name, f"{name} {self.posts}")
        except ItemError:
            assert self.cluster[name].room.is_held()
            return
        if name != AUTHOR:
            return
        new = self.cluster[name].room.items.store.get(item)
        for holder in NAMES:
            for old in self.ours(holder):
                if old.body["aseq"] == new.body["aseq"] and old.hash != new.hash:
                    assert self.anyway and old.hash not in self.vouched, f"clash on {holder}"

    def pull(self, name: str, other: str) -> None:
        if name in self.offline or other in self.offline:
            return
        hold = self.cluster[name].engine.rooms.hold
        before = hold.seen(self.cluster.room_id)
        self.cluster[name].engine.pull(self.cluster.room_id, self.cluster[other].signer.node)
        if name != AUTHOR:
            return
        for member in hold.seen(self.cluster.room_id) - before:
            holder = next(n for n in NAMES if self.cluster[n].signer.pub == member)
            self.vouched |= {r.hash for r in self.ours(holder)}

    def share(self, _name: str, other: str) -> None:
        """Our post reaches one member and no other: what a restore must not forget."""
        self.post(AUTHOR, other)
        if other != AUTHOR:
            self.pull(other, AUTHOR)

    def cut_pull(self, name: str, other: str, after: int) -> None:
        link, send = self.links[name], self.links[name].send
        left = [after]

        def cut(*args, **kwargs):
            if left[0] == 0:
                link.network.links.pop(self.links[other].node_id, None)
            left[0] -= 1
            return send(*args, **kwargs)

        link.send = cut
        try:
            self.pull(name, other)
        finally:
            del link.send
            if other not in self.offline:
                link.network.links[self.links[other].node_id] = self.links[other]

    def lying_pull(self, name: str, other: str) -> None:
        """`other` shows its numbers in `heads` and then sends no items."""
        engine = self.cluster[other].engine
        answer = engine.handle_msg

        def hide(item: dict) -> bytes:
            reply = json.loads(answer(item))
            body = reply.get("b", {})
            if "items" in body and "log" not in body:
                body["items"] = []
            return json.dumps(reply).encode()

        engine.handle_msg = hide
        try:
            self.pull(name, other)
        finally:
            del engine.handle_msg

    def toggle_offline(self, name: str, _other: str) -> None:
        link = self.links[name]
        if name in self.offline:
            self.offline.remove(name)
            link.network.links[link.node_id] = link
        else:
            self.offline.add(name)
            del link.network.links[link.node_id]

    def copy(self, step: int) -> None:
        into = self.root / f"copy{step}"
        self._save(AUTHOR, into)
        self.copies.append(into)

    def restore(self, pick: int) -> None:
        # Any copy, also a newer one after an older: that brings back items nobody else holds.
        self._load(AUTHOR, self.copies[pick % len(self.copies)], marked=True)
        self.vouched, self.anyway = set(), False

    def post_anyway(self) -> None:
        room = self.cluster[AUTHOR].room
        if room.is_held() and room.hold.seen(room.room_id):
            room.hold.release(room.room_id)
            self.anyway = True

    def run(self, seed: int) -> None:
        rng = random.Random(seed)
        self.reset()
        for step in range(STEPS):
            action = rng.choices(list(ACTIONS), weights=list(ACTIONS.values()))[0]
            name, other = rng.sample(NAMES, 2)
            if action == "post":
                self.post(rng.choice(AUTHOR * 2 + NAMES), other)
            elif action == "share":
                self.share(name, other)
            elif action == "pull":
                self.pull(name, other)
            elif action == "cut_pull":
                self.cut_pull(name, other, rng.randrange(3))
            elif action == "lying_pull":
                self.lying_pull(name, other)
            elif action == "offline":
                self.toggle_offline(name, other)
            elif action == "copy":
                self.copy(step)
            elif action == "restore":
                self.restore(rng.randrange(len(self.copies)))
            elif action == "restart":
                self.restart(name)
            else:
                self.post_anyway()


@pytest.fixture
def quick_files(monkeypatch) -> None:
    """Skip what only makes each write slow on Windows: icacls and the missing-file waits."""
    monkeypatch.setattr(owner_only, "restrict_to_owner", lambda _path: None)
    monkeypatch.setattr(owner_only, "MISSING_DELAYS_S", ())


def test_a_restored_member_never_reuses_a_number(quick_files, make_cluster, tmp_path) -> None:
    world = World(make_cluster("abc"), tmp_path / "world")
    for seed in SEEDS:
        try:
            world.run(seed)
        except Exception:
            print(f"failing seed: {seed}")
            raise
