"""Secret: a string wrapper that never shows its value in repr, str or f-strings.

Keys and webhook URLs live in settings objects that end up in logs and
tracebacks (spec section 13); only an explicit reveal() gives the value back.
mask_secrets scrubs revealed values out of text that leaves the process (log lines,
status errors).
"""

from collections.abc import Iterable

MASK = "***"


def mask_secrets(text: str, secrets: Iterable[str]) -> str:
    """text with every non-empty secret replaced by MASK.

    Args:
        text: Any text that may hold a secret (an error message, a log line).
        secrets: Real values to mask (Settings.secret_values()).

    Returns:
        The masked text.
    """
    # Longest first, so a secret containing another is masked whole.
    for secret in sorted((s for s in secrets if s), key=len, reverse=True):
        text = text.replace(secret, MASK)
    return text


class Secret:
    """A secret string. repr/str/format show a mask; reveal() returns the value.

    Args:
        value: The secret; "" means not set.
    """

    __slots__ = ("_value",)

    def __init__(self, value: str) -> None:
        self._value = value

    def reveal(self) -> str:
        """The real value. Call it only where the secret is sent (broker, HTTP)."""
        return self._value

    def is_set(self) -> bool:
        """True when a non-empty value was configured."""
        return bool(self._value)

    def __repr__(self) -> str:
        # Shows whether it's set, never the value.
        return f"Secret({MASK!r})" if self._value else "Secret('')"

    def __str__(self) -> str:
        return MASK if self._value else ""

    def __format__(self, spec: str) -> str:
        return format(str(self), spec)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Secret) and other._value == self._value

    def __hash__(self) -> int:
        return hash(self._value)

    def __reduce__(self) -> tuple:
        # Pickling would bypass the mask; nothing in the tool should need it.
        raise TypeError("Secret can't be pickled")
