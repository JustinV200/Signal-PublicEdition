"""Check and canonicalise a login's id, name and origins (for `vault add` and `vault dialog`)."""

from collections.abc import Callable, Sequence

from vault.cli.terminal import CliError
from vault.origin import OriginError, origin_of_url, parse_registered_origin
from vault.store import CREDENTIAL_ID_PATTERN, MAX_NAME_CHARS


def canonical_origin(text: str, note: Callable[[str], None]) -> str:
    """Return a bare origin as-is, or a full https URL cut down to its origin (saying so).

    Args:
        text: What the owner typed.
        note: Called with "using origin ..." when a URL was cut down.

    Raises:
        OriginError: The text isn't a valid https origin or URL.
    """
    try:
        return parse_registered_origin(text)
    except OriginError:
        origin = origin_of_url(text.strip())  # same rules; raises if the URL is bad
    note(f"using origin {origin}")
    return origin


def validated_meta_fields(
    credential_id: str, name: str, origin_texts: Sequence[str], note: Callable[[str], None]
) -> tuple[str, str, tuple[str, ...]]:
    """Check id, name and origins; return them canonicalised.

    Raises:
        CliError: Bad id, bad name (empty, too long, control characters) or bad origin.
    """
    if not CREDENTIAL_ID_PATTERN.fullmatch(credential_id):
        raise CliError("id must be 1-64 chars of a-z, 0-9, _ or -, starting with a letter or digit")
    name = name.strip()
    if not 0 < len(name) <= MAX_NAME_CHARS:
        raise CliError(f"name must be 1-{MAX_NAME_CHARS} characters")
    # Control, bidi and format characters could fake text in the owner's dialogs.
    if not name.isprintable():
        raise CliError("name can't hold control characters")
    try:
        origins = tuple(dict.fromkeys(canonical_origin(origin, note) for origin in origin_texts))
    except OriginError as error:
        raise CliError(f"bad --origin: {error}") from None
    return credential_id, name, origins
