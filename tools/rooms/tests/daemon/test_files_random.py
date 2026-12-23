"""The delete invariant under random kicks, voids, leaves, folder changes and the delete brake.

From what the person did alone: only files a scan had seen, with nothing interrupting since, may be
posted as deleted; a file offered as held never goes out without a yes while it stays gone; and
once everything is quiet, all that is gone has been posted or is on the held list. The room log,
`admission_of`, the worker and FileSync are real; the brake's clock is simulated and its threshold
lowered so four names can reach it. How much may go: `files/brake/test_random_mass.py`.
"""

import os
import random
import shutil
from functools import partial
from types import SimpleNamespace

from fakes.content_room import pub
from fakes.files_room import make_sync, sync_engine

from signal_rooms import owner_only
from signal_rooms.daemon.workers import files as files_worker
from signal_rooms.files import FileSync
from signal_rooms.files import walk as walk_module
from signal_rooms.files.brake import HeldError, send_held
from signal_rooms.files.brake import judge as judge_module
from signal_rooms.store import RoomEntry, add_room, update_room

SEEDS = int(os.environ.get("SIGNAL_ROOMS_RANDOM_SEEDS", "90"))
KEPT_SEEDS = (134,)  # a backup restored over newer files, on a reused inode
STEPS = 40
NAMES = ("a.txt", "b.txt", "sub/c.txt", "sub")  # "sub" takes the folder's name, and back
HOLD_MIN = 2
WAITS = (0, 3, 6, 11)  # seconds before a tick
USER = ("write", "delete", "delete_all", "rename")
ROOM = ("kick", "void", "reinstate", "refused_kick", "leave", "leave_delete", "rejoin", "restart")
FOLDER = ("missing", "recreate", "move_and_recreate", "backup", "restore")
# Weighted so most runs post, delete and are interrupted.
ACTIONS = (
    ("write",) * 12
    + ("delete",) * 5
    + ("tick",) * 22
    + ("delete_all",) * 2
    + ("rename",) * 4
    + ("send",) * 8
    + ROOM
    + FOLDER
    + ("backup", "restore") * 2
)
# Every third run has no interruption but restarts, so deletes settle, pile up and are answered.
CALM = tuple(a for a in ACTIONS if a == "restart" or a not in ROOM + FOLDER)


