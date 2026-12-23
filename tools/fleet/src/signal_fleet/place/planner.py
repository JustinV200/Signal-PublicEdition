"""Where each arrived file goes, and in what form: one step of the plan per file.

Writes only derived files (translated and merged ones) into staging.
"""

import hashlib
import os
from pathlib import Path

from signal_fleet.move import Entry, Listing, Note, Roots
from signal_fleet.paths import FleetPaths
from signal_fleet.payload import (
    OLD_APPLICATIONS,
    WORKTREE,
    Action,
    Staging,
    action_for,
    create_private,
    native,
    private_folder,
    windows_problem,
)
from signal_fleet.place.configs import config_stays_behind
from signal_fleet.place.envfile import merge_env
from signal_fleet.place.prepared import Step
from signal_fleet.place.targets import blocked_by, part_folder, safe_name
from signal_fleet.place.translate import WINDOWS, path_pairs, project_folder, translate_json

# Parts that hold keys or tokens (as backup marks them): files 0600, new folders 0700.
_SECRET_PARTS = ("signal", "claude", "claude-json", OLD_APPLICATIONS)
_SAME_NAME_TRIES = 20


def is_secret(part: str) -> bool:
    """Whether the part's files and new folders are for the owner only."""
    return part in _SECRET_PARTS or part.startswith(WORKTREE)


def _within(path: Path, folder: Path | str) -> bool:
    inside = os.path.normcase(folder) + os.sep
    return os.path.normcase(path).startswith(inside)


