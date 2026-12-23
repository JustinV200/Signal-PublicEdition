"""Everything that can fail, done before the new PC says "ready": where each file goes, the
translated and merged files, folders, room, and each repository.

Nothing of this PC's is changed: folders are made, and derived files are written into staging.
"""

from dataclasses import replace
from pathlib import Path

from signal_fleet.move import Listing, RepoInfo, Roots
from signal_fleet.paths import FleetPaths
from signal_fleet.payload import WORKTREE, Staging
from signal_fleet.place.planner import Planner, is_secret
from signal_fleet.place.prepared import Prepared, RepoPlan, save_prepared
from signal_fleet.place.repos import prepare_repo
from signal_fleet.place.targets import cannot_write, safe_name, too_full
from signal_fleet.place.translate import map_path


def _plan_repo(planner: Planner, number: int, repo: RepoInfo) -> RepoPlan:
    """The repository with its checkouts named by this PC's paths."""
    folder = planner.folder_of(repo.part)
    if folder is None:
        folder = str(planner.paths.from_old_pc / safe_name(repo.part))
        planner.name(f"aside:{repo.part}", f"{repo.part} has no place here; it's in {folder}")
    linked = []
    for worktree in repo.worktrees:
        path = map_path(worktree.path, planner.pairs, planner.targets.platform)
        if path:
            linked.append(replace(worktree, path=path))
            continue
        words = f"the worktree {worktree.path} has no place here"
        planner.name(f"worktree:{worktree.path}", f"{words}; its commits are in {folder}")
    main = replace(repo.main, path=folder)
    return RepoPlan(replace(repo, main=main, worktrees=tuple(linked)), number, folder)


def _check_repos(planner: Planner) -> tuple[list[RepoPlan], list[str]]:
    """Check each repository against what's here; returns the plans and the problems."""
    plans, problems = [], []
    for number, repo in enumerate(planner.listing.repos):
        plan = _plan_repo(planner, number, repo)
        plans.append(plan)
        bundle = planner.staging.bundle(number)
        if not bundle.is_file():
            problems.append(f"the commits of {repo.part} haven't arrived")
            continue
        target = Path(plan.target)
        problems += prepare_repo(plan.repo, bundle, target, planner.staging.migration)
    return plans, problems


def _room(planner: Planner) -> list[str]:
    """Make the folders and check the drives."""
    folders = {}
    for step in planner.steps:
        # A worktree is made later, and only into an empty place.
        if not step.part.startswith(WORKTREE):
            folders[Path(step.target).parent] = 0o700 if is_secret(step.part) else 0o755
    sizes = {entry.key: entry.size for entry in planner.listing.entries}
    needs = [(Path(step.target).parent, sizes.get(step.key, 0)) for step in planner.steps]
    return cannot_write(folders) + too_full([(planner.staging.root, 0), *needs])


def prepare(staging: Staging, listing: Listing, targets: Roots, paths: FleetPaths) -> Prepared:
    """Plan the placing of `listing` and check all that could stop it. Repeatable.

    Raises:
        Refused: a repository's names can't be used.
        OSError: staging can't be written.
    """
    planner = Planner(staging, listing, targets, paths)
    # A name Windows merges with another is then decided the same way every time.
    for entry in sorted(listing.entries, key=lambda e: (e.part, e.rel)):
        planner.take(entry)
    planner.old_applications()
    repos, problems = _check_repos(planner)
    problems += _room(planner)
    if planner.lacking:
        problems.append(f"{planner.lacking} files haven't arrived; run `fleet migrate` again")
    prepared = Prepared(
        problems=tuple(problems),
        named=tuple(planner.named.values()),
        left_behind=tuple(planner.left_behind),
        checks=tuple(planner.checks),
        env_added=planner.env_added,
        steps=tuple(planner.steps),
        repos=tuple(repos),
    )
    save_prepared(staging, prepared)
    return prepared
