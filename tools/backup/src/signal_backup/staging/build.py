"""Build staging/ for one snapshot and say what restic is to back up.

`Staging.roots` is everything that was asked for: a snapshot lacking any of it is partial. What
is left out on purpose is taken out here and nowhere else: what `[sources] exclude` names, and
in a git checkout the untracked files a program remakes. A changed file that another exclude
line drops is kept by name.
"""

import os
import shutil
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from signal_backup.config import Settings
from signal_backup.errors import BackupError
from signal_backup.parts import (
    REQUIRED,
    Excludes,
    Part,
    escaped,
    gone_parts,
    lean_patterns,
    missing_configured,
    part_patterns,
    unreachable_parts,
)
from signal_backup.paths import BackupPaths
from signal_backup.private import make_private_dir
from signal_backup.staging.copies import copy_patterns
from signal_backup.staging.manifest import write_manifest
from signal_backup.staging.measure import count, ignored_size, size_below
from signal_backup.staging.repo import stage_repo
from signal_backup.staging.trees import copy_databases, real_path, resolve_trees
from signal_backup.staging.walk import walk
from signal_backup.staging.worktrees import Sorting, list_worktrees

# How many paths a warning names.
_NAMED = 3


@dataclass
class Staging:
    """What `Restic.backup` and the run need.

    Attributes:
        roots: Every folder and file that must be in the snapshot.
        exclude_file: restic's exclude list.
        problems: Things left out by accident; any makes the snapshot partial.
        sizes: Bytes per folder.
        warnings: Configured folders that are missing, parts the last backup on the target
            had that are gone, and changed files the owner's excludes drop.
        left_out: What isn't in it, for `status`: see `parts/lean/report.py`.
    """

    roots: list[Path] = field(default_factory=list)
    exclude_file: Path = Path()
    problems: list[str] = field(default_factory=list)
    sizes: dict[str, int] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    left_out: dict[str, list[int] | str] = field(default_factory=dict)


def build_staging(
    paths: BackupPaths, settings: Settings, parts: list[Part], now: datetime
) -> Staging:
    """Empty staging/ and fill it: database copies, git bundles and records, the manifest.

    Raises:
        BackupError: A required part is missing, or staging couldn't be written.
    """
    for part in parts:
        if part.id in REQUIRED and not part.exists:
            raise BackupError(f"{part.id} is missing: {part.path}")
    warnings = missing_configured(parts, settings) + gone_parts(parts, paths.delivered_file)
    try:
        _empty(paths)
        staging = Staging(exclude_file=paths.staging / "exclude.txt", warnings=warnings)
        staging.problems = unreachable_parts(parts)
        trees = resolve_trees(parts)
        linked = {t.id: t.path for t in trees if t not in parts}
        first = lean_patterns(
            trees, paths.repo_root, settings.chats_days, now, copy_patterns(parts, trees)
        )
        excludes = _excludes(settings, trees, first, staging.warnings)
        walked = copy_databases(trees, excludes, paths.staging / "db")
        staging.sizes.update(walked.sizes)
        staging.problems += walked.problems
        staging.left_out.update(walked.left_out)
        staging.roots = [tree.path for tree in trees] + [paths.staging]
        _stage_repos(paths, parts, _Sorted(settings, trees, excludes, walked.copied), staging)
        _measure_entries(settings, staging)
        staging.roots = [
            root
            for root in dict.fromkeys(staging.roots)
            if root not in walked.copied and not _is_excluded_on_purpose(root, settings)
        ]
        write_manifest(paths, parts, walked.databases, now, linked)
        excludes.to_file(staging.exclude_file)
    except OSError as error:
        raise BackupError(f"couldn't build the staging folder: {error}") from error
    return staging


def _empty(paths: BackupPaths) -> None:
    make_private_dir(paths.state_dir)
    if paths.staging.exists():
        shutil.rmtree(paths.staging, onexc=_remove_read_only)
    make_private_dir(paths.staging)


def _remove_read_only(function, path, error) -> None:
    """Windows won't delete a read-only file, which a killed run's bare repo can leave."""
    os.chmod(path, 0o700)
    function(path)


def _named_excludes(settings: Settings) -> list[Path]:
    """`[sources] exclude` as written and as the disk spells it (links followed): roots are
    resolved, and restic minds case where our matcher doesn't. Only entries a line can say.
    """
    spelled = (p for path in settings.exclude for p in (path, Path(os.path.realpath(path))))
    return [path for path in dict.fromkeys(map(str, spelled)) if escaped(Path(path)) is not None]


def _is_excluded_on_purpose(root: Path, settings: Settings) -> bool:
    folded = Path(os.path.normcase(root))
    return any(folded.is_relative_to(os.path.normcase(path)) for path in _named_excludes(settings))


def _excludes(
    settings: Settings, trees: list[Part], first: list[tuple[str, str]], warnings: list[str]
) -> Excludes:
    excludes = Excludes(first=first)
    for tree in trees:
        excludes.keep_root(tree.path)
        for pattern in part_patterns(tree.id, tree.path):
            excludes.add(pattern, "git" if pattern.endswith(".git") else "rebuilt")
    for path in _named_excludes(settings):
        excludes.add_path(Path(path), "yours")
    warnings += [
        f"[sources] exclude entry can't be used, so it is backed up: {path}"
        for path in settings.exclude
        if escaped(path) is None
    ]
    return excludes


