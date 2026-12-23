"""The pre-join summary: labels, what each mode shows, and its hash."""

import base64

import pytest
from fakes.join_steps import approve, confirm, new_room, pair

from signal_rooms.membership.entry_signer import sign_and_append
from signal_rooms.membership.join import build_summary
from signal_rooms.membership.join.summary import KnownPeople, label, names_from_log
from signal_rooms.membership.join.summary.texts import payer_text

KEY, OTHER = "aa" * 32, "bb" * 32
ME = "cc" * 32
KNOWN = KnownPeople({KEY: ("Lab", "Sam")}, {"sam": {KEY}})
KNOWN_NO_NAME = KnownPeople({KEY: ("Lab", None)}, {})


@pytest.mark.parametrize(
    ("key", "name", "known", "expected"),
    [
        (ME, "Me", KNOWN, ("you", "you")),
        (KEY, "Sam", KNOWN, ("known", "known: you share Lab (as Sam)")),
        (KEY, "Samuel", KNOWN_NO_NAME, ("known", "known: you share Lab")),
        (OTHER, "SAM", KNOWN, ("different_key", "Not the SAM you know: different key")),
        (OTHER, "Pat", KNOWN, ("new", "new to you")),
        (OTHER, None, KNOWN, ("new", "new to you")),
    ],
)
def test_labels_table(key, name, known, expected):
    assert label(key, name, ME, known) == expected


@pytest.mark.parametrize(
    ("known_as", "name", "kind"),
    [
        ("Sam Lee", "sam\u00a0  LEE ", "different_key"),
        ("Sam Lee", "S\u200ba\u3164m\ufe0f \u034fLee", "different_key"),
        ("Sam\u2063 Lee", "\uff33am Lee", "different_key"),  # both sides; fullwidth S
        ("Sam Lee", "Sam Lee\u2800", "different_key"),  # the blank Braille pattern
        ("\u3164", "\u115f", "new"),  # nothing to see on either side: no name at all
    ],
)
def test_names_are_compared_as_they_show(known_as, name, kind):
    known = KnownPeople()
    known.add_name(known_as, KEY)
    assert label(OTHER, name, ME, known)[0] == kind


PEOPLE = [{"key": f"{n:064x}", "name": f"P{n}", "fingerprint": f"F{n}"} for n in range(12)]
EVERYONE = [p["key"] for p in PEOPLE]
K0, K1, GONE = EVERYONE[0], EVERYONE[1], "ff" * 32


@pytest.mark.parametrize(
    ("include", "exclude", "text"),
    [
        ([], [GONE], "Each asker's own machine"),
        (
            [K0, K1, GONE],
            [K1],
            "Only on the machines of P0 (F0). Anyone else's asks run on one of theirs, "
            "if they agree to it",
        ),
        (
            [],
            [K1],
            "Each asker's own machine, except P1 (F1), whose asks run on another member's "
            "machine if they agree to it",
        ),
        ([K0, GONE], [K0], "Nobody's machine: the room's agent can't run"),
        (
            EVERYONE,
            [],
            "Only on the machines of "
            + ", ".join(f"P{n} (F{n})" for n in range(10))
            + " and 2 more. Anyone else's asks run on one of theirs, if they agree to it",
        ),
        (
            [ME],
            [],
            "Only on yours. Everyone else's asks run on your machine too, if you agree to it",
        ),
        (
            [K0, ME],
            [],
            "Only on the machines of P0 (F0) and yours. Anyone else's asks run on one of these, "
            "if its owner agrees to it",
        ),
        (
            [],
            [ME],
            "Each asker's own machine, except yours: your asks run on another member's machine "
            "if they agree to it",
        ),
        (
            [],
            [K1, ME],
            "Each asker's own machine, except P1 (F1) and yours: those asks run on another "
            "member's machine if they agree to it",
        ),
        ([], [ME, *EVERYONE], "Nobody's machine: the room's agent can't run"),
    ],
)
def test_the_payer_text_says_who_is_left_out(include, exclude, text):
    payer = {"runs_on": "asker", "member": None, "include": include, "exclude": exclude}
    assert payer_text(payer, None, PEOPLE, ME) == text


def test_the_payer_text_says_when_only_the_joiners_machine_is_left():
    payer = {"runs_on": "asker", "exclude": [K0, K1]}
    assert payer_text(payer, None, PEOPLE[:2], ME) == (
        "Each asker's own machine, except P0 (F0), P1 (F1), whose asks may run on yours if you "
        "agree to it"
    )


@pytest.mark.parametrize(
    ("mode", "folder", "agent", "warning"),
    [
        ("full_trust", True, True, True),
        ("secure", False, True, False),
        ("read_only_agent", False, True, False),
        ("chat_only", False, False, False),
    ],
)
def test_summary_contents(join_cluster, mode, folder, agent, warning):
    cluster = join_cluster("a")
    room, _ = new_room(cluster, mode)
    summary = build_summary(cluster["a"].deps, room)
    assert summary["mode"] == mode and summary["mode_line"]
    assert summary["allows"]["shared_folder"] is folder
    assert summary["allows"]["room_agent"] is agent
    assert bool(summary["full_trust_warning"]) is warning
    assert summary["payer"]["text"] == "Each asker's own machine"
    assert summary["ip_notice"] and summary["join_report"]["opt_in_ticked"] == []
    [owner] = summary["members"]
    assert (owner["role"], owner["name"], owner["label"]) == ("owner", "a", "you")


def test_a_dropped_join_request_cannot_rename_a_member(join_cluster):
    cluster = join_cluster("ab")
    room, code = new_room(cluster)
    pair(cluster, "b", code)
    confirm(cluster, "b", room)
    approve(cluster, "a", room, cluster["b"])
    node, deps = cluster["b"], cluster["b"].deps
    fields = {  # a second request from a member: the rules drop it
        "endpoint": node.node, "name": "Mallory", "summary": "00" * 32, "via": "00" * 32,
        "mode": "full_trust",
        "pass_sig": base64.b64encode(bytes(64)).decode(),
    }  # fmt: skip
    sign_and_append(deps.engine, deps.identity, room, "join_request", fields, 1, precheck=False)
    assert names_from_log(deps.engine.rooms.get(room))[node.key] == "b"


def test_summary_hash_changes_with_members(join_cluster):
    cluster = join_cluster("ab")
    room, code = new_room(cluster)
    before = build_summary(cluster["a"].deps, room)["hash"]
    assert build_summary(cluster["a"].deps, room)["hash"] == before
    pair(cluster, "b", code)
    confirm(cluster, "b", room)
    approve(cluster, "a", room, cluster["b"])
    assert build_summary(cluster["a"].deps, room)["hash"] != before
