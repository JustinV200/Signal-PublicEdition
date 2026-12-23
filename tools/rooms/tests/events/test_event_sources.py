"""What each kind of room change puts in the feed."""

from types import SimpleNamespace

import pytest

from signal_rooms.chat.fields import ask_fields
from signal_rooms.chat.labels import fingerprint_groups
from signal_rooms.code.conflicts import ConflictWarning
from signal_rooms.code.intents import start_fields
from signal_rooms.events.sources import activity, intent_index
from signal_rooms.identity import fingerprint

REPO = "0123456789abcdef"


def folder(signer) -> str:
    return "shared/" + fingerprint(bytes.fromhex(signer.pub))


def intent(room, by, task: str = "work"):
    return room.post(by, "intent", start_fields(REPO, "main", ["app.py"], task))


def warning(room, other, paths=("app.py",)) -> dict:
    mine = fingerprint(bytes.fromhex(room.me.pub))
    their = None if other is None else fingerprint(bytes.fromhex(other.pub))
    return {REPO: (ConflictWarning(REPO, mine, their, paths),)}


def do_message(room):
    room.say(room.other, "hello")
    return room.other.pub


def do_mention(room):
    room.say(room.other, f"hi @{fingerprint_groups(room.me.pub)[0]}")
    return room.other.pub


def do_join(room):
    room.log.add(room.third, "join_request", **room.log.request_fields(room.third))
    return room.third.pub


def do_kick(room):
    room.log.kick(room.me, room.other)
    return room.other.pub


def do_warning(room):
    room.log.set_mode("secure")
    return None


def do_conflict(room):
    room.warnings = {
        (room.log.room, repo): found for repo, found in warning(room, room.other).items()
    }
    return room.other.pub


def do_share(room):
    room.share(room.other, f"{folder(room.other)}/build.log")
    return room.other.pub


@pytest.mark.parametrize(
    ("kind", "change"),
    [
        ("message", do_message),
        ("mention", do_mention),
        ("join_request", do_join),
        ("kick", do_kick),
        ("warning", do_warning),
        ("conflict", do_conflict),
        ("file_shared", do_share),
    ],
)
def test_each_change_makes_one_event(event_room, kind, change):
    event_room.collect()  # the baseline
    who = change(event_room)
    event_room.sync_log()
    assert event_room.collect() and event_room.collect()
    assert [(e["kind"], e["who"]) for e in event_room.events()] == [(kind, who)]


def test_a_leave_is_not_a_kick(event_room):
    event_room.collect()
    event_room.log.add(event_room.other, "leave", last_aseq=None, last_item=None)
    event_room.sync_log()
    event_room.collect()
    assert event_room.events("kick") == []


@pytest.mark.parametrize("mine_first", [True, False])
def test_overlap_is_one_event_in_either_order(event_room, mine_first):
    first, second = event_room.me, event_room.other
    if not mine_first:
        first, second = second, first
    event_room.collect()
    intent(event_room, first)
    event_room.collect()
    intent(event_room, second)
    event_room.collect()
    event_room.collect()
    assert [e["who"] for e in event_room.events("overlap")] == [event_room.other.pub]
    # Intents never change, so other paths come as a new one, which is reported again.
    event_room.post(event_room.other, "intent", start_fields(REPO, "main", ["app.py", "b"], "more"))
    event_room.collect()
    assert len(event_room.events("overlap")) == 2


def test_a_flood_of_intents_is_read_and_compared_once(event_room, monkeypatch):
    work = {"paths": 0, "pairs": 0}
    counted = (("paths", "index_paths"), ("pairs", "shared_paths"))

    def count(name: str, function: str) -> None:
        real = getattr(intent_index, function)

        def counting(*args):
            work[name] += 1
            return real(*args)

        monkeypatch.setattr(intent_index, function, counting)

    for name, function in counted:
        count(name, function)
    parsed = []
    real_parse = intent_index.parse_intent
    monkeypatch.setattr(
        intent_index, "parse_intent", lambda record: parsed.append(record) or real_parse(record)
    )
    cap = intent_index.MAX_INTENTS_PER_AUTHOR
    deep = [f"{'d/' * 190}{number:03}" for number in range(64)]
    for number in range(cap * 2):
        fields = start_fields(REPO, "main", deep, f"theirs {number}")
        event_room.post(event_room.other, "intent", fields)
    event_room.collect()
    assert work == {"paths": 0, "pairs": 0}  # none of ours: their paths don't matter

    intent(event_room, event_room.me)
    assert event_room.collect() is False  # one deep intent a pass; the rest is carried over
    assert work == {"paths": 2, "pairs": 1}
    while not event_room.collect():
        pass
    assert work == {"paths": 1 + cap, "pairs": cap}
    done = len(parsed)
    event_room.collect()
    assert work == {"paths": 1 + cap, "pairs": cap} and len(parsed) == done


def test_an_unreadable_file_version_is_logged_once(event_room, caplog):
    event_room.post(event_room.other, "file_version", {"path": "bad"})
    event_room.collect()
    event_room.collect()
    assert caplog.text.count("skipping file version") == 1


def test_the_linked_repos_are_read_once_per_pass(event_room, monkeypatch):
    reads = []
    monkeypatch.setattr(activity, "load_links", lambda *_: reads.append(1) or [])
    idle = event_room.now - 3 * 3600
    for number in range(3):
        fields = start_fields(f"{number:016x}", "main", ["a"], "t")
        event_room.post(event_room.me, "intent", fields, ts=idle)
    event_room.collect()
    assert len(reads) == 1


def test_a_mention_from_before_a_clear_is_still_news(event_room):
    event_room.collect()
    text = f"look @{fingerprint_groups(event_room.me.pub)[0]}"
    event_room.post(event_room.other, "agent", ask_fields(text, event_room.me.pub))
    event_room.log.add(event_room.me, "clear")
    event_room.sync_log()
    event_room.collect()
    assert [e["data"]["text"] for e in event_room.events("mention")] == [text]


def test_an_overlap_between_others_is_not_ours(event_room):
    event_room.log.join(event_room.third, [event_room.me, event_room.other])
    event_room.sync_log()
    intent(event_room, event_room.other)
    intent(event_room, event_room.third)
    event_room.collect()
    assert event_room.events("overlap") == []


def test_a_conflict_fires_again_after_clearing_and_survives_a_restart(event_room):
    key = (event_room.log.room, REPO)
    found = warning(event_room, None)[REPO]

    def pass_with(warnings: dict) -> int:
        event_room.warnings = warnings
        event_room.now += 1
        event_room.collect()
        return len(event_room.events("conflict"))

    assert pass_with({key: found}) == 1
    event_room.store.close()
    event_room.open_feed()
    assert pass_with({}) == 1  # not checked yet: nothing changes
    assert pass_with({key: found}) == 1
    assert pass_with({key: ()}) == 1
    assert pass_with({key: found}) == 2

    stranger = SimpleNamespace(pub="12" * 32)  # in none of the log's lists
    assert pass_with({key: warning(event_room, stranger)[REPO]}) == 3
    seen = [(e["who"], e["data"]["with_main"]) for e in event_room.events("conflict")]
    assert seen == [(None, True), (None, True), (None, False)]
