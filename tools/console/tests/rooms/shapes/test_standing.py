"""The room's standing: each state, which wins, and where a link is read from."""

import itertools

import pytest
from fakes import rooms_samples as sample

from signal_console.rooms import shapes

NORMAL = {"state": "normal"}
NO_LINK = {"state": "no_link", "lastSynced": "2025-12-21T19:00:00.000+00:00"}
ROW = sample.sync_status()["rooms"][0]
DOWN = {**ROW, "peers": [{**peer, "online": False} for peer in ROW["peers"]]}
ALONE = sample.admin_view(members=[sample.member(sample.OWN_KEY, "owner")])
PRESENT = sample.presence_view()
NOBODY = sample.presence_view(members=[{"key": sample.OWN_KEY, "you": True, "online": True}])
REMOVED = {"state": "removed", "at": None}
ENDED = {"state": "ended", "at": None}
LEFT = {"state": "left"}
UNKNOWN = {"state": "unknown"}


ONLY_ME = {"members": [{"key": sample.OWN_KEY, "you": True, "online": True}]}


@pytest.mark.parametrize(
    ("index", "view", "row", "presence", "expected"),
    [
        ("member", sample.admin_view(), ROW, None, NORMAL),
        ("removed", sample.admin_view(ended=True), DOWN, None, LEFT),
        ("removed", None, None, None, LEFT),
        ("member", sample.admin_view(own_status="out"), ROW, None, UNKNOWN),  # Amendment 51
        ("member", sample.admin_view(own_status="out", ended=True), ROW, None, ENDED),
        ("removed", None, {**ROW, "own_status": "kicked"}, None, REMOVED),
        ("member", sample.admin_view(own_status="kicked"), ROW, None, REMOVED),
        ("ended", sample.admin_view(), DOWN, None, ENDED),
        ("member", sample.admin_view(ended=True), DOWN, None, ENDED),
        ("member", sample.admin_view(), DOWN, PRESENT, NO_LINK),  # the sync row wins
        ("member", sample.admin_view(), None, PRESENT, NORMAL),
        ("member", sample.admin_view(), None, NOBODY, {**NO_LINK, "lastSynced": None}),
        ("member", sample.admin_view(), None, None, {**NO_LINK, "lastSynced": None}),
        ("member", ALONE, DOWN, None, NORMAL),
        ("member", sample.admin_view(), {**DOWN, "own_mode": "secure"}, None, NO_LINK),
        (
            "member",
            sample.admin_view(),
            {**ROW, "own_mode": "secure"},
            None,
            {"state": "below_mode", "yourMode": "secure"},
        ),
        ("member", None, None, None, UNKNOWN),
        ("member", None, None, ONLY_ME, UNKNOWN),
        ("member", None, ROW, PRESENT, UNKNOWN),  # a linked member doesn't make it fine
        ("member", sample.admin_view(own_status="pending"), ROW, None, UNKNOWN),  # asked again
        ("member", sample.admin_view(own_status="pending"), DOWN, None, UNKNOWN),
        ("member", sample.admin_view(own_status="new"), ROW, None, UNKNOWN),
        ("member", sample.admin_view(), {**ROW, "own_status": "pending"}, None, UNKNOWN),
        ("new", sample.admin_view(), ROW, None, UNKNOWN),
    ],
)
def test_standing(index, view, row, presence, expected):
    verdict = shapes.membership(*shapes.own_words(index, view, row))
    assert shapes.standing(verdict, view, row, presence) == expected


NO_ROW = sample.admin_view(members=[sample.member(sample.SAM_KEY, "owner")])


@pytest.mark.parametrize(
    ("entry", "view", "row", "words"),
    [
        ("member", sample.admin_view(), ROW, ("member", "member", "member")),
        ("member", None, None, ("member", None, None)),
        # Without a readable entry the view's `index_status` stands in.
        (None, sample.admin_view(index_status="ended"), None, ("ended", "member", None)),
        (None, sample.admin_view(index_status=None), None, (None, "member", None)),
        (None, None, ROW, (None, None, "member")),
        ("member", sample.admin_view(own_status=7), None, ("member", None, None)),
        ("member", sample.admin_view(ended="no"), None, ("member", None, None)),
        ("member", NO_ROW, None, ("member", None, None)),
        ("member", sample.admin_view(ended=True), None, ("member", "ended", None)),
        (
            "member",
            sample.admin_view(ended=True, own_status="out"),
            None,
            ("member", "ended", None),
        ),
        (
            "member",
            sample.admin_view(ended=True, own_status="kicked"),
            None,
            ("member", "kicked", None),
        ),
    ],
)
def test_own_words_give_no_word_that_cant_be_relied_on(entry, view, row, words):
    assert shapes.own_words(entry, view, row) == words


LISTED = ("member", "pending", "removed", "ended", "new", None)
OWN = ("member", "pending", "kicked", "out", "new", None)


@pytest.mark.parametrize(
    ("listed", "viewed", "synced"), list(itertools.product(LISTED, (*OWN, "ended"), OWN))
)
def test_membership_over_every_word(listed, viewed, synced):
    verdict = shapes.membership(listed, viewed, synced)
    said = {word for word in (listed, viewed, synced) if word is not None}
    # Member exactly when the list and the view both say it and the sync row takes nothing away.
    is_member = listed == viewed == "member" and synced in ("member", None)
    assert (verdict == "member") == is_member
    assert (verdict == "removed") == ("kicked" in said)
    assert (verdict == "left") == ("removed" in said and "kicked" not in said)
    is_over = bool(said & {"kicked", "removed"})
    assert (verdict == "ended") == ("ended" in said and not is_over)
    is_joining = "pending" in said and said <= {"member", "pending"}
    assert (verdict == "pending") == is_joining
    mixed = verdict == "pending" and "member" in said
    unsettled = verdict != "member" and (verdict == "unknown" or viewed == "member" or mixed)
    assert shapes.is_unsettled(listed, viewed, synced) == unsettled


@pytest.mark.parametrize("verdict", ["pending", "removed", "left", "ended", "unknown"])
def test_only_a_member_may_act_or_is_shown_in_more_than_chat_only(verdict):
    view = sample.admin_view()
    assert shapes.your_mode(view, ROW, verdict) == "chat_only"
    assert not any(shapes.room_can(view, verdict).values())
