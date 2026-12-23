"""warning_text names both sides (or main) and caps the paths at 10."""

import pytest

from signal_rooms.code.conflicts import ConflictWarning, warning_text

PATHS = tuple(f"f{n:02}.txt" for n in range(12))


@pytest.mark.parametrize(
    ("other", "who"),
    [("B", "Ann's and Bob's work would conflict"), (None, "Ann's work would conflict with main")],
)
def test_warning_text(other, who):
    text = warning_text(ConflictWarning("repo1", "A", other, PATHS), {"A": "Ann", "B": "Bob"}.get)

    assert text == f"Conflict in repo1: {who} in {', '.join(PATHS[:10])} and 2 more"