class Planner:
    """Builds the steps of one listing. Feed it every entry, then `old_applications`."""

    def __init__(
        self, staging: Staging, listing: Listing, targets: Roots, paths: FleetPaths
    ) -> None:
        self.staging, self.listing, self.targets, self.paths = staging, listing, targets, paths
        self.pairs = path_pairs(listing.roots, targets)
        self.have = staging.received()
        self.steps: list[Step] = []
        self.taken: set[str] = set()
        self.named: dict[str, Note] = {}
        self.left_behind: list[tuple[str, str, str]] = []
        self.checks: list[tuple[str, str, str]] = []
        self.lacking = 0
        self.env_added = 0

    def name(self, note_id: str, words: str) -> None:
        """Add one checklist line."""
        self.named[note_id] = Note(note_id, words, None)

    def folder_of(self, part: str) -> str | None:
        """The part's folder on this PC."""
        return part_folder(part, self.listing.roots, self.targets, self.pairs)

    def _rel(self, entry: Entry) -> str:
        """The name below the part's folder; Claude's project folders follow their projects."""
        pieces = entry.rel.split("/")
        if entry.part == "claude" and len(pieces) > 2 and pieces[0] == "projects":
            pieces[1] = project_folder(pieces[1], self.pairs)
        return "/".join(pieces)

    def _action(self, entry: Entry, target: Path) -> Action:
        """The recipe's row, by the part, or by where an extra path's file lands."""
        if entry.part == "claude-json":
            return Action.KEEP
        if entry.part in ("signal", "claude"):
            return action_for(entry.part, entry.rel)
        claude = self.paths.home / ".claude"
        for part, root in (("signal", self.paths.repo_root), ("claude", claude)):
            if _within(target, root):
                return action_for(part, target.relative_to(root).as_posix())
        return Action.COPY

    def _off_limits(self, target: Path) -> bool:
        """This PC's sealed stores and its repositories' git folders are never written."""
        sealed = [self.targets.parts.get("vault"), self.targets.parts.get("signal-keys")]
        sealed.append(self.paths.home / ".local" / "share" / "signal")
        if any(folder and _within(target, folder) for folder in sealed):
            return True
        repos = [self.paths.repo_root]
        repos += [self.folder_of(repo.part) for repo in self.listing.repos]
        return any(repo and _within(target, Path(repo) / ".git") for repo in repos)

    def take(self, entry: Entry) -> None:
        """Plan one file of the listing."""
        if entry.part == OLD_APPLICATIONS:
            return  # planned by old_applications(), there or not
        record = self.have.get(entry.key)
        if not record or not os.path.isfile(native(self.staging.blob(entry.key))):
            self.lacking += 1
            return
        rel = self._rel(entry)
        folder = self.folder_of(entry.part)
        target = Path(folder) / rel if folder else None
        action = self._action(entry, target) if target else Action.KEEP
        if action is Action.SKIP or self._cannot_hold(entry, rel, target):
            return
        if folder is None:
            self.name(f"aside:{entry.part}", f"{entry.part} has no place here; see from-old-pc")
        if action is Action.KEEP:
            self._aside(entry, rel, record["sha256"])
            return
        reason = blocked_by(target, Path(folder))
        if self._off_limits(target):
            reason = "that place is never written"
        if reason is None and self._key(target) in self.taken:
            reason = "another file goes to the same place"
        if reason:
            label = f"{entry.part}/{rel}"
            self.name(f"aside:{label}", f"{label}: {reason}; it's in from-old-pc")
            self._aside(entry, rel, record["sha256"])
            return
        self._act(entry, action, target, record["sha256"])

    def _cannot_hold(self, entry: Entry, rel: str, target: Path | None) -> bool:
        """Name a file Windows can't have under its name; it stays on the old PC."""
        if self.targets.platform != WINDOWS:
            return False
        label = f"{entry.part}/{rel}"
        problem = windows_problem(rel)
        if problem:
            self.name(f"name:{label}", f"{label} isn't copied: {problem}. It's still on the old PC")
            return True
        if target and self._key(target) in self.taken:
            words = f"{label} differs from another name only in case; not copied"
            self.name(f"case:{label}", words)
            return True
        return False

    def _key(self, target: Path) -> str:
        text = os.path.normcase(target)
        return text.casefold() if self.targets.platform == WINDOWS else text

    def _step(self, entry: Entry, target: Path, sha256: str, blob: str | None = None) -> None:
        mode = 0o600 if is_secret(entry.part) else 0o644
        if entry.run_bit:
            mode |= (mode & 0o444) >> 2
        self.taken.add(self._key(target))
        self.steps.append(
            Step(
                key=entry.key,
                part=entry.part,
                rel=target.name if entry.part == OLD_APPLICATIONS else self._rel(entry),
                target=str(target),
                blob=blob or f"files/{entry.key[:2]}/{entry.key}",
                sha256=sha256,
                mode=mode,
                mtime_ns=entry.mtime_ns,
                keep_old=entry.part != OLD_APPLICATIONS,
            )
        )

    def _aside(self, entry: Entry, rel: str, sha256: str) -> None:
        """Plan the file into from-old-pc/, never over another one of this plan."""
        folder = self.paths.from_old_pc
        if entry.part != "signal":
            folder = folder / safe_name(entry.part)
        target, number = folder / rel, 1
        while self._key(target) in self.taken or blocked_by(target, self.paths.from_old_pc):
            number += 1
            if number > _SAME_NAME_TRIES:
                self.name(f"lost:{entry.part}/{rel}", f"{entry.part}/{rel} is still on the old PC")
                return
            target = folder / f"{rel}.{number}"
        self._step(entry, target, sha256)

    def _derived(self, entry: Entry, data: bytes) -> tuple[str, str]:
        """Write a changed file beside the received one; returns its place and hash."""
        folder = private_folder(self.staging.root / "derived")
        with os.fdopen(create_private(folder / entry.key), "wb") as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        return f"derived/{entry.key}", hashlib.sha256(data).hexdigest()

    def _received(self, entry: Entry) -> bytes:
        return Path(native(self.staging.blob(entry.key))).read_bytes()

    def _act(self, entry: Entry, action: Action, target: Path, sha256: str) -> None:
        if action is Action.MERGE_ENV:
            self._merge(entry, target)
        elif action is Action.TRANSLATE:
            self._translate(entry, target)
        elif action is Action.CONFIG:
            self._config(entry, target, sha256)
        else:
            self._step(entry, target, sha256)

    def _own(self, target: Path) -> bytes | None:
        return Path(native(target)).read_bytes() if os.path.isfile(native(target)) else None

    def _merge(self, entry: Entry, target: Path) -> None:
        old, new = self.listing.roots.platform, self.targets.platform
        merged = merge_env(self._own(target), self._received(entry), self.pairs, old, new)
        self.env_added = merged.added
        for key in merged.leftover:
            self.name(f"env:{key}", f".env: {key} still names a folder of the old PC")
        blob, sha256 = self._derived(entry, merged.data)
        self._step(entry, target, sha256, blob)

    def _config(self, entry: Entry, target: Path, sha256: str) -> None:
        old, new = self.listing.roots.platform, self.targets.platform
        kind = "toml" if entry.rel.endswith(".toml") else "json"
        reason = config_stays_behind(self._received(entry), kind, self._own(target), old, new)
        if not reason:
            self._step(entry, target, sha256)
            return
        rel = target.relative_to(self.paths.repo_root).as_posix()
        self.left_behind.append((rel.split("/")[1], rel, reason))
        self._aside(entry, rel, sha256)

    def _translate(self, entry: Entry, target: Path) -> None:
        old, new = self.listing.roots.platform, self.targets.platform
        done = translate_json(self._received(entry), self.pairs, old, new)
        self.checks += [(entry.rel, key, path) for key, path in done.paths]
        for key in done.leftover:
            words = f"{entry.rel}: {key} still names a folder of the old PC"
            self.name(f"leftover:{entry.rel}:{key}", words)
        blob, sha256 = self._derived(entry, done.data)
        self._step(entry, target, sha256, blob)

    def old_applications(self) -> None:
        """The old PC's job list, empty when it had none."""
        entry = next((e for e in self.listing.entries if e.part == OLD_APPLICATIONS), None)
        if entry and self.have.get(entry.key):
            self._step(entry, self.paths.old_applications, self.have[entry.key]["sha256"])
            return
        if entry:
            self.lacking += 1
            return
        entry = Entry(OLD_APPLICATIONS, "applications.csv", 0, 0, False)
        blob, sha256 = self._derived(entry, b"")
        self._step(entry, self.paths.old_applications, sha256, blob)
