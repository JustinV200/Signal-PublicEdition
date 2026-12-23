"""The loosen/tighten classifier: the security boundary of the rules editor."""

from dataclasses import replace

import pytest

from browser_tool.rules import STRICT_RULES, Rules, diff_rules, is_loosening

BASE = replace(
    STRICT_RULES,
    allow=("a.com",),
    deny=("bad.com",),
    patterns=("cancel",),
    no_confirm_origins=("https://x.com",),
)
ALL_SITES = replace(BASE, allow_all=True)


@pytest.mark.parametrize(
    ("old", "new", "is_looser"),
    [
        (BASE, replace(BASE, allow=("a.com", "b.com")), True),
        (BASE, replace(BASE, allow=()), False),
        # A wildcard is a different, wider entry: swapping to it lets more through.
        (BASE, replace(BASE, allow=("*.a.com",)), True),
        (BASE, replace(BASE, deny=("*.bad.com",)), True),
        (BASE, replace(BASE, deny=()), True),
        (BASE, replace(BASE, deny=("bad.com", "worse.com")), False),
        (BASE, ALL_SITES, True),
        (ALL_SITES, BASE, False),
        (BASE, replace(BASE, always_confirm=("send", "delete")), True),
        (replace(BASE, always_confirm=("send",)), BASE, False),
        (BASE, replace(BASE, patterns=()), True),
        (BASE, replace(BASE, patterns=("cancel", "buy")), False),
        # An edited pattern is a removal plus an addition, so it is looser.
        (BASE, replace(BASE, patterns=("cancel now",)), True),
        (BASE, replace(BASE, no_confirm_origins=("https://x.com", "https://y.com")), True),
        (BASE, replace(BASE, no_confirm_origins=()), False),
        # The wait is neutral either way: an unanswered dialog always denies.
        (BASE, replace(BASE, confirm_timeout_s=600), False),
        (BASE, replace(BASE, confirm_timeout_s=10), False),
        # Adding a site counts as looser even while every site is allowed.
        (ALL_SITES, replace(ALL_SITES, allow=("a.com", "b.com")), True),
        (BASE, BASE, False),
    ],
)
def test_each_change_is_classified(old: Rules, new: Rules, is_looser: bool) -> None:
    assert is_loosening(diff_rules(old, new)) is is_looser


def test_mixed_save_is_looser_and_lists_every_change() -> None:
    new = replace(
        BASE, allow=("a.com", "b.com"), deny=("bad.com", "worse.com"), confirm_timeout_s=60
    )

    changes = diff_rules(BASE, new)

    assert is_loosening(changes)
    assert [(c.field, c.value, c.is_looser) for c in changes] == [
        ("allow", "b.com", True),
        ("deny", "worse.com", False),
        ("confirm_timeout_s", 60, False),
    ]
