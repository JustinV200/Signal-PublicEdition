"""Which repositories of this PC go as git work: Signal's and each "git:" part, once each."""

from dataclasses import dataclass
from pathlib import Path

from signal_fleet.gitwork import run_git, worktrees
from signal_fleet.paths import FleetPaths
from signal_fleet.payload.sources import SourcePart, Sources
from signal_fleet.payload.walk import path_key


@dataclass(frozen=True)
class Repo:
    """One repository to carry, with the linked worktrees that are there."""

    part: str
    path: Path
    linked: tuple[str, ...]
    gone: tuple[str, ...]

    @property
    def checkouts(self) -> tuple[str, ...]:
        return (str(self.path), *self.linked)


def _common_dir(path: Path) -> str:
    out = run_git(path, "rev-parse", "--git-common-dir")[1]
    return path_key((path / out.decode("utf-8", "surrogateescape").strip()).resolve())


def find_repos(paths: FleetPaths, sources: Sources) -> list[Repo]:
    """Signal's repository first, then the others by part id. `repo_roots` often lists Signal's
    checkout again, which is skipped.
    """
    wanted = [SourcePart("signal", "git", str(paths.repo_root), True, (), True)]
    wanted += sorted(
        (part for part in sources.parts if part.id.startswith("git:") and part.kind == "git"),
        key=lambda part: part.id,
    )
    found, seen = [], set()
    for part in wanted:
        path = Path(part.path)
        if not (path / ".git").exists():
            continue
        common = _common_dir(path)
        if common in seen:
            continue
        seen.add(common)
        linked, gone = worktrees(path)
        found.append(Repo(part.id, path, tuple(linked), tuple(gone)))
    return found
