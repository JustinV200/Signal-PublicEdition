"""The collector: history, clocks, ended and rejoined rooms, refused items, failures."""

import sqlite3
import threading

import pytest

from signal_rooms.chat.labels import fingerprint_groups
from signal_rooms.code.intents import start_fields
from signal_rooms.content import item_bundle
from signal_rooms.daemon.workers import events as worker
from signal_rooms.events import collect
from signal_rooms.events.store import Limits
from signal_rooms.identity import fingerprint
from signal_rooms.store import remove_room


def test_history_is_silent_but_a_pending_request_is_not(event_room):
    event_room.say(event_room.other, "old news", ts=event_room.now - 3600)
    event_room.log.add(
        event_room.third, "join_request", **event_room.log.request_fields(event_room.third)
    )
    event_room.sync_log()
    event_room.now += 3600  # we meet the room an hour later
    event_room.collect()
    event_room.say(event_room.other, "older still", ts=event_room.now - 1000)  # synced late
    event_room.collect()
    assert [e["kind"] for e in event_room.events()] == ["join_request"]


def test_a_raising_source_is_retried_and_stops_nothing_else(event_room, monkeypatch):
    real = collect.SOURCES

    def broken(facts):
        raise RuntimeError("boom")

    event_room.collect()
    event_room.say(event_room.other, "hello")
    event_room.log.set_mode("secure")
    event_room.sync_log()
    monkeypatch.setattr(
        collect, "SOURCES", tuple(broken if s is collect.room_changes else s for s in real)
    )
    monkeypatch.setattr(collect, "room_changes", broken)
    assert event_room.collect() is False
    assert [e["kind"] for e in event_room.events()] == ["message"]
    monkeypatch.undo()  # the source recovers
    assert event_room.collect() and event_room.collect()
    assert [e["kind"] for e in event_room.events()] == ["message", "warning"]


def test_a_baseline_from_a_clock_that_ran_ahead_is_lowered(event_room, monkeypatch):
    real = event_room.now
    event_room.now = real + 365 * 86_400
    ticks = [0.0]
    monkeypatch.setattr(collect.time, "monotonic", lambda: ticks[0])
    event_room.collector.tick()
    event_room.now = real + 60  # the clock is put right
    event_room.say(event_room.other, "hello")
    event_room.collector.tick()
    assert [e["kind"] for e in event_room.events()] == ["message"]
    # The timed full pass goes by elapsed time, not by the clock that moved.
    passes = []
    monkeypatch.setattr(event_room.collector, "collect_room", lambda r: passes.append(r) or True)
    event_room.collector.tick()
    ticks[0] = collect.FULL_PASS_S
    event_room.collector.tick()
    assert len(passes) == 1


def cut_off(room, last_item) -> None:
    """We kick `other`, naming `last_item` as the last one that counts."""
    cut = {"last_aseq": last_item.body["aseq"], "last_item": last_item.hash}
    room.log.add(room.me, "kick", member=room.other.pub, **cut)
    room.sync_log()


def test_a_refused_item_is_blanked_in_place(event_room):
    """What a member posted past a kick's cut-off goes, with its unread count and brief entry."""
    name = fingerprint_groups(event_room.me.pub)[0]
    folder = f"shared/{fingerprint(bytes.fromhex(event_room.other.pub))}"
    fields = start_fields("0" * 16, "main", ["secret.py"], "secret task")
    event_room.collect()
    event_room.post(event_room.me, "intent", fields)
    kept = event_room.say(event_room.other, "before")
    event_room.say(event_room.other, f"@{name} secret")
    event_room.share(event_room.other, f"{folder}/secret.log")
    event_room.post(event_room.other, "intent", fields)
    event_room.collect()
    before = event_room.events()
    assert sorted(e["kind"] for e in before) == ["file_shared", "mention", "message", "overlap"]

    cut_off(event_room, kept)
    event_room.collect()
    *after, kick = event_room.events()
    assert kick["kind"] == "kick" and "secret" not in str(after)
    assert [(e["id"], e["kind"]) for e in after] == [(e["id"], e["kind"]) for e in before]
    gone = {e["kind"] for e in after if e["data"].get("withdrawn")}
    assert gone == {"file_shared", "mention", "overlap"}
    counts = {"chat": 1, "agent": 0, "mentions": 0, "events": 1}  # "before" and the kick
    assert event_room.feed.unread()[event_room.log.room] == counts
    assert [e.kind for e in event_room.store.pending_brief(10)] == ["kick"]


def on_disk(room, text: bytes) -> bool:
    return any(text in path.read_bytes() for path in room.state.glob("events.db*"))


def test_withdrawn_text_leaves_no_trace_on_disk(event_room):
    event_room.collect()
    kept = event_room.say(event_room.other, "before")
    event_room.say(event_room.other, "SECRETTEXT " * 40)
    event_room.collect()
    assert on_disk(event_room, b"SECRETTEXT")
    cut_off(event_room, kept)
    event_room.collect()
    assert not on_disk(event_room, b"SECRETTEXT")


