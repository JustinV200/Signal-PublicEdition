"""What a person approves is told whole or can't be used, whatever changes in the reply.

Every value of random honest replies is replaced by each of VALUES, one at a time. The test knows
nothing of the rule (`shapes/told.py`): it walks the reply and looks for the value in the page's
JSON.
"""

import copy
import random
from collections import Counter

import pytest
from fakes import rooms_honest as honest

from signal_console.rooms import shapes

SEEDS = range(12)
GONE = object()
NOTHING = (
    None,
    "",
    "  ",
    "\u200b",
    "\ue000",
    "\u3164",
    "\u2800",
    [],
    {},
)  # what reads as nothing on the page
VALUES = (
    *(GONE, *NOTHING, True, False, 1, 1.0, 7.5, -1, 1234),
    *("Something else", "ab" * 32, "a\u202eb", "x" * 5000, [""], [7], ["Something else"]),
)
# kind -> (random honest reply, its shape, whether the page can use it)
KINDS = {
    "summary": (honest.summary, shapes.room_summary, lambda page: page["hash"] != ""),
    "review": (
        honest.review,
        lambda raw: shapes.skill_review(raw, "Website project"),
        lambda page: page["digest"] != "",
    ),
    "preview": (
        honest.preview,
        lambda raw: shapes.action_preview(raw, {}),
        lambda page: page["allowed"] is not False,
    ),
}
# Not shown on purpose. A new field in `rooms_honest` fails here until the page tells it or it's
# added to this list.
NOT_SHOWN = {
    *("summary.join_report.opt_in_ticked", "review.files.author", "review.files.note"),
    *(f"preview.voids.{name}" for name in ("seq", "parent", "index", "reason", "depends")),
}
# Where "nothing" is honest: no name given, no reason, checked later, a blank file.
MAY_BE_NOTHING = {
    *("summary.name", "summary.members.name", "summary.payer.member.name", "review.files.text"),
    *("preview.allowed", "preview.reason", "preview.fingerprint"),
}
MAY_HAVE_NO_ITEMS = {"preview.lines", "preview.voids"}


def _places(value, path=()):
    """(path, value) of everything in a reply, and one free place at the end of each list."""
    children = value.items() if isinstance(value, dict) else enumerate([*value, GONE])
    for key, child in children:
        yield (*path, key), child
        if isinstance(child, dict | list):
            yield from _places(child, (*path, key))


def _with(raw, path, value):
    changed = copy.deepcopy(raw)
    target = changed
    for key in path[:-1]:
        target = target[key]
    if value is GONE:
        del target[path[-1]]
    elif isinstance(target, list) and path[-1] == len(target):
        target.append(value)
    else:
        target[path[-1]] = value
    return changed


def _leaves(page):
    """How often each single value is in the page's JSON; 1, 1.0 and True count apart."""
    return Counter(repr(v) for _, v in _places(page) if not isinstance(v, dict | list))


def _is_told(name, old, new, gained):
    """Whether the page may be used with `new` in place of `old`; `gained` is what it now says."""
    if isinstance(new, list) and new:
        return all(_is_told("", GONE, item, gained) for item in new)
    if new in NOTHING:
        return old is None or name in (MAY_HAVE_NO_ITEMS if new == [] else MAY_BE_NOTHING)
    return (
        repr(shapes.iso(new) if name == "preview.voids.ts" and type(new) is int else new) in gained
    )


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("seed", SEEDS)
def test_any_one_change_shows_or_cant_be_used(kind, seed):
    build, shape, is_usable = KINDS[kind]
    raw = build(random.Random(seed), seed)
    good = shape(raw)
    assert is_usable(good), raw
    for path, old in _places(raw):
        name = ".".join((kind, *(key for key in path if isinstance(key, str))))
        if name in NOT_SHOWN:
            continue
        for new in VALUES:
            if new is old or (type(new) is type(old) and new == old):
                continue
            page = shape(_with(raw, path, new))
            if not is_usable(page):
                continue
            where = (path, old, "gone" if new is GONE else new)
            if new is GONE:  # a shorter list may show as one, but a review says how many files
                is_shorter = isinstance(path[-1], int) and name != "review.files" and page != good
                assert is_shorter, where
            else:
                assert _is_told(name, old, new, _leaves(page) - _leaves(good)), where


@pytest.mark.parametrize("kind", KINDS)
def test_a_field_we_have_no_words_for_blocks_at_every_level(kind):
    build, shape, is_usable = KINDS[kind]
    for seed in SEEDS:
        raw = build(random.Random(seed), seed)
        objects = [(), *(path for path, value in _places(raw) if isinstance(value, dict))]
        for path in objects:
            for value in (True, False, None):  # by its presence, on or not
                assert not is_usable(shape(_with(raw, (*path, "new_field"), value))), (seed, path)
