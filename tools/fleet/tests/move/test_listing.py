"""The listing's digest and its trip over the wire, with every shape filled in."""

import json
from dataclasses import replace

from signal_fleet.link.wire import decode, encode
from signal_fleet.move import (
    Branch,
    Checkout,
    Entry,
    Listing,
    Note,
    Remote,
    RepoInfo,
    Roots,
    Stash,
)

MAIN = Checkout("/made-up/Signal", "main", "a" * 40, None, False)
LINKED = replace(MAIN, path="/made-up/wt", branch=None, dirty="b" * 40, had_staged=True)
REPO = RepoInfo(
    "signal",
    MAIN,
    (LINKED,),
    (Branch("main", "a" * 40, "origin", "refs/heads/main"), Branch("x", "c" * 40, None, None)),
    {"v1": "d" * 40},
    (Stash("e" * 40, "WIP on main: \udcff"),),
    (Remote("origin", "https://example.invalid/r.git"),),
    "scratch/\n",
)
LISTING = Listing(
    (Entry("signal", ".env", 3, 5, False),),
    (REPO,),
    Roots("linux", "/made-up/Signal", "/made-up", {"claude": "/made-up/.claude"}),
    (Note("not-going:x", "x stays: 1 MB", None),),
)


def test_digest_ignores_notes():
    louder = replace(LISTING, notes=(Note("not-going:x", "x stays: 2 MB", "du x"),))
    assert louder.digest() == LISTING.digest()
    assert replace(LISTING, repos=()).digest() != LISTING.digest()


def test_every_shape_survives_the_wire():
    assert decode(Listing, json.loads(json.dumps(encode(LISTING)))) == LISTING