def test_an_item_that_is_accepted_again_comes_back(event_room):
    """A kick can arrive before the items it names; until they do, earlier ones aren't accepted."""
    event_room.collect()
    name = fingerprint_groups(event_room.me.pub)[0]
    first = event_room.say(event_room.other, f"@{name} hello")
    event_room.collect()
    before, waiting = event_room.events(), event_room.store.pending_brief(10)
    last = event_room.say(event_room.other, "last")
    store = event_room.room.items.store
    bundles = [item_bundle(item, store.fields(item.hash)) for item in (first, last)]
    store.remove(last.hash)  # as if it hadn't synced yet

    cut_off(event_room, last)
    event_room.collect()
    assert event_room.events("mention")[0]["data"]["withdrawn"] is True
    event_room.room.receive_items(bundles)
    event_room.collect()
    assert event_room.events("mention") == before
    assert event_room.store.pending_brief(10)[0] == waiting[0]
    assert event_room.feed.unread()[event_room.log.room]["mentions"] == 1

    # A full queue takes no restored event either.
    event_room.store.withdraw(event_room.log.room, set())
    event_room.store._limits = Limits(pending=0)
    event_room.collect()
    assert event_room.events("mention") == before
    assert [e.kind for e in event_room.store.pending_brief(10)] == ["kick"]


def test_an_ended_room_keeps_its_last_news_when_the_index_says_so_first(event_room):
    event_room.collect()
    event_room.say(event_room.other, "bye")
    event_room.log.end()
    event_room.sync_log()
    event_room.room.index_status = "ended"  # the admin worker got there first
    event_room.collect()
    event_room.collect()
    assert sorted(e["kind"] for e in event_room.events()) == ["message", "warning"]


@pytest.mark.parametrize("event_room", [False], indirect=True)
def test_a_backdated_kick_is_reported_once_and_a_rejoin_replays_nothing(event_room):
    event_room.now += 4000  # the kick's ts is now far older than our baseline
    event_room.collect()
    event_room.log.kick(event_room.other, event_room.me)
    # Someone else's request is no longer our business.
    fields = event_room.log.request_fields(event_room.third)
    event_room.log.add(event_room.third, "join_request", **fields)
    event_room.sync_log()
    event_room.collect()
    event_room.collect()
    event_room.now += 10_000
    event_room.log.join(event_room.me, [event_room.other])
    event_room.sync_log()
    event_room.say(event_room.other, "while we were away", ts=event_room.now - 5000)
    event_room.collect()
    reported = event_room.events("message", "mention", "kick")
    assert [(e["kind"], e["data"]["is_me"]) for e in reported] == [("kick", True)]


def test_a_failed_first_pass_stays_a_first_pass(event_room, monkeypatch):
    event_room.say(event_room.other, "old news", ts=event_room.now - 3600)
    event_room.now += 3600

    def full_disk(*_):
        raise sqlite3.OperationalError("disk full")

    monkeypatch.setattr(event_room.store, "_insert", full_disk)
    event_room.say(event_room.other, "new")
    event_room.collector.tick()
    assert event_room.store.room_facts(event_room.log.room) is None
    monkeypatch.undo()
    event_room.collector.tick()
    assert [e["data"]["text"] for e in event_room.events()] == ["new"]


@pytest.mark.parametrize("event_room", [False], indirect=True)
@pytest.mark.parametrize("how", ["removed", "deleted"])
def test_a_room_that_is_no_longer_ours_leaves_no_text(event_room, how):
    room = event_room.log.room
    event_room.collect()
    event_room.say(event_room.other, "SECRETTEXT " * 40)
    event_room.collect()
    if how == "removed":
        event_room.log.kick(event_room.other, event_room.me)
        event_room.sync_log()
    else:
        remove_room(event_room.state, room)
        event_room.context.components["sync"].rooms.reload()
    event_room.collector.tick()

    left = event_room.events()
    assert not on_disk(event_room, b"SECRETTEXT") and left[0]["data"]["withdrawn"] is True
    kept = [e["kind"] for e in left if not e["data"].get("withdrawn")]
    assert kept == (["kick"] if how == "removed" else [])
    counts = event_room.feed.unread().get(room, {})
    assert sum(counts.values()) == len(kept)
    assert [e.kind for e in event_room.store.pending_brief(10)] == kept
    assert event_room.store.followed_rooms() == []


def test_a_locked_database_is_retried(event_room, monkeypatch):
    real, stop, calls = worker.open_database, threading.Event(), []

    def flaky(path):
        calls.append(path)
        if len(calls) == 1:
            raise sqlite3.OperationalError("database is locked")
        stop.set()  # opened: let the worker finish
        return real(path)

    monkeypatch.setattr(worker, "open_database", flaky)
    monkeypatch.setattr(worker, "OPEN_RETRY_S", 0.0)
    del event_room.context.components["events"]
    event_room.context.add_component = event_room.context.components.__setitem__
    worker.make(event_room.context).run(stop)
    assert len(calls) == 2 and "events" in event_room.context.components
