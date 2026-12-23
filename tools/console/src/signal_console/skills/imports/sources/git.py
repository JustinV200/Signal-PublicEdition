"""Git import: a shallow, hardened clone of an https:// URL, read like a folder (spec 7.5a).

The clone can only speak https (`protocol.allow=never`, then https allowed), so
`ext::`, `file::`, ssh and git transports, and any of them reached through a
submodule or redirect, are off. Hooks point at the null device, submodules and
tags aren't fetched, LFS files stay as pointers, and symlinks check out as plain
files. No credential helper runs and nothing may prompt, so a 401 just fails
the clone. The tree's symlinks and submodules are then refused from git's own index
(mode 120000 and 160000), since a checked-out "link" is only a small text file.
The clone lives in a work folder in the quarantine and is deleted once read; no
link to the remote is kept.

Long paths are off whatever the user's git config says: git would write files that
Python can't open or delete.
"""

from __future__ import annotations

import asyncio
import os
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

from signal_console.skills.imports.limits import GIT_TIMEOUT_S, PATH_TOO_LONG, ImportRefused
from signal_console.skills.imports.snapshot import Snapshot, read_tree
from signal_console.skills.imports.sources.admit import ImportRequest, admit
from signal_console.skills.imports.words import file_words

if TYPE_CHECKING:
    from signal_console.skills.imports import ImportContext

# Runs one git argv with extra environment variables and returns the finished process.
GitRunner = Callable[[list[str], dict[str, str]], subprocess.CompletedProcess[str]]

MAX_URL_CHARS = 2000
# Every `-c` the clone runs with (see the module docstring for why each is there).
HARDENING_CONFIG = (
    "protocol.allow=never",
    "protocol.https.allow=always",
    f"core.hooksPath={os.devnull}",
    "core.symlinks=false",
    "core.longpaths=false",
    "submodule.recurse=false",
    "filter.lfs.smudge=",
    "filter.lfs.process=",
    "filter.lfs.required=false",
    # An empty helper resets the helper list, so a 401 can't open Git Credential
    # Manager's sign-in window for a host the URL picked.
    "credential.helper=",
)
# No password prompt of any kind (terminal or GCM's window) and no LFS downloads.
GIT_ENV = {"GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never", "GIT_LFS_SKIP_SMUDGE": "1"}
# git's index modes for a symlink and a submodule (gitlink).
LINK_MODES = ("120000", "160000")
# Why a clone failed, told by a piece of git's stderr. git's own words are never shown:
# they can repeat whatever the URL or the server chose. Each piece holds a space, which
# check_url refuses, so a repo's name in the echoed URL can't match one. The path one is
# first: its line repeats a file's name.
_CLONE_FAILURES = (
    (("filename too long",), PATH_TOO_LONG),
    (
        ("could not resolve host",),
        "git couldn't reach that site. Check the URL and your connection.",
    ),
    (
        ("repository not found", "' not found", "authentication failed", "could not read username"),
        "git couldn't open that repo: it doesn't exist, or it isn't public.",
    ),
)
_UNUSABLE_URL = "That isn't a usable git URL."
_CLONE_FAILED = "git couldn't clone it. Check the URL and try again."
_LISTING_FAILED = "git couldn't list the repo's files. Try again."


def check_url(url: str) -> str:
    """The URL if it's a plain https:// URL to a host, without credentials.

    Raises:
        ImportRefused: Any other scheme or transport (ssh, git, file, ext::, file::,
            scp-style "user@host:path"), credentials, or spaces and control characters.
    """
    # Not printable covers control characters, invisible marks and lone surrogates.
    if len(url) > MAX_URL_CHARS or not url.isprintable() or any(ch.isspace() for ch in url):
        raise ImportRefused(_UNUSABLE_URL)
    try:
        parts = urlsplit(url)
    except ValueError as error:  # a bad IPv6 bracket, or a host that normalizes oddly
        raise ImportRefused(_UNUSABLE_URL) from error
    if not url.startswith("https://") or parts.scheme != "https" or not parts.hostname:
        raise ImportRefused("A git import takes only https:// URLs.")
    if "@" in parts.netloc:
        raise ImportRefused("Leave sign-in details out of the URL; a public https URL works.")
    return url


def clone_argv(url: str, destination: Path) -> list[str]:
    """The hardened shallow clone's argv."""
    config = [arg for setting in HARDENING_CONFIG for arg in ("-c", setting)]
    return [
        "git",
        *config,
        "clone",
        "--depth",
        "1",
        "--no-recurse-submodules",
        "--no-tags",
        "--quiet",
        "--",
        url,
        str(destination),
    ]


def run_git(argv: list[str], extra_env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    """Run git without a window or stdin, stopped after GIT_TIMEOUT_S.

    Raises:
        ImportRefused: git isn't installed or ran past the time limit.
    """
    try:
        return subprocess.run(
            argv,
            env={**os.environ, **extra_env},
            capture_output=True,
            # git prints file names as UTF-8; the console's code page would fail on them.
            encoding="utf-8",
            errors="replace",
            stdin=subprocess.DEVNULL,
            timeout=GIT_TIMEOUT_S,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except FileNotFoundError as error:
        raise ImportRefused("git isn't installed, so a git import can't run.") from error
    except subprocess.TimeoutExpired as error:
        raise ImportRefused(
            f"The clone took over {GIT_TIMEOUT_S:.0f} s and was stopped."
        ) from error


async def import_git(context: ImportContext, url: str, request: ImportRequest) -> dict[str, Any]:
    """Clone an https URL and import its top folder as a skill.

    Returns:
        The pending import's summary (see admit in skills/imports/sources).

    Raises:
        ImportRefused: A non-https URL, a failed clone, a link or submodule, the size cap,
            or the name checks.
    """
    url = check_url(url)
    snapshot = await asyncio.to_thread(_clone_and_read, context, url)
    fallback = url.rstrip("/").rsplit("/", 1)[-1].removesuffix(".git").lower()
    return await admit(context, snapshot, f"git {url}", fallback, request)


def _clone_and_read(context: ImportContext, url: str) -> Snapshot:
    """Clone into a work folder, refuse links and submodules, read the tree, delete the clone."""
    with context.pending.work_folder() as work:
        clone = work / "clone"
        cloned = context.run_git(clone_argv(url, clone), GIT_ENV)
        if cloned.returncode != 0:
            raise ImportRefused(_clone_words(cloned.stderr or ""))
        listing = context.run_git(["git", "-C", str(clone), "ls-files", "--stage", "-z"], GIT_ENV)
        if listing.returncode != 0:
            raise ImportRefused(_LISTING_FAILED)
        for entry in filter(None, listing.stdout.split("\0")):
            mode, _, rest = entry.partition(" ")
            if mode in LINK_MODES:
                path = file_words(rest.partition("\t")[2])
                raise ImportRefused(f"Links and submodules aren't allowed in a skill: {path}.")
        return read_tree(clone, skip=frozenset({".git"}))


def _clone_words(stderr: str) -> str:
    """Our words for a failed clone."""
    lowered = stderr.lower()
    for pieces, words in _CLONE_FAILURES:
        if any(piece in lowered for piece in pieces):
            return words
    return _CLONE_FAILED
