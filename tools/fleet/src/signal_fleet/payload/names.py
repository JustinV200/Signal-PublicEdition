"""Checking the names in a listing from the other PC, before anything is written under them."""

import re

from signal_fleet.errors import Refused
from signal_fleet.move import Listing

_DRIVE = re.compile(r"[A-Za-z]:")
_WINDOWS_CHARS = re.compile('[<>:"|?*\x00-\x1f\ud800-\udfff]')
_WINDOWS_RESERVED = re.compile(
    r"(con|prn|aux|nul|conin\$|conout\$|clock\$|(com|lpt)[0-9\u00b9\u00b2\u00b3]) *(\..*)?",
    re.IGNORECASE,
)


def unsendable(rel: str) -> bool:
    """Whether a name could leave its place on the other PC; the old PC leaves such a file."""
    if not rel or "\\" in rel or "\0" in rel:
        return True
    pieces = rel.split("/")
    return any(piece in ("", ".", "..") or _DRIVE.match(piece) for piece in pieces)


def _bad_folder(path: str) -> bool:
    """A folder of the old PC that isn't a plain absolute path."""
    pieces = re.split(r"[\\/]", path)
    absolute = path.startswith(("/", "\\\\")) or bool(re.match(r"[A-Za-z]:[\\/]", path))
    return not absolute or "\0" in path or ".." in pieces or "." in pieces


def check_names(listing: Listing) -> None:
    """Refuse a listing with a name that could leave its place.

    Raises:
        Refused: the whole listing is turned down.
    """
    roots = listing.roots
    checkouts = [c.path for repo in listing.repos for c in (repo.main, *repo.worktrees)]
    folders = [roots.repo_root, roots.home, *roots.parts.values(), *checkouts]
    parts = set(roots.parts) | {"old-applications"} | {f"worktree:{path}" for path in checkouts}
    seen = set()
    for entry in listing.entries:
        inside_git = entry.part == "signal" and entry.rel.split("/")[0].casefold() == ".git"
        if entry.part not in parts or unsendable(entry.rel) or inside_git or entry.size < 0:
            raise Refused("the other PC listed a file outside its place")
        seen.add((entry.part, entry.rel))
    if len(seen) != len(listing.entries) or any(map(_bad_folder, folders)):
        raise Refused("the other PC's list of files can't be used")


def windows_problem(rel: str) -> str | None:
    """Why Windows can't hold a file of this name, or None."""
    for piece in rel.split("/"):
        if _WINDOWS_CHARS.search(piece):
            return "a character Windows doesn't allow"
        if _WINDOWS_RESERVED.fullmatch(piece):
            return "a name Windows keeps for a device"
        if piece.endswith((".", " ")):
            return "a dot or space at the end"
    return None
