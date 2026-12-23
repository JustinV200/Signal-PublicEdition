"""A new random password for a throwaway job-site account (account.ps1's rules)."""

import secrets

LENGTH = 20
# Look-alike characters left out; symbols most sign-up forms accept.
CHARACTER_SETS = (
    "abcdefghijkmnopqrstuvwxyz",
    "ABCDEFGHJKLMNPQRSTUVWXYZ",
    "23456789",
    "!@#$%^*-_=+?",
)


def new_password() -> str:
    """20 characters from the OS random generator, with every character set present."""
    alphabet = "".join(CHARACTER_SETS)
    while True:
        password = "".join(secrets.choice(alphabet) for _ in range(LENGTH))
        if all(any(char in chars for char in password) for chars in CHARACTER_SETS):
            return password
