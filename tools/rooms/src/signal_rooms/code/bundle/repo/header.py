"""Read a bundle's header and check it says exactly what the offer says.

Part of code/bundle/repo. The header is ASCII lines up to the first blank line: a version line,
optional `@capability` lines (v3 only), `-<oid> <comment>` prerequisites and `<oid> <refname>`
refs. Names and comments are never used, only the object ids, so a hostile name can't steer
anything; the header is read as bytes and only the ids and capabilities are decoded.
"""

import re
from dataclasses import dataclass
from pathlib import Path

from signal_rooms.code.bundle.model import BundleError, Offer

HEADER_MAX_BYTES = 64 * 1024
_OID = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
_VERSIONS = {b"# v2 git bundle": 2, b"# v3 git bundle": 3}
ALLOWED_CAPABILITIES = frozenset({"@object-format=sha1", "@object-format=sha256"})
_NAME_SHOWN_CHARS = 80


@dataclass(frozen=True)
class BundleHeader:
    """A parsed header: version, capabilities, prerequisite ids and (oid, refname) refs."""

    version: int
    capabilities: tuple[str, ...]
    prerequisites: tuple[str, ...]
    refs: tuple[tuple[str, str], ...]


def _oid(raw: bytes) -> str:
    text = raw.decode("ascii", errors="replace")
    if not _OID.fullmatch(text):
        raise BundleError("the bundle header has a bad object id")
    return text


def read_header(path: Path) -> BundleHeader:
    """Parse the header of the bundle file at `path`.

    Raises:
        BundleError: unreadable, no blank line within HEADER_MAX_BYTES, or any line that isn't
            one of the allowed forms.
    """
    try:
        with path.open("rb") as handle:
            data = handle.read(HEADER_MAX_BYTES)
    except OSError as error:
        raise BundleError(f"can't read the bundle: {error}") from error
    end = data.find(b"\n\n")
    if end < 0:
        raise BundleError("the bundle header has no end")
    first, *lines = data[:end].split(b"\n")
    version = _VERSIONS.get(first)
    if version is None:
        raise BundleError("not a v2 or v3 git bundle")
    capabilities: list[str] = []
    prerequisites: list[str] = []
    refs: list[tuple[str, str]] = []
    for line in lines:
        if line.startswith(b"@"):
            if version != 3:
                raise BundleError("a v2 bundle can't have capabilities")
            capabilities.append(line.decode("ascii", errors="replace"))
        elif line.startswith(b"-"):
            prerequisites.append(_oid(line[1:].split(b" ", 1)[0]))
        else:
            oid, space, name = line.partition(b" ")
            if not space or not name:
                raise BundleError("the bundle header has a bad line")
            # The name is kept only for error text; it is never used as a ref.
            shown = name.decode("ascii", errors="replace")[:_NAME_SHOWN_CHARS]
            refs.append((_oid(oid), shown))
    return BundleHeader(version, tuple(capabilities), tuple(prerequisites), tuple(refs))


def check_header(header: BundleHeader, offer: Offer) -> None:
    """Refuse a header unless it is one ref at the offered commit on the one offered base.

    The ref's name is ignored. Capabilities beyond the object format (a partial-clone filter)
    are refused.

    Raises:
        BundleError: in words.
    """
    if len(header.refs) != 1 or header.refs[0][0] != offer.commit:
        raise BundleError("the bundle doesn't hold exactly the offered commit")
    if header.prerequisites != (offer.base,):
        raise BundleError("the bundle doesn't sit on exactly the offered base")
    if not set(header.capabilities) <= ALLOWED_CAPABILITIES:
        raise BundleError("the bundle uses a capability that isn't allowed")
