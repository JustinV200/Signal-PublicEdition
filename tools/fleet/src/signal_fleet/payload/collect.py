"""The old PC's listing: every file that goes, every repository with its bundle, and the lines
only this PC can write for the checklist.

Each file travels once. Signal's and Claude's files are walked first, so a file of theirs that an
extra path also holds keeps their rules.
"""

import os
import shutil
from dataclasses import replace
from pathlib import Path

from signal_fleet.gitwork import (
    carried_files,
    git_path,
    nested_repos,
    snapshot_repo,
    submodules,
    write_bundle,
)
from signal_fleet.move import Entry, Listing, Note, RepoInfo
from signal_fleet.paths import FleetPaths
from signal_fleet.payload.going import going, size_words
from signal_fleet.payload.longpath import native
from signal_fleet.payload.names import unsendable
from signal_fleet.payload.recipes import Action, action_for
from signal_fleet.payload.repos import Repo, find_repos
from signal_fleet.payload.roots import KEYFORGE_MODEL, KEYFORGE_USERS, KeyforgeDirs, roots_of
from signal_fleet.payload.sources import SourcePart, Sources
from signal_fleet.payload.staging import private_folder
from signal_fleet.payload.walk import Found, Rules, path_key, walk

OLD_APPLICATIONS = "old-applications"
WORKTREE = "worktree:"
APPLICATIONS = ("life", "areas", "job-search", "applications.csv")
# Parts that are sealed to this PC: never sent, not even as part of another folder.
NEVER_SENT = ("vault", "signal-keys")


def bundle_path(paths: FleetPaths, migration: str, n: int) -> Path:
    """Where `collect` leaves the bundle of the listing's n-th repository."""
    return paths.state / "bundles" / migration / f"{n}.bundle"


def source_path(paths: FleetPaths, listing: Listing, entry: Entry) -> Path:
    """The file on this PC that `entry` describes."""
    if entry.part == OLD_APPLICATIONS:
        return paths.repo_root.joinpath(*APPLICATIONS)
    if entry.part.startswith(WORKTREE):
        root = entry.part.removeprefix(WORKTREE)
    else:
        root = listing.roots.parts[entry.part]
    return Path(native(Path(root).joinpath(*entry.rel.split("/"))))


class _Gathering:
    """The entries and notes of one collect."""

    def __init__(self, paths: FleetPaths) -> None:
        self.paths = paths
        self.entries: list[Entry] = []
        self.notes: dict[str, Note] = {}
        self.seen: set[str] = set()  # files already listed, or carried by git

    def name(self, note_id: str, words: str) -> None:
        self.notes[note_id] = Note(note_id, words, None)

    def add(self, part: str, found: Found) -> None:
        """Take one thing a walk met into part `part`."""
        label = f"{part}/{found.rel}"
        if found.kind == "link":
            self.name(f"link:{label}", f"{found.path} is a link and isn't copied")
            return
        if found.kind == "unreadable":
            self.name(f"unreadable:{label}", f"{found.path} couldn't be read and isn't copied")
            return
        key = path_key(found.path)
        if key in self.seen or self._never_goes(key):
            return
        self.seen.add(key)
        if unsendable(found.rel):
            self.name(
                f"name:{label}", f"{found.path} has a name that can't be sent; copy it by hand"
            )
            return
        run_bit = os.name != "nt" and bool(found.status.st_mode & 0o100)
        status = found.status
        self.entries.append(Entry(part, found.rel, status.st_size, status.st_mtime_ns, run_bit))

    def _never_goes(self, key: str) -> bool:
        """Signal's and Claude's rules hold wherever the file was reached from."""
        for part, root in (
            ("signal", self.paths.repo_root),
            ("claude", self.paths.home / ".claude"),
        ):
            inside = path_key(root) + os.sep
            if key.startswith(inside):
                rel = key[len(inside) :].replace(os.sep, "/")
                return action_for(part, rel) is Action.SKIP
        return False


def _git_side(box: _Gathering, repos: list[Repo], migration: str) -> list[RepoInfo]:
    """Snapshot and bundle each repository, and mark what git carries as seen."""
    shutil.rmtree(box.paths.state / "bundles" / migration, ignore_errors=True)
    # A bundle holds every commit, so it gets the same protection as staging.
    private_folder(bundle_path(box.paths, migration, 0).parent)
    infos = []
    for repo in repos:
        left: list[str] = []
        info = snapshot_repo(repo.path, migration, repo.part, left)
        for path in left:
            words = f"{path} couldn't be read, so it or its latest changes stay on the old PC"
            box.name(f"unreadable:{path}", words)
        if info is None:
            box.name(f"empty:{repo.path}", f"{repo.path} is an empty repository and isn't carried")
            continue
        write_bundle(repo.path, migration, bundle_path(box.paths, migration, len(infos)))
        infos.append(info)
        _name_what_git_leaves(box, repo, info, {path_key(other.path) for other in repos})
    return infos


