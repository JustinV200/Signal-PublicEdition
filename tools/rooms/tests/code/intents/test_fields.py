"""parse_intent: valid starts and ends pass; hostile or malformed fields are refused whole."""

import pytest

from signal_rooms.code.intents import Intent, IntentEnd, IntentError, IntentRecord, parse_intent

REPO = "a" * 16
START = {"intent": "start", "repo": REPO, "branch": "main", "paths": ["src/a.py"], "task": "fix"}


def _parse(**changes):
    fields = {**START, **changes}
    fields = {key: value for key, value in fields.items() if value is not None}
    return parse_intent(IntentRecord("aa" * 32, "bb" * 32, 1, fields))


@pytest.mark.parametrize(
    ("changes", "kind"),
    [
        ({}, Intent),
        ({"paths": ["src/"]}, Intent),
        ({"paths": ["../x"]}, IntentError),
        ({"paths": ["/abs"]}, IntentError),
        ({"paths": [r"a\b"]}, IntentError),
        ({"paths": [".git/config"]}, IntentError),
        ({"paths": ["C:x"]}, IntentError),
        ({"paths": ["src", "src/"]}, IntentError),
        ({"paths": ["SRC/a", "src/a"]}, IntentError),
        ({"paths": []}, IntentError),
        ({"paths": [f"f{i}" for i in range(65)]}, IntentError),
        ({"task": "a\x1b[31m"}, IntentError),
        ({"extra": "x"}, IntentError),
        ({"repo": "abc"}, IntentError),
        ({"branch": "a..b"}, IntentError),
        ({"task": None}, IntentError),
    ],
)
def test_parse_table(changes, kind):
    if kind is IntentError:
        with pytest.raises(IntentError):
            _parse(**changes)
        return
    intent = _parse(**changes)
    assert isinstance(intent, kind)
    assert all(not path.endswith("/") for path in intent.paths)


def test_parse_end():
    end = parse_intent(IntentRecord("aa" * 32, "cc" * 32, 2, {"intent": "end", "start": "bb" * 32}))
    assert end == IntentEnd("aa" * 32, "cc" * 32, 2, "bb" * 32)