@dataclass(frozen=True)
class _Sorted:
    """How the trees were sorted, for the repos' roots to be judged by.

    Attributes:
        settings: For the owner's excludes.
        trees: The tree and file parts, where they really are.
        excludes: The snapshot's lines so far.
        copied: The live databases whose copies stand in for them.
    """

    settings: Settings
    trees: list[Part]
    excludes: Excludes
    copied: set[Path]

    def is_covered(self, folder: Path) -> bool:
        """A tree part holds it."""
        real = Path(os.path.normcase(real_path(folder)))
        return any(
            real.is_relative_to(os.path.normcase(tree.path))
            for tree in self.trees
            if tree.kind == "tree"
        )

    def is_rebuilt(self, path: Path, checkout: Path) -> bool:
        """See `Excludes.is_rebuilt`."""
        self.excludes.keep_root(checkout)
        return self.excludes.is_rebuilt(path, checkout)

    def is_dropped(self, path: Path) -> bool:
        """A line keeps it out of its tree. A live database stays out: its copy is in, and it
        would be saved torn.

        git may spell the path through a link left where a repo was moved from; the lines name
        the real place.
        """
        real = real_path(path.parent) / path.name
        return self.excludes.rejects(real) and path not in self.copied and real not in self.copied


def _stage_repos(paths: BackupPaths, parts: list[Part], judged: _Sorted, staging: Staging) -> None:
    sorting = Sorting(judged.is_covered, judged.is_rebuilt, judged.is_dropped)
    hidden: list[Path] = []
    for part in parts:
        if part.kind != "git" or not part.exists:
            continue
        staged = stage_repo(part, paths.staging / "git", sorting)
        staging.problems += staged.problems
        for checkout, roots in staged.roots.items():
            staging.roots += roots
            hidden += _keep(roots, judged, staging)
            _measure(checkout, roots, judged.excludes, staging)
        _measure_ignored(part, judged, staging)
    _warn_hidden(hidden, judged.settings, staging)


def _keep(roots: list[Path], judged: _Sorted, staging: Staging) -> list[Path]:
    """Keep by name each asked-for path an exclude line drops.

    Returns:
        Those the owner's excludes drop, which stay out.
    """
    hidden = []
    for root in roots:
        reason = judged.excludes.rejected_for(root)
        if reason is None:
            continue
        if _is_excluded_on_purpose(root, judged.settings):
            hidden.append(root)
            continue
        judged.excludes.keep_path(root)
        # The tree's walk counted it as left out, and it isn't.
        if reason in staging.left_out and judged.is_covered(root):
            size, files = size_below(root)
            before = staging.left_out[reason]
            staging.left_out[reason] = [max(before[0] - size, 0), max(before[1] - files, 0)]
    return hidden


def _warn_hidden(hidden: list[Path], settings: Settings, staging: Staging) -> None:
    """Name changed git files the owner's excludes drop, unless an entry is that very path."""
    entries = {os.path.normcase(path) for path in _named_excludes(settings)}
    named = list(dict.fromkeys(str(p) for p in hidden if os.path.normcase(p) not in entries))
    if named:
        shown = ", ".join(named[:_NAMED]) + (" and more" if len(named) > _NAMED else "")
        staging.warnings.append(f"changed git files are left out by [sources] exclude: {shown}")


def _measure(checkout: Path, roots: list[Path], excludes: Excludes, staging: Staging) -> None:
    """Add up one checkout's bytes; walking its folders also finds what to leave out in them."""
    total = 0
    for root in roots:
        if not excludes.rejects(root):
            found = walk(root, excludes)
            staging.problems += found.problems
            total += sum(found.sizes.values())
            for reason, numbers in found.left_out.items():
                count(staging.left_out, reason, *numbers)
    staging.sizes[str(checkout)] = total


def _measure_ignored(part: Part, judged: _Sorted, staging: Staging) -> None:
    """What git ignores in the checkouts no tree part has: none of it is saved."""
    key = f"ignored:{part.id}"
    try:
        worktrees = list_worktrees(part.path)
    except BackupError:
        staging.left_out[key] = "not measured"
        return
    checkouts = {os.path.normcase(w.path) for w in worktrees}
    saved = {os.path.normcase(tree.path) for tree in judged.trees}
    total = files = 0
    for number, worktree in enumerate(worktrees):
        if not worktree.path.is_dir() or judged.is_covered(worktree.path):
            continue
        skip = saved | checkouts - {os.path.normcase(worktree.path)}
        if number:  # a linked worktree's .scratch is saved
            skip.add(os.path.normcase(worktree.path / ".scratch"))
        found = ignored_size(worktree.path, frozenset(skip))
        if found is None:
            staging.left_out[key] = "not measured"
            return
        total, files = total + found[0], files + found[1]
    if files:
        staging.left_out[key] = [total, files]


def _measure_entries(settings: Settings, staging: Staging) -> None:
    """One line per `[sources] exclude` entry, since a walk never reaches one inside a repo."""
    for path in settings.exclude:
        if escaped(path) is not None:
            found = list(size_below(path)) if os.path.lexists(path) else "not there"
            staging.left_out[f"yours:{path}"] = found
