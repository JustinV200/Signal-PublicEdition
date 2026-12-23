"""The names in a repository from the other PC are checked before git sees one as an argument."""

import re

from signal_fleet.errors import Refused
from signal_fleet.move import RepoInfo

_SHA = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
_BAD_NAME = re.compile(r"^[-/.]|[\x00-\x20~^:?*\[\\\x7f]|\.\.|@\{|//|/\.|[/.]$|\.lock(/|$)")


def _name(name: str) -> bool:
    return bool(name) and not _BAD_NAME.search(name)


def check_repo(repo: RepoInfo) -> None:
    """Refuse a repository holding a name git could take as anything but a name.

    Raises:
        Refused: a sha, ref, remote or URL that can't be used.
    """
    checkouts = (repo.main, *repo.worktrees)
    shas = [sha for c in checkouts for sha in (c.head, c.dirty) if sha]
    shas += [b.sha for b in repo.branches] + list(repo.tags.values())
    shas += [stash.sha for stash in repo.stashes]
    names = [c.branch for c in checkouts if c.branch is not None]
    names += [b.name for b in repo.branches] + list(repo.tags)
    names += [remote.name for remote in repo.remotes]
    names += [b.merge for b in repo.branches if b.merge is not None]
    names += [b.remote for b in repo.branches if b.remote not in (None, ".")]
    urls = [remote.url for remote in repo.remotes]
    if (
        not all(_SHA.fullmatch(sha) for sha in shas)
        or not all(map(_name, names))
        or any(url.startswith("-") or "\n" in url for url in urls)
    ):
        raise Refused(f"the other PC sent a name for {repo.part} that git can't be given")