def _name_what_git_leaves(box: _Gathering, repo: Repo, info: RepoInfo, carried: set[str]) -> None:
    for gone in repo.gone:
        box.name(f"worktree:{gone}", f"the worktree {gone} is gone and isn't carried")
    for checkout in repo.checkouts:
        folder = Path(checkout)
        box.seen.update(path_key(folder / name) for name in carried_files(folder))
        for sub in submodules(folder):
            box.name(f"submodule:{folder / sub}", f"the submodule {folder / sub} isn't carried")
        # Signal's own walk takes a nested repository as plain files; nothing walks the others.
        if repo.part != "signal" or checkout != str(repo.path):
            for nested in nested_repos(folder):
                where = folder / nested
                if path_key(where) in carried:
                    continue
                box.name(f"nested:{where}", f"the repository inside {where} isn't carried")
    if any(checkout.had_staged for checkout in (info.main, *info.worktrees)):
        box.name(
            f"staged:{repo.path}",
            f"{repo.path} had staged changes; they arrive as changes that aren't staged",
        )
    if any((git_path(repo.path, "lfs") / "objects").glob("*")):
        box.name(f"lfs:{repo.path}", f"the Git LFS files of {repo.path} aren't carried")


def _pruned(repos: list[Repo]) -> set[str]:
    """What no file walk goes into: git's folders, linked worktrees and submodules."""
    pruned = set()
    for repo in repos:
        pruned.update(path_key(linked) for linked in repo.linked)
        for checkout in repo.checkouts:
            pruned.add(path_key(Path(checkout) / ".git"))
            pruned.update(path_key(Path(checkout) / sub) for sub in submodules(Path(checkout)))
    return pruned


def _walk_part(box: _Gathering, part_id: str, root: Path, rules: Rules) -> None:
    for found in walk(root, rules):
        box.add(part_id, found)


def _file_parts(box: _Gathering, sources: Sources, roots: dict[str, str], pruned: set[str]) -> None:
    order = [part for part in sources.parts if part.id in ("signal", "claude", "rooms-folders")]
    order += [
        part for part in sources.parts if part.id.startswith("extra:") or part.id == "claude-json"
    ]
    taken = {path_key(box.paths.repo_root), path_key(box.paths.home / ".claude")}
    for part in order:
        if part.id not in roots:
            continue
        if part.kind == "file":
            _one_file(box, part)
            continue
        root = Path(part.path)
        # An extra path around Signal or Claude doesn't walk them again without their excludes.
        _walk_part(box, part.id, root, Rules(part.exclude, pruned | (taken - {path_key(root)})))
    for part_id in (KEYFORGE_MODEL, KEYFORGE_USERS):
        if part_id in roots and os.path.isdir(roots[part_id]):
            _walk_part(box, part_id, Path(roots[part_id]), Rules(pruned=pruned | taken))


def _one_file(box: _Gathering, part: SourcePart) -> None:
    path = Path(part.path)
    try:
        status = path.lstat()
    except OSError:
        box.add(part.id, Found("unreadable", str(path), path.name))
        return
    kind = "link" if path.is_symlink() else "file"
    box.add(part.id, Found(kind, str(path), path.name, status))


def collect(
    paths: FleetPaths, sources: Sources, keyforge: KeyforgeDirs | None, migration: str
) -> Listing:
    """Everything this PC has to send, and the bundles in `bundle_path`.

    Writes only fleet's own bundles, and temporary git refs and objects.

    Raises:
        GitError: a repository couldn't be read.
        Refused: `sources` is for another checkout.
    """
    roots = roots_of(paths, sources, keyforge)
    repos = find_repos(paths, sources)
    box = _Gathering(paths)
    infos = _git_side(box, repos, migration)
    pruned = _pruned(repos)
    for never in NEVER_SENT:
        if never in roots.parts:
            pruned.add(path_key(sources.part(never).path))
    pruned.add(path_key(paths.home / ".local" / "share" / "signal"))
    _file_parts(box, sources, roots.parts, pruned)
    for info in infos:
        for checkout in info.worktrees:
            _worktree_scratch(box, checkout.path)
    applications = paths.repo_root.joinpath(*APPLICATIONS)
    if applications.is_file():
        status = applications.stat()
        box.entries.append(
            Entry(OLD_APPLICATIONS, applications.name, status.st_size, status.st_mtime_ns, False)
        )
    for row in going(paths, sources, keyforge):
        if row.status == "no" or (row.status == "git" and row.bytes):
            box.name(
                f"not-going:{row.name}", f"{row.name}: {row.words} ({size_words(row.bytes)} stays)"
            )
    roots = replace(roots, parts=dict(sorted(roots.parts.items())))
    return Listing(tuple(box.entries), tuple(infos), roots, tuple(box.notes.values()))


def _worktree_scratch(box: _Gathering, checkout: str) -> None:
    """A linked worktree's .scratch/ travels as files of their own part, named by its path."""
    scratch = Path(checkout) / ".scratch"
    if not scratch.is_dir() or scratch.is_symlink() or scratch.is_junction():
        return
    part = WORKTREE + checkout
    for found in walk(scratch, Rules()):
        box.add(part, replace(found, rel=f".scratch/{found.rel}"))
