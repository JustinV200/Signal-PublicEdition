"""overlaps and warning_text: prefix matching on whole segments, same repo and branch only."""

import pytest

from signal_rooms.code.intents import Intent, OverlapWarning, overlaps, warning_text

REPO = "a" * 16


def _intent(author, paths, repo=REPO, branch="main", hash_="h"):
    return Intent(author, hash_ + author, 1, repo, branch, tuple(paths), "task")


@pytest.mark.parametrize(
    ("mine", "theirs", "kwargs", "shared"),
    [
        (["src"], ["src/a.py"], {}, ("src/a.py",)),
        (["src/a.py"], ["src"], {}, ("src/a.py",)),
        (["src/a.py"], ["src/a.py"], {}, ("src/a.py",)),
        (["src/a"], ["src/ab"], {}, ()),
        (["SRC/X"], ["src/x"], {}, ("src/x",)),
        (["src"], ["src"], {"repo": "b" * 16}, ()),
        (["src"], ["src"], {"branch": "dev"}, ()),
    ],
)
def test_overlap_table(mine, theirs, kwargs, shared):
    new = _intent("b", mine)
    found = overlaps(new, [_intent("a", theirs, **kwargs)])
    assert [w.shared for w in found] == ([shared] if shared else [])


def test_same_author_never_overlaps():
    assert overlaps(_intent("a", ["src"], hash_="x"), [_intent("a", ["src"], hash_="y")]) == []


def test_warning_names_both_members_and_paths():
    new, other = _intent("b", ["src"]), _intent("a", [f"src/f{i:02}.py" for i in range(12)])
    (warning,) = overlaps(new, [other])
    text = warning_text(warning, {"a": "Ann", "b": "Ben"}.get)
    assert "Ann" in text and "Ben" in text and "and 2 more" in text
    assert text.count("src/f") == 10
    short = warning_text(OverlapWarning(new, other, ("src/x.py",)), {"a": "Ann", "b": "Ben"}.get)
    assert short.endswith("both touch src/x.py")
