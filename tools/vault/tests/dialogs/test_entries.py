"""The login window's pure helpers: password generation and the two-entry check."""

import pytest

from vault.dialogs.entries import SYMBOLS, entries_error, generate_password


def test_generated_passwords_mix_every_class_and_differ():
    first, second = generate_password(), generate_password()

    assert len(first) == 20 and first != second
    assert any(c.islower() for c in first) and any(c.isupper() for c in first)
    assert any(c.isdigit() for c in first) and any(c in SYMBOLS for c in first)


@pytest.mark.parametrize(
    ("password", "again", "expected"),
    [
        ("", "", "Type the password."),
        ("a", "b", "The two passwords don't match."),
        ("a", "a", None),
    ],
)
def test_entries_error(password, again, expected):
    assert entries_error(password, again) == expected
