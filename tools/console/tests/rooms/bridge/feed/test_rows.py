"""The feed's activity rows: what they say and how many there can be, beside their notices."""

import random

import pytest
from fakes.rooms_bridge import deliver, feed_event
from fakes.rooms_samples import ROOM, SAM_KEY, admin_view

from signal_console.rooms.bridge.feed.event import activity_row, read_event
from signal_console.server.tool_pages.frame.activity import clean_text


async def test_a_notice_and_the_rows_say_what_happened(harness) -> None:
    conflict = feed_event("conflict", who=None, who_name=None, data={"shared": ["a.py", "b\n.py"]})
    kick = feed_event("kick", data={"is_me": True, "by": SAM_KEY})
    blanked = feed_event("overlap", data={"shared": [], "text": "", "withdrawn": True})
    await deliver(harness, blanked, conflict, kick)  # a blanked one doesn't stop the feed

    assert harness.rows == [
        ("conflict", "! conflict: you and main on a.py, b .py"),
        ("kicked", "you were kicked from Website project"),
    ]
    assert harness.said("room.notice")[0] == {
        "room": ROOM,
        "roomName": "Website project",
        "kind": "conflict",
        "who": None,
        "whoKey": "",
        "thread": None,
        "at": "1970-01-01T00:00:05.000+00:00",
        "text": "",
        "paths": ["a.py", "b\n.py"],
        "morePaths": False,
        "withMain": None,
        "isMe": False,
    }
    assert harness.said("room.changed") == [
        {"room": ROOM, "parts": ["list", "head", "members", "settings", "code", "thread"]}
    ]


LONG = [letter * 85 for letter in "abcd"]
HOSTILE = ["src/" + "a" * 200, "src/auth/login.py", "src/" + "z" * 200]
FIVE = ["a", "b", "c", "d", "e"]


@pytest.mark.parametrize(
    ("paths", "shown"),
    [
        (LONG, ", ".join(LONG[:3]) + " and more"),  # the fourth doesn't fit
        (HOSTILE, ", ".join(HOSTILE[:2]) + " and more"),
        (FIVE, "a, b, c, d, e"),
    ],
    ids=["four-long", "one-hidden-between-two-long", "five-short"],
)
async def test_a_row_names_whole_paths_and_says_when_one_is_left_out(harness, paths, shown) -> None:
    await deliver(harness, feed_event("overlap", data={"shared": paths, "truncated": False}))

    assert harness.rows == [("overlap", f"! overlap: you and Sam on {shown}")]


@pytest.mark.parametrize("seed", range(5))
def test_no_path_leaves_a_row_without_a_word(seed) -> None:
    chance = random.Random(seed)
    for _ in range(200):
        lengths = [(1, 20), (40, 100), (150, 400)]
        paths = [
            f"{n}/" + "p" * chance.randint(*chance.choice(lengths))
            for n in range(chance.randint(1, 8))
        ]
        cut = chance.random() < 0.3
        event = read_event(
            feed_event(
                chance.choice(["overlap", "conflict"]),
                who_name="n" * chance.randint(1, 80),
                data={"shared": paths, "truncated": cut},
            )
        )
        _, row = activity_row(event)

        assert clean_text(row) == row, (seed, paths)  # the log won't cut it again
        listed = row.split(" on ", 1)[1]
        said_more = listed.endswith(" and more")
        items = listed.removesuffix(" and more").split(", ")
        assert said_more == (cut or len(items) < len(paths)), (seed, paths, row)
        if "\u2026" in listed:  # only ever inside a lone first path
            assert len(items) == 1 and items[0].startswith("0/p"), (seed, paths, row)
        else:
            assert items == paths[: len(items)], (seed, paths, row)


async def test_each_kind_of_row_has_an_hourly_limit_and_kicks_have_none(harness) -> None:
    flood = [feed_event("join_request") for _ in range(30)]
    shares = [feed_event("file_shared", data={"path": f"f{n}", "agent": "a"}) for n in range(60)]
    kicks = [feed_event("kick") for _ in range(25)]
    pages: list[list] = [[*flood, *shares, *kicks], [*flood, feed_event("kick")], flood]
    harness.client.answers.update(
        {
            "/events/list": lambda body: (
                {"events": pages.pop(0), "cursor": f"1.{4 - len(pages)}"}
                if "since" in body
                else {"events": [], "cursor": "1.1"}
            ),
            "/admin/view": admin_view(),
        }
    )
    harness.viewers = False
    await harness.at(0)

    await harness.at(30)
    texts = [text for kind, text in harness.rows if kind == "asked"]
    assert (len(texts), texts[-1]) == (21, "more changes in rooms")
    assert [kind for kind, _ in harness.rows].count("shared") == 21
    assert [kind for kind, _ in harness.rows].count("kicked") == 25
    assert len(harness.said("room.notice")) == 20  # notices have their own limit

    harness.forget()
    await harness.at(60)  # the same hour: only the kick gets a row
    assert [kind for kind, _ in harness.rows] == ["kicked"]
    assert harness.said("room.changed") != []

    harness.forget()
    await harness.at(30 + 3600)
    assert len(harness.rows) == 21
