"""What goes in the brief, the hourly cap, retries, and never touching the real one."""

import json
import sqlite3
import threading

import pytest

from signal_rooms import paths
from signal_rooms.chat.labels import short_fingerprint
from signal_rooms.events.brief import BRIEF_LOG_ENV, BriefSender, brief_args, pick_runner
from signal_rooms.events.brief.sender import run_brief_cli
from signal_rooms.events.model import Found

ME = "aa" * 32


def event(kind: str, data: dict, who: str | None = "bb" * 32) -> dict:
    return {
        "room": "cd" * 32,
        "room_name": "Lab",
        "kind": kind,
        "who": who,
        "who_name": None if who is None else "Sam",
        "data": data,
    }


@pytest.mark.parametrize(
    ("given", "kind", "priority", "title"),
    [
        (event("join_request", {"name": "Kim"}), "heads_up", "high", "join request: Kim wants"),
        (event("mention", {"text": "@me"}), "new", "normal", "mention from Sam in Lab"),
        (event("kick", {"is_me": True}), "heads_up", "high", "removed: Sam from Lab"),
        (event("kick", {"is_me": False}), "heads_up", "normal", "removed: Sam"),
        (
            event("warning", {"code": "room_ended", "old": False, "new": True}, None),
            "heads_up",
            "high",
            "change in Lab: the room ended",
        ),
        (event("overlap", {"text": "t"}), "heads_up", "normal", "code overlap with Sam"),
        (
            event("conflict", {"text": "t", "with_main": True}, None),
            "heads_up",
            "normal",
            "conflict with main",
        ),
        (event("file_shared", {"path": "shared/x/a.log"}, ME), "done", "low", "shared a.log into"),
        (
            event("share_waiting", {"name": "a.log", "agent": "x"}),
            "heads_up",
            "high",
            "share a.log",
        ),
        (event("message", {"text": "t"}), None, None, None),
        (event("file_shared", {"path": "a"}), None, None, None),  # another member's share
    ],
)
def test_brief_arguments(given, kind, priority, title):
    args = brief_args(given, ME)
    if kind is None:
        assert args is None
        return
    assert args[1] == kind and title in args[2]
    if given["data"].get("with_main"):  # null `who` can also be a member we can't look up
        unknown = brief_args({**given, "data": {"text": "t", "with_main": False}}, ME)
        assert "conflict with someone no longer in the room" in unknown[2]
    assert args[args.index("--priority") + 1] == priority
    who = given["who"]
    named = who not in (None, ME)
    assert args[3].startswith("--detail=Key ") == named  # names are self-chosen
    assert not named or short_fingerprint(who) in args[3]
    assert "--untrusted" in args and args[-1] == f"rooms:cdcdcdcd:{given['kind']}"


def test_the_hourly_cap_and_the_retries(event_room):
    sent: list = []
    now = [0.0]
    failing = [True]

    def runner(args):
        if failing[0]:
            raise RuntimeError("brief is down")
        sent.append(args)

    sender = BriefSender(event_room.store, event_room.feed, runner, lambda: now[0])
    found = [Found(f"j{n}", "join_request", None, 1, {"name": "Kim"}) for n in range(12)]
    found += [Found(f"k{n}", "kick", None, 1, {"is_me": False}) for n in range(12)]
    event_room.feed.add(event_room.log.room, found[:1])
    sender.send_pending()
    failing[0] = False
    sender.send_pending()
    assert sent == []  # waiting out the retry delay
    now[0] = 61.0
    sender.send_pending()
    assert len(sent) == 1
    event_room.feed.add(event_room.log.room, found[1:])
    sender.send_pending()
    assert len(sent) == 22 and sum("join request" in args[2] for args in sent) == 10

    # A flood of mentions uses up only the members' own share.
    mention = {"text": "@me", "thread": "chat"}
    flood = [Found(f"m{n}", "mention", None, 1, mention) for n in range(25)]
    urgent = [
        Found("mine", "kick", None, 1, {"is_me": True}),
        Found("warn", "warning", None, 1, {"code": "room_ended", "old": False, "new": True}),
        Found("share", "share_waiting", None, 1, {"name": "f", "agent": "x"}),
    ]
    del sent[:]
    event_room.feed.add(event_room.log.room, flood + urgent)
    stopped = threading.Event()
    stopped.set()
    sender.send_pending(stopped)
    assert sent == []  # shutting down sends nothing more
    sender.send_pending()
    assert len(sent) == 20 + 3
    assert event_room.store.pending_brief(100) == []


def test_entries_from_a_clock_that_ran_ahead_do_not_use_up_the_cap(event_room):
    sent: list = []
    sender = BriefSender(event_room.store, event_room.feed, sent.append)
    real = event_room.now
    for start, count in ((real + 30 * 86_400, 10), (real, 1)):
        event_room.now = start
        found = [
            Found(f"{start}-{n}", "join_request", None, 1, {"name": "Kim"}) for n in range(count)
        ]
        event_room.feed.add(event_room.log.room, found)
        sender.send_pending()
    assert len(sent) == 11


def test_an_event_withdrawn_while_the_queue_is_sent_is_left_out(event_room):
    sent: list = []

    def runner(args):
        sent.append(args)
        event_room.store.withdraw(event_room.log.room, set())

    mention = {"text": "@me", "thread": "chat"}
    found = [Found(f"item:{n}", "mention", None, 1, mention) for n in range(2)]
    event_room.feed.add(event_room.log.room, found)
    BriefSender(event_room.store, event_room.feed, runner).send_pending()
    assert len(sent) == 1


def test_an_unwritable_database_never_repeats_an_entry(event_room, monkeypatch):
    sent: list = []
    sender = BriefSender(event_room.store, event_room.feed, sent.append)
    found = [Found("j", "join_request", None, 1, {"name": "Kim"})]
    event_room.feed.add(event_room.log.room, found)
    event_room.store._db.execute("PRAGMA busy_timeout=0")
    other = sqlite3.connect(event_room.state / "events.db", isolation_level=None)
    other.execute("BEGIN IMMEDIATE")  # readable, not writable
    for _ in range(5):
        sender.send_pending()
    assert len(sent) == 1
    other.execute("ROLLBACK")
    other.close()
    sender.send_pending()
    sender.send_pending()
    assert len(sent) == 1 and event_room.store.pending_brief(10) == []

    def unreadable(*_):
        raise sqlite3.OperationalError("disk I/O error")

    event_room.feed.add(event_room.log.room, [Found("k", "join_request", None, 1, {"name": "Lee"})])
    with monkeypatch.context() as broken:
        broken.setattr(event_room.store, "is_pending", unreadable)
        sender.send_pending()
    sender.send_pending()  # it wasn't given up
    assert len(sent) == 2


def test_only_the_real_state_dir_runs_the_real_brief(tmp_path, monkeypatch):
    log = tmp_path / "brief.jsonl"
    monkeypatch.setenv(BRIEF_LOG_ENV, str(log))
    runner = pick_runner(tmp_path / "state")
    assert runner is not run_brief_cli
    runner(["log", "new", "title"])
    assert json.loads(log.read_text(encoding="utf-8")) == ["log", "new", "title"]
    assert pick_runner(paths.DEFAULT_STATE_DIR) is run_brief_cli  # never called here
