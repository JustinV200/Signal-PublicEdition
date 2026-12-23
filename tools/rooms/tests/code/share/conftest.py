"""A Full trust room with one linked clone, a share service and a fake engine over the real log."""

import threading
from pathlib import Path
from types import SimpleNamespace

import pytest
from fakes.content_room import pub
from fakes.files_room import make_sync
from fakes.rules_script import NODE
from fakes.wip_repos import make_clone, make_remote

from signal_rooms.choices import agreed
from signal_rooms.code.repos import LinkTarget, link_repo, set_rules, unlink_repo
from signal_rooms.code.share import ShareService
from signal_rooms.identity import fingerprint


class FakeEvents:
    """Keeps what would go into the event feed."""

    def __init__(self, own_key: str) -> None:
        self.own_key, self.added = own_key, []

    def add(self, room: str, found: list) -> None:
        self.added += found


@pytest.fixture
def world(tmp_path):
    """Our room, folder, clone (with our state folder inside it) and service, setting `on`."""
    sync, content, folder = make_sync(tmp_path)
    room = content.room
    remote = make_remote(tmp_path)
    clone = make_clone(tmp_path, remote, "clone")
    state_dir = clone.path / "ourstate"
    state_dir.mkdir()
    lock = threading.RLock()

    def open_room(_room_id):
        records = {record.hash: record for record in room.log.verified()}
        log = SimpleNamespace(get=records.get, hashes=lambda: sorted(records))
        own, view = pub(room.owner), room.view()
        return SimpleNamespace(
            lock=lock, view=view, own_key=own, log=log, unread=frozenset(), room_id=room.room
        )

    engine = SimpleNamespace(own_node=NODE, rooms=SimpleNamespace(get=open_room))
    events = FakeEvents(pub(room.owner))
    components = {
        "sync": engine,
        "room_content": content,
        "files": SimpleNamespace(for_room=lambda _room: sync),
        "events": events,
    }
    context = SimpleNamespace(
        state_dir=state_dir, components=components, component=components.__getitem__
    )
    service = ShareService(context)

    def target(room_id=room.room):
        with agreed(engine, room.room) as agreement:
            return LinkTarget(state_dir, room_id, agreement)

    repo = link_repo(target(), clone.path)
    service.setting(room.room, "on")
    return SimpleNamespace(
        tmp=tmp_path,
        room=room.room,
        content_room=room,
        content=content,
        sync=sync,
        folder=folder,
        remote=remote,
        clone=clone,
        state_dir=state_dir,
        context=context,
        events=events,
        service=service,
        repo=repo,
        own_folder=f"shared/{fingerprint(bytes.fromhex(pub(room.owner)))}",
        target=target,
        rules=lambda **changes: set_rules(target(), repo.id, changes),
        unlink=lambda: unlink_repo(state_dir, room.room, repo.id),
        share=lambda path, agent="helper": service.share(room.room, str(path), agent),
    )


def room_files(world) -> dict[str, bytes]:
    """Every file in the room folder but the folder mark, by relative path."""
    return {
        path.relative_to(world.folder).as_posix(): path.read_bytes()
        for path in world.folder.rglob("*")
        if path.is_file() and not path.name.startswith(".signal")
    }


def put_file(world, rel: str, text: str = "content\n") -> Path:
    """Write `rel` in the clone, making its folders."""
    path = world.clone.path / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def add_worktree(world, path: Path, branch: str = "feature") -> Path:
    """A worktree of the clone at `path` on a new branch; returns a new file in it."""
    world.clone.git("worktree", "add", "-q", "-b", branch, str(path))
    (path / "work.txt").write_text("from a worktree\n")
    return path / "work.txt"
