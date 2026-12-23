"""When a cleanup runs, what survives a Clear and a restart, and when the file is written."""

import json
from types import SimpleNamespace

import pytest

from signal_rooms.agent.rules import Access, Facts
from signal_rooms.chat import Message, Thread
from signal_rooms.log.rules import RoomState
from signal_rooms.room_notes import RoomNotes, render, service
from signal_rooms.room_notes.store import NotesStore
from signal_rooms.sessions_cli import Run

ROOM, ME, YOU = "ab" * 32, "0a" * 32, "0b" * 32
NOW = 10_000_000
ANSWER = json.dumps({"add": [{"text": "ship `Friday` <b>", "from": ["m1"]}]})


def line(n, text="hi", author=YOU, kind="chat"):
    return Message(f"{n:064x}", author, n, n, n, kind, text)


class Room:
    """One PC's room, its component fakes and a sessions daemon that answers at once."""

    def __init__(self, path, mode="full_trust"):
        self.folder = path / "room"
        self.folder.mkdir()
        self.state_dir = path / "state"
        self.chat, self.cleared, self.prompts = [line(1)], [], []
        self.now, self.can_post, self.broken, self.used_at = NOW, True, False, NOW
        self.state = RoomState(ROOM, members={ME: 0, YOU: 1}, mode=mode)
        port = SimpleNamespace(room_id=ROOM, facts=self.facts, folder=lambda: self.folder)
        state = SimpleNamespace(rows=lambda: {"a": SimpleNamespace(at=self.used_at)}, broken=False)
        self.runner = SimpleNamespace(port=port, state=state)
        self.notes = self.restart()

    def restart(self):
        parts = {"room_agent": SimpleNamespace(runner=lambda _: self.runner), "chat": self}
        context = SimpleNamespace(state_dir=self.state_dir, component=parts.__getitem__)
        self.notes = RoomNotes(context, self, lambda: self.now)
        return self.notes

    def facts(self, state, now):
        access = Access((), False, None, 0)
        return Facts(ME, self.state, self.can_post, False, access, (), (), now)

    def thread(self, room_id, which):
        return Thread(tuple(self.chat), 0)

    def agent_stretches(self, room_id):
        return Thread((), 0), [(None, tuple(self.cleared))]

    def start(self, spec):
        assert spec.model == "haiku" and spec.policy.mode == "read_only_agent"
        assert not spec.policy.picks and not list(spec.folder.iterdir())
        self.prompts.append(spec.text)
        return Run("done", ANSWER, None)

    def tick(self):
        before = len(self.prompts)
        self.notes.tick(ROOM)
        return len(self.prompts) - before


def test_clear_loses_nothing_unread(tmp_path):
    room = Room(tmp_path)
    assert room.tick() == 1
    room.now += 100
    room.cleared = [line(2, "said before the clear", ME, "ask")]
    room.chat.append(line(3, None, ME, "clear"))
    assert room.tick() == 1 and "said before the clear" in room.prompts[-1]


@pytest.mark.parametrize(
    ("changes", "kind", "after", "runs"),
    [
        ({"can_post": False}, "reply", 100, 0),
        ({"used_at": NOW - 31 * 86_400}, "reply", 100, 0),
        ({}, "chat", 100, 0),  # plain chat waits
        ({}, "reply", 100, 1),
        ({}, "reply", 30, 0),  # too soon after the last run
        ({}, "compact", 100, 1),
        ({}, "chat", 86_401, 1),  # a day since the last run
    ],
)
def test_when_it_runs(tmp_path, changes, kind, after, runs):
    room = Room(tmp_path)
    room.tick()
    room.chat.append(line(2, author=ME, kind=kind))
    if kind == "compact":
        room.chat.append(line(3))
    room.now += after
    vars(room).update(changes)
    assert room.tick() == runs


def test_the_daily_limit_holds(tmp_path):
    room = Room(tmp_path)
    for n in range(2, 60):
        room.tick()
        room.chat.append(line(n, author=ME, kind="reply"))
        room.now += 100
    assert len(room.prompts) == service.MAX_RUNS_A_DAY


def test_restart_keeps_notes_and_cursor(tmp_path):
    room = Room(tmp_path)
    room.tick()
    room.restart()
    room.now += 100_000
    assert room.tick() == 0 and room.notes.notes(ROOM)[0].sources == (YOU,)
    path = NotesStore(room.state_dir, ROOM)._path
    path.write_text("broken")
    room.chat.append(line(2))
    assert room.tick() == 0 and room.notes.notes(ROOM) == ()
    assert path.read_text() == "broken"


def test_a_run_that_never_finishes_is_stopped_and_changes_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "POLL_S", 0)
    room, stopped = Room(tmp_path), []
    room.start = lambda spec: Run("working", "", None)
    room.result = lambda room_id, run: Run("asking", "", None)
    room.stop = lambda room_id, run: stopped.append(run)
    room.notes.tick(ROOM)
    data = NotesStore(room.state_dir, ROOM).load()
    assert len(stopped) == 1 and data.read == {} and len(data.runs) == 1


@pytest.mark.parametrize(
    ("mode", "existing", "written"),
    [
        ("full_trust", None, True),
        ("full_trust", render.HEADER + "\nold\n", True),
        ("full_trust", "my own notes\n", False),
        ("full_trust", "link", False),
        ("secure", None, False),
    ],
)
def test_file_only_in_full_trust_and_never_over_a_users_file(tmp_path, mode, existing, written):
    room = Room(tmp_path, mode)
    path = room.folder / render.FILE_NAME
    if existing == "link":
        target = tmp_path / "elsewhere.md"
        target.write_text(render.HEADER + "\n")
        try:
            path.symlink_to(target)
        except OSError:
            pytest.skip("this account can't make links")
    elif existing is not None:
        path.write_text(existing)
    room.tick()
    text = path.read_text() if path.exists() else ""
    assert ("- ship &#96;Friday&#96; &lt;b> (from " in text) == written
    if existing == "link":
        assert path.is_symlink()
    elif not written:
        assert text == (existing or "")
