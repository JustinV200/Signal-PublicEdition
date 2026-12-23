"""short_title: plan noise dropped, long lines cut at a clause break, short ones kept."""

import pytest

from whiteboard.todo.view import short_title


@pytest.mark.parametrize(
    ("text", "title"),
    [
        # Source tag and long tail dropped; cut at the first comma.
        (
            "Draft 2 of the garden plan, share it in the shared folder (site)",
            "Draft 2 of the garden plan",
        ),
        # Short enough after the tag goes: the colon stays.
        ("T25 Kitchen: Repainting Part 2 (mail)", "T25 Kitchen: Repainting Part 2"),
        # A long file list in parentheses goes wherever it sits.
        (
            "Box 3 of the old photo prints (beach, hills, .raw files), scan them at home",
            "Box 3 of the old photo prints",
        ),
        (
            "6. Club Spring Show Demo Recording: slides + live walkthrough, team notes",
            "6. Club Spring Show Demo Recording",
        ),
        # Several trailing notes and tags.
        (
            "Passport Forms and Travel Notes (confirmed by email 2026-10-20) (mail)",
            "Passport Forms and Travel Notes",
        ),
        # A head under 20 characters isn't cut at its break: a later break that keeps
        # 20-40 is used, else a word cut with an ellipsis.
        (
            "Check B3, B5, B7, B9 in the tracker: not marked Completed (B9 was due 2026-10-16)",
            "Check B3, B5, B7, B9 in the tracker",
        ),
        (
            "Team outing: pick a venue with your group and add it to the shared sheet",
            "Team outing: pick a venue with your…",
        ),
        (
            "Visit 1, makeup booking moved to Wed 2026-10-14, Room 101 (mail)",
            "Visit 1, makeup booking moved to Wed…",
        ),
        # A short note that isn't a source tag stays; short text is untouched.
        ("Guest speaker at club (attend)", "Guest speaker at club (attend)"),
        ("Order 1, 20 pcs", "Order 1, 20 pcs"),
        # Struck-through done parts go; all struck leaves nothing.
        ("~~Recipe 1 video~~ done 2026-10-09. Visit 1 moved", "Visit 1 moved"),
        ("~~Renew library card~~ done 2026-10-22", ""),
    ],
)
def test_short_title(text: str, title: str) -> None:
    assert short_title(text) == title