class Run:
    """One install: the real worker and FileSync, and what the person has really done."""

    def __init__(self, tmp_path, seed: int) -> None:
        self.rng = random.Random(seed)
        tmp_path.mkdir()
        sync, self.content, self.folder = make_sync(tmp_path)
        self.room_id, self.tmp = sync.room_id, tmp_path
        self.state = tmp_path / "state"
        add_room(self.state, RoomEntry(self.room_id, "R", str(self.folder), "member", 1))
        self.room = self.content.room
        self.room.join(self.room.a)  # we are a plain member, so the owner can kick us
        self.room.join(self.room.b)
        self.content.key = self.room.a
        self.us = pub(self.room.a)
        self.out: str | None = None  # "kick" or "leave" while we aren't a member
        # Recorded at the last scan, nothing interrupting since.
        self.seen: set[str] = set()
        self.offered: set[str] = set()  # offered as held, and gone ever since
        self.serial = 0
        self.now = 0
        self.held_total = self.sent_total = 0
        self._start()

    def interrupt(self) -> None:
        """The folder or our membership was interrupted: nothing gone is a delete."""
        self.seen.clear()
        self.offered.clear()

    def _start(self) -> None:
        components = {"sync": sync_engine(self.content), "room_content": self.content}
        context = SimpleNamespace(state_dir=self.state, components=components)
        context.add_component = lambda name, value: components.update({name: value})
        self.worker = files_worker.make(context)

    def _set_out(self, out: str | None) -> None:
        self.out = out
        update_room(self.state, self.room_id, status="removed" if out else "member")

    def present(self) -> set[str]:
        return {name for name in NAMES if (self.folder / name).is_file()}

    def step(self, action: str) -> None:
        if action == "tick":
            self.tick()
        elif action == "finish":
            self.finish()
        elif action == "send":
            self.send()
        elif action in USER:
            self._user(action)
        elif action in FOLDER:
            self._folder(action)
        else:
            self._room(action)

    def _user(self, action: str) -> None:
        if not self.folder.is_dir():
            return
        if action == "rename":
            there = sorted(self.present())
            free = [name for name in NAMES if not (self.folder / name).exists()]
            if there and free:
                source, target = self.rng.choice(there), self.rng.choice(free)
                if target == "sub/c.txt" and (self.folder / "sub").is_file():
                    return
                (self.folder / target).parent.mkdir(exist_ok=True)
                (self.folder / source).rename(self.folder / target)
            return
        names = NAMES if action == "delete_all" else (self.rng.choice(NAMES),)
        for name in names:
            path = self.folder / name
            if action == "write":
                self._write(path)
            elif path.is_file():
                path.unlink()

    def _write(self, path) -> None:
        """Write new text, removing whatever has the name: the file "sub" or the folder."""
        self.serial += 1
        if path.parent != self.folder and path.parent.is_file():
            path.parent.unlink()
        if path.is_dir():
            shutil.rmtree(path)
        path.parent.mkdir(exist_ok=True)
        path.write_text(f"text {self.serial}", encoding="utf-8")

    def _room(self, action: str) -> None:
        if action == "restart":
            self._start()
        elif action == "refused_kick":  # a plain member may not: stored, and changes nothing
            fields = {"member": self.us, "last_aseq": None, "last_item": None}
            self.room.log.add(pub(self.room.b), "kick", self.room.head, **fields)
        elif self.out is None:
            self._put_out(action)
        else:
            self._let_back(action)

    def _put_out(self, action: str) -> None:
        if action not in ("kick", "leave", "leave_delete"):
            return
        cutoff = self.content.items.kick_cutoff(self.room.view(), self.us)
        if action == "kick":
            self.before_kick = (self.room.head, len(self.room.log.records))
            self.room.kick(self.room.a, *cutoff)
            self._set_out("kick")  # not yet an interruption: a void may beat the worker
            return
        self.room.leave(self.room.a, *cutoff)
        self._set_out("leave")
        self.interrupt()
        if action == "leave_delete" and self.folder.is_dir():
            for name in self.present():
                (self.folder / name).unlink()

    def _let_back(self, action: str) -> None:
        if action == "void" and self.out == "kick":  # as a rotate from before the kick would
            self.room.head, kept = self.before_kick
            later = self.room.log.records[kept + 1 :]  # refused kicks stay stored
            del self.room.log.records[kept:]
            self.room.log.records += later
        elif action == "reinstate" and self.out == "kick":
            self.room.reinstate(self.room.a)
            self.room.rebind(self.room.a)
            self.interrupt()
        elif action == "rejoin" and self.out == "leave":
            self.room.join(self.room.a)
            self.interrupt()
        else:
            return
        self._set_out(None)

    def _folder(self, action: str) -> None:
        backup = self.tmp / "backup"
        if action == "backup":
            if self.folder.is_dir():
                shutil.rmtree(backup, ignore_errors=True)
                shutil.copytree(self.folder, backup)
            return
        if action == "restore" and not backup.is_dir():
            return
        if action == "recreate" and self.folder.is_dir() and self.rng.random() < 0.5:
            shutil.rmtree(self.folder)
        elif action != "recreate" and self.folder.is_dir():
            self.serial += 1
            self.folder.rename(self.tmp / f"old{self.serial}")
        elif self.folder.is_dir():
            return
        self.interrupt()
        if action == "restore":
            shutil.copytree(backup, self.folder)
        elif action != "missing":
            self.folder.mkdir()

    def deletes_since(self, before: int) -> set[str]:
        accepted = self.content.accepted(self.room_id, "file_version")
        return {f["path"] for _, f in accepted[before:] if f["sha256"] is None}

    def count(self) -> int:
        return len(self.content.accepted(self.room_id, "file_version"))

    def tick(self, wait: int | None = None) -> None:
        self.now += self.rng.choice(WAITS) if wait is None else wait
        before = self.count()
        sync = self.worker.for_room(self.room_id)
        manifest = sync.manifest(self.content) if sync else {}
        self.worker.tick_all()
        deleted = self.deletes_since(before)
        if self.out or not self.folder.is_dir():
            self.interrupt()  # the worker saw it
            assert not deleted
            return
        now = self.present()
        gone = self.seen - now
        self.offered -= now
        assert deleted <= gone - self.offered, (deleted, gone, self.offered)
        # A path the room already deleted needs no second delete.
        gone -= {name for name in gone if name in manifest and manifest[name].deleted}
        # A new file that takes a gone file's name isn't posted until that delete is.
        blocked = {
            name
            for name in now - self.seen
            if any(g.startswith(f"{name}/") or name.startswith(f"{g}/") for g in gone)
        }
        self.seen = (now - blocked) | (gone - deleted)
        offered = {item.path for item in self.worker.for_room(self.room_id).brake.held.items}
        assert offered <= gone - deleted, (offered, gone, deleted)
        self.offered |= offered
        self.held_total += len(offered)

    def send(self) -> None:
        """The person answers yes to the list as it was last offered."""
        sync = self.worker.for_room(self.room_id)
        if sync is None or not sync.brake.held.items:
            return
        shown = sync.brake.held
        offered = {item.path for item in shown.items}
        still = offered - self.present()
        before = self.count()
        try:
            sent = send_held(sync, self.content, len(shown.items), shown.digest)
        except HeldError:
            sent = 0
        posted = self.deletes_since(before)
        # Nothing interrupted and all of it still gone: all of it goes. Never anything else.
        if offered <= self.seen - self.present():
            assert posted == offered, (posted, offered)
        assert posted in (set(), still) and sent == len(posted)
        self.sent_total += sent
        self.seen -= posted
        self.offered -= posted

    def finish(self) -> None:
        """Let everything go quiet: what is gone has then been posted, or waits for a yes."""
        for _ in range(3):
            self.tick(wait=11)
        if self.out or not self.folder.is_dir():
            return
        offered = {item.path for item in self.worker.for_room(self.room_id).brake.held.items}
        assert self.seen - self.present() <= offered, (self.seen - self.present(), offered)


