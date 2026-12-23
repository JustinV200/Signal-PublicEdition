"""The feed's database: each key once, numbers never reused, trimming, a broken file set aside."""

import random

import pytest

from signal_rooms.events.model import BULK_KINDS, KINDS, Found
from signal_rooms.events.store import (
    BRIEF_DONE,
    BRIEF_NONE,
    BRIEF_PENDING,
    EventStore,
    Limits,
    Query,
    Row,
    open_database,
)

ROOM, QUIET = "ab" * 32, "cd" * 32


def row(key: str, kind: str = "kick", brief: int = BRIEF_NONE) -> Row:
    return Row(Found(key, kind, None, 1, {}), "events", brief)


@pytest.fixture
def make_store(tmp_path):
    made = []

    def make(**limits) -> EventStore:
        made.append(EventStore(open_database(tmp_path / "events.db"), Limits(**limits)))
        return made[-1]

    yield make
    for store in made:
        store.close()


def test_a_key_makes_one_event_and_numbers_survive_a_trim(make_store):
    store = make_store(group=2)
    assert store.add(ROOM, [row("a"), row("a"), row("b")], 10) == 2
    assert store.add(ROOM, [row("c")], 10) == 1  # trims the first
    assert store.add(ROOM, [row("a")], 10) == 0  # its key is still known
    store.add(ROOM, [row("quiet")], 10, silent={"quiet"})
    store.add(ROOM, [row("d")], 10)
    assert [e.seq for e in store.read(Query(None, 10)).events] == [3, 4]
    assert store.read(Query(1, 10)).reset is True  # older than the oldest kept row


def test_a_trimmed_conflicts_key_is_not_kept(make_store):
    store = make_store(group=1)
    store.add(ROOM, [row("conflict:a", "conflict")], 10)
    store.add(ROOM, [row("conflict:b", "conflict")], 10)
    assert store.add(ROOM, [row("conflict:a", "conflict")], 10) == 1


def test_a_members_flood_costs_only_its_own_kind_and_room(make_store):
    store = make_store(events=20, group=6, pending=2)
    rare = ["join_request", "kick", "warning", "share_waiting"]
    store.add(ROOM, [row(kind, kind) for kind in rare], 10)
    store.add(ROOM, [row("wait", "file_shared", BRIEF_PENDING)], 10)
    start = store.head()
    store.add(QUIET, [row(f"q{n}", "message") for n in range(3)], 10)
    for kind in sorted(BULK_KINDS - {"message"}):
        store.add(ROOM, [row(f"{kind}{n}", kind, BRIEF_PENDING) for n in range(20)], 10)
        assert len(store.pending_brief(100)) <= 2 * 4  # a full queue takes no more
    kept = store.read(Query(None, 100)).events
    assert [e.kind for e in kept[:5]] == [*rare, "file_shared"]  # the last still waits
    # The quiet room is under its share, so it keeps its rows and a poll of it misses nothing.
    page = store.read(Query(start, 2, QUIET))
    assert (len(page.events), page.more, page.reset) == (2, True, False)
    assert store.read(Query(start, 2, ROOM, ["kick"])).reset is False
    assert store.read(Query(start, 2, ROOM)).reset is True


@pytest.mark.parametrize(
    ("stored", "limit", "since", "more"),
    [(3, 2, None, True), (3, 3, None, False), (3, 2, 999, True)],  # the last is a reset
)
def test_a_newest_page_says_when_older_rows_were_left_out(make_store, stored, limit, since, more):
    store = make_store()
    store.add(ROOM, [row(str(n)) for n in range(stored)], 10)
    page = store.read(Query(since, limit))
    assert (page.more, page.cursor) == (more, store.head())


def test_random_floods_never_hide_a_loss_from_a_poller(make_store):
    """Each poll returns every matching stored row in order, or resets when one was trimmed."""
    rng = random.Random(29)
    rooms = [ROOM, QUIET, "ef" * 32]
    store = make_store(events=30, group=9, pending=3)
    ever: dict[int, tuple[str, str]] = {}  # every number given out -> (room, kind)
    pollers = [
        {"room": rng.choice([None, *rooms]), "kinds": rng.sample(KINDS, rng.randint(0, 3)), "at": 0}
        for _ in range(12)
    ]
    resets = 0
    for step in range(600):
        room, kind = rng.choice(rooms), rng.choice(KINDS)
        brief = rng.choice([BRIEF_NONE, BRIEF_PENDING])
        posts = [row(f"{step}-{n}", kind, brief) for n in range(rng.choice([1, 1, 2, 15]))]
        waiting = {event.seq for event in store.pending_brief(1000)}
        before = store.head()
        store.add(room, posts, step)
        ever.update({seq: (room, kind) for seq in range(before + 1, store.head() + 1)})
        stored = [event.seq for event in store.read(Query(None, 10_000)).events]
        assert waiting <= set(stored)
        bulk = sum(ever[seq][1] in BULK_KINDS for seq in stored)
        assert bulk <= 30 + len(store.pending_brief(1000))
        for event in store.pending_brief(rng.choice([0, 0, 2, 20])):
            store.brief_result(event, BRIEF_DONE)

        poller = rng.choice(pollers)
        page = store.read(Query(poller["at"], 4, poller["room"], poller["kinds"]))
        matching = [
            seq
            for seq, (in_room, of_kind) in ever.items()
            if seq > poller["at"]
            and poller["room"] in (None, in_room)
            and (not poller["kinds"] or of_kind in poller["kinds"])
        ]
        assert page.reset == (not set(matching) <= set(stored))
        if page.reset:
            kept = [
                seq
                for seq in stored
                if poller["room"] in (None, ever[seq][0])
                and (not poller["kinds"] or ever[seq][1] in poller["kinds"])
            ]
            assert page.more == (len(kept) > 4)
        else:
            assert [event.seq for event in page.events] == matching[:4]
            assert page.more == (len(matching) > 4)
        poller["at"], resets = page.cursor, resets + page.reset
    assert 0 < resets < 300  # both outcomes were exercised


def test_a_corrupt_file_is_moved_aside_for_a_new_feed(tmp_path):
    path = tmp_path / "events.db"
    first = EventStore(open_database(path))
    old_feed = first.feed_id()
    first.close()
    path.write_bytes(b"not a database, " * 100)
    second = EventStore(open_database(path))
    assert second.feed_id() != old_feed
    assert list(tmp_path.glob("events.db.bad-*"))
    second.close()
