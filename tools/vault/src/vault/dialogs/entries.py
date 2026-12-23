"""Pure helpers for the login window: password generation and the two-entry check."""

import secrets
import string

GENERATED_LENGTH = 20
SYMBOLS = "-_.!@#%^*"
_CLASSES = (string.ascii_lowercase, string.ascii_uppercase, string.digits, SYMBOLS)
_ALPHABET = "".join(_CLASSES)


def generate_password(length: int = GENERATED_LENGTH) -> str:
    """Return a random password with at least one lowercase, uppercase, digit and symbol.

    Draws with `secrets` and redraws until every class is present.
    """
    while True:
        candidate = "".join(secrets.choice(_ALPHABET) for _ in range(length))
        if all(any(char in group for char in candidate) for group in _CLASSES):
            return candidate


def entries_error(password: str, again: str) -> str | None:
    """Return the words shown in the window for a bad pair of entries, or None when fine."""
    if not password:
        return "Type the password."
    if password != again:
        return "The two passwords don't match."
    return None