def test_random_histories_post_only_real_deletes(tmp_path, monkeypatch):
    real_identity = walk_module._identity
    monkeypatch.setattr(owner_only, "restrict_to_owner", lambda path: None)  # icacls is slow
    monkeypatch.setattr(judge_module, "HOLD_MIN", HOLD_MIN)
    posted = tombstones = held = sent = 0
    for seed in sorted({*range(SEEDS), *KEPT_SEEDS}):
        run = Run(tmp_path / str(seed), seed)
        clocked = partial(FileSync, monotonic=lambda run=run: run.now)
        monkeypatch.setattr(files_worker, "FileSync", clocked)
        # Half the runs reuse the inode for every folder, as ext4 can: only the marker differs.
        reuse = seed % 2 == 0
        identity = (lambda st: "1:1") if reuse else real_identity
        monkeypatch.setattr(walk_module, "_identity", identity)
        actions = CALM if seed % 3 == 0 else ACTIONS
        history = [run.rng.choice(actions) for _ in range(STEPS)] + ["finish"]
        for index, action in enumerate(history):
            try:
                run.step(action)
            except AssertionError as error:
                raise AssertionError(f"seed {seed}: {history[: index + 1]}") from error
        fields = [f for _, f in run.content.accepted(run.room_id, "file_version")]
        posted += len(fields)
        tombstones += sum(f["sha256"] is None for f in fields)
        held, sent = held + run.held_total, sent + run.sent_total
    # Not vacuous: the runs posted files and real deletes, held some and said yes to some.
    counts = (posted, tombstones, held, sent)
    assert posted > SEEDS and tombstones > SEEDS / 10, counts
    assert held > SEEDS / 3 and sent > SEEDS / 20, counts
