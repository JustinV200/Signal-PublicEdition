"""The /files routes: who may call them, and the shapes the console reads."""

from types import SimpleNamespace

import pytest
from fakes.files_room import make_sync, settle
from fakes.transfer_env import Env

from signal_rooms.daemon.api.route_types import Caller
from signal_rooms.daemon.api.routes import files as files_routes
from signal_rooms.daemon.api.routes.files import ROUTES
from signal_rooms.daemon.service import SAVE_FAILED, ServiceError
from signal_rooms.files.rows import HELD_NOTE
from signal_rooms.files.transfer import Progress
from signal_rooms.sync import ROOM_NOT_READY

BY_PATH = {route.path: route for route in ROUTES}


@pytest.mark.parametrize("path", sorted(BY_PATH))
def test_who_may_call(path):
    """Agents and the CLI's token may look, never answer."""
    assert Caller.CONSOLE in BY_PATH[path].callers
    assert (Caller.CLI in BY_PATH[path].callers) is (path in ("/files/deletes", "/files/list"))


def test_look_then_send(tmp_path, monkeypatch):
    sync, content, folder = make_sync(tmp_path)
    names = [f"{n:02}.txt" for n in range(25)]
    for name in names:
        (folder / name).write_text(name, encoding="utf-8")
    sync.tick(content)
    for name in names:
        (folder / name).unlink()
    settle(sync, content)
    files = SimpleNamespace(for_room=lambda room: sync if room == sync.room_id else None)
    parts = {"files": files, "room_content": content}
    context = SimpleNamespace(component=parts.__getitem__)

    def call(path, **body):
        return BY_PATH[path].handler(context, {"room": sync.room_id, **body})

    seen = call("/files/deletes")
    assert seen == {"held": 25, "digest": seen["digest"], "sample": names[:20]}
    with pytest.raises(ServiceError, match="look again"):
        call("/files/deletes/send", count=25, digest="0" * 64)
    with pytest.raises(ServiceError, match="aren't a member"):
        call("/files/deletes", room="ab" * 32)

    def full_disk(*args):
        raise OSError("C:/secret/path is full")

    with monkeypatch.context() as patch:
        patch.setattr(content, "post", full_disk)
        with pytest.raises(ServiceError) as refused:
            call("/files/deletes/send", count=25, digest=seen["digest"])
    assert str(refused.value) == SAVE_FAILED  # no local path in a reply
    assert call("/files/deletes/send", count=25, digest=seen["digest"]) == {"sent": 25}
    assert call("/files/deletes")["held"] == 0


def test_open_runs_the_checks_then_words_a_failed_launch(tmp_path, monkeypatch):
    env = Env(tmp_path)
    env.put("a.txt", b"hi")
    parts = {"files": SimpleNamespace(for_room={env.room_id: env.sync}.get)}
    context = SimpleNamespace(component={**parts, "room_content": env.content}.__getitem__)

    def call(path, room=env.room_id):
        return BY_PATH[path].handler(context, {"room": room, "path": "a.txt"})

    launched: list = []
    monkeypatch.setattr(files_routes, "launch_open", launched.append)
    assert call("/files/open") == {"opened": "a.txt"}
    assert launched == [env.folder.absolute() / "a.txt"]
    with pytest.raises(ServiceError, match="aren't a member"):
        call("/files/open", "ab" * 32)

    def no_program(path):
        raise FileNotFoundError("explorer.exe")

    monkeypatch.setattr(files_routes, "launch_show", no_program)
    with pytest.raises(ServiceError, match="couldn't launch that file: explorer.exe"):
        call("/files/show")


def _held_room(tmp_path):
    """A room with 25 held deletes and one file we lack; (env, progress, open rooms, call, it)."""
    env = Env(tmp_path)
    for n in range(25):
        env.put(f"{n:02}.txt", f"file {n}".encode())
    waiting = env.post("new.txt", b"not here yet")
    for n in range(25):
        (env.folder / f"{n:02}.txt").unlink()
    settle(env.sync, env.content)
    progress, open_rooms = Progress(), {env.room_id: object()}
    parts = {
        "files": SimpleNamespace(for_room=lambda room: env.sync),
        "sync": SimpleNamespace(rooms=SimpleNamespace(get=open_rooms.get)),
        "transfer": SimpleNamespace(progress=progress),
        "room_content": env.content,
    }
    context = SimpleNamespace(component=parts.__getitem__)

    def call(path):
        return BY_PATH[path].handler(context, {"room": env.room_id})

    return env, progress, open_rooms, call, waiting


def test_list_states_and_notes(tmp_path):
    env, progress, open_rooms, call, waiting = _held_room(tmp_path)

    def row(path):
        return next(row for row in call("/files/list")["rows"] if row["path"] == path)

    progress.note(env.room_id, waiting.key, "nobody online has it yet")
    progress.note(env.room_id, "00.txt", "some other reason")
    with env.sync.lock:  # a list never waits for a scan or a copy
        new, held = row("new.txt"), row("00.txt")
    assert (new["state"], new["note"]) == ("waiting for sync", "nobody online has it yet")
    assert (held["state"], held["note"]) == ("synced", HELD_NOTE)
    progress.advance(env.room_id, waiting.sha256, 4)
    assert (row("new.txt")["state"], row("new.txt")["done"]) == ("syncing", 4)

    del open_rooms[env.room_id]
    with pytest.raises(ServiceError, match=ROOM_NOT_READY):
        call("/files/list")


def test_restore_drops_the_held_records_and_posts_nothing(tmp_path):
    env, _, _, call, _ = _held_room(tmp_path)
    posted = len(env.content.items.accepted())
    assert call("/files/deletes/restore") == {"restored": 25}
    assert env.sync.state.items() == []
    assert settle(env.sync, env.content) == []
    assert len(env.content.items.accepted()) == posted
    assert call("/files/deletes")["held"] == 0
