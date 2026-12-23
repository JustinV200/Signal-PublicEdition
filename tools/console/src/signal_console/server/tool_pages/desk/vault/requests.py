"""Checks the Vault page's request bodies before any `vault dialog` process starts.

The page never sends a username or password: they are typed into the vault's own window. A body
with a secret-looking key is refused first, so a bug or a hostile page can't push one through.
"""

import re
from dataclasses import dataclass
from typing import Any

from signal_console.server.tool_pages.desk.vault.origins import canonical_origin
from signal_console.server.tool_pages.desk.vault.store import ID_PATTERN, MAX_NAME_CHARS

SECRET_KEY_PATTERN = re.compile(r"pass|pwd|secret|user|login|token|otp|pin|key|cred", re.IGNORECASE)
NEVER_SENT_WORDS = (
    "the page never sends a username or password: type them in the vault's own window on this PC"
)
MAX_ORIGINS = 10
CONFIRMS = ("always", "never")
LOGIN_KEYS = frozenset({"name", "id", "origins", "confirm"})
ID_KEYS = frozenset({"id"})
ID_WORDS = "id must be 1-64 of a-z, 0-9, _ or -, starting with a letter or digit"
NAME_WORDS = "name must be 1-100 characters with no control characters"


@dataclass(frozen=True)
class LoginFields:
    """A checked add or edit body."""

    credential_id: str
    name: str
    origins: tuple[str, ...]
    confirm: str


def _check_keys(body: dict[str, Any], allowed: frozenset[str]) -> None:
    """Secret-looking keys first, then unknown and missing ones. Raises ValueError."""
    if any(SECRET_KEY_PATTERN.search(key) for key in body):
        raise ValueError(NEVER_SENT_WORDS)
    for key in body:
        if key not in allowed:
            raise ValueError(f"unknown field {key}")
    missing = sorted(allowed - body.keys())
    if missing:
        raise ValueError(f"{missing[0]} is missing")


def _check_id(value: Any) -> str:
    if not isinstance(value, str) or not ID_PATTERN.fullmatch(value):
        raise ValueError(ID_WORDS)
    return value


def _check_name(value: Any) -> str:
    name = value.strip() if isinstance(value, str) else ""
    if not 1 <= len(name) <= MAX_NAME_CHARS or not name.isprintable():
        raise ValueError(NAME_WORDS)
    return name


def _check_origins(value: Any) -> tuple[str, ...]:
    """Each origin checked, then de-duplicated in order."""
    is_list = isinstance(value, list)
    if (
        not is_list
        or not 1 <= len(value) <= MAX_ORIGINS
        or not all(isinstance(o, str) for o in value)
    ):
        raise ValueError(f"add 1 to {MAX_ORIGINS} site origins")
    return tuple(dict.fromkeys(canonical_origin(item) for item in value))


def check_login_body(body: dict[str, Any]) -> LoginFields:
    """The fields of an add or edit body `{name, id, origins, confirm}`.

    Raises:
        ValueError: The words to show for the first thing wrong.
    """
    _check_keys(body, LOGIN_KEYS)
    credential_id = _check_id(body["id"])
    name = _check_name(body["name"])
    origins = _check_origins(body["origins"])
    if body["confirm"] not in CONFIRMS:
        raise ValueError("confirm must be always or never")
    return LoginFields(credential_id, name, origins, body["confirm"])


def check_id_body(body: dict[str, Any]) -> str:
    """The id of a password or remove body `{id}`.

    Raises:
        ValueError: The words to show for the first thing wrong.
    """
    _check_keys(body, ID_KEYS)
    return _check_id(body["id"])
