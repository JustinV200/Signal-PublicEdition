"""Remote URLs: credential stripping, the cross-member matching key and the repo id.

Two members' clones are "the same repo" when their remotes normalise to the same key, whatever
URL form each used (https, scp-like, ssh with a port, a local path).
"""

import hashlib
import re
from urllib.parse import urlsplit

from signal_rooms.checks import has_control_chars
from signal_rooms.code.repos.errors import RepoError

ALLOWED_SCHEMES = ("https", "http", "ssh", "git", "file")
MAX_URL_CHARS = 2048
REPO_ID_CHARS = 16
_SCHEME = re.compile(r"^([A-Za-z][A-Za-z0-9+.-]*)://")
_DRIVE_OR_UNC = re.compile(r"^([A-Za-z]:[\\/]|\\\\)")
_SCP_LIKE = re.compile(r"^(?:([^@/\\]+)@)?([^@/\\:]+):(.*)$", re.DOTALL)


def strip_credentials(url: str) -> str:
    """Drop `user:password@`, the ?query and the #fragment from a scheme URL (tokens hide there).

    Other forms come back unchanged.

    Never store or print a remote URL that didn't go through here.
    """
    match = _SCHEME.match(url)
    if not match:
        return url
    rest = url[match.end() :]
    rest = re.split(r"[?#]", rest, maxsplit=1)[0]
    authority, slash, path = rest.partition("/")
    tail = slash + path
    return f"{match.group(0)}{authority.rpartition('@')[2]}{tail}"


def _trim_path(path: str) -> str:
    path = path.strip("/")
    return path.removesuffix(".git").strip("/")


def _local_key(path: str) -> str:
    return "file:" + _trim_path(path.replace("\\", "/"))


def remote_key(url: str) -> str:
    """The lowercase matching key for a remote URL (`host/path` or `file:<path>`).

    Raises:
        RepoError: Empty, too long, control characters, an unknown scheme or a helper
            transport (`ext::`, `fd::`, anything with `::`).
    """
    if not url or len(url) > MAX_URL_CHARS:
        raise RepoError(f"a remote URL must be 1 to {MAX_URL_CHARS} characters")
    if has_control_chars(url):
        raise RepoError("a remote URL can't have control characters")
    if "::" in url:
        raise RepoError("git helper transports (ext::, fd::) aren't allowed as a remote")
    scheme = _SCHEME.match(url)
    if scheme:
        return _scheme_key(url, scheme.group(1).lower())
    if _DRIVE_OR_UNC.match(url) or url.startswith("/"):
        return _local_key(url).lower()
    scp = _SCP_LIKE.match(url)
    if scp:
        if scp.group(1) and ":" in scp.group(1):
            raise RepoError("an scp-style remote can't carry a password or token")
        return f"{scp.group(2)}/{_trim_path(scp.group(3))}".lower()
    return _local_key(url).lower()


def _scheme_key(url: str, scheme: str) -> str:
    if scheme not in ALLOWED_SCHEMES:
        raise RepoError(f"remote scheme '{scheme}' isn't allowed")
    try:  # urlsplit and .hostname raise ValueError on a half-written IPv6 host
        parts = urlsplit(url)
        host = parts.hostname
    except ValueError as error:
        raise RepoError("the remote URL can't be read") from error
    if scheme == "file":
        return _local_key(parts.netloc + parts.path).lower()
    if not host:
        raise RepoError("the remote URL has no host")
    return f"{host}/{_trim_path(parts.path)}".lower()


def repo_id(key: str) -> str:
    """The first 16 hex characters of sha256(key): the same remote gives the same id everywhere."""
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:REPO_ID_CHARS]
