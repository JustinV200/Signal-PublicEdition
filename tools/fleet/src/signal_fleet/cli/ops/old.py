"""The old PC's ops for the move order, and where its client takes what it sends."""

import json
import shutil
from dataclasses import replace
from pathlib import Path

from signal_fleet import checklist, machine, payload, tools
from signal_fleet.cli.context import Context
from signal_fleet.cli.ops.base import PcOps
from signal_fleet.gitwork import GitError, drop_temp_refs
from signal_fleet.move import Departure, Entry, Listing
from signal_fleet.paths import FleetPaths, save_json

_REFS = "refs.json"  # the repositories that hold temporary refs of the move


class Departing(PcOps):
    """`OldOps` and `Outbox`. `name` is this PC's, `other` the new one's."""

    shape = Departure

    def __init__(self, ctx: Context, name: str) -> None:
        super().__init__(ctx, ctx.machine(machine.OLD_PC_LIMIT_S))
        self.name = name
        self.listing: Listing | None = None
        self._sources = None
        self._keyforge = None

    @property
    def record(self) -> Path:
        return self.paths.departure

    def sources(self):
        """`backup sources` and KeyForge's folders, asked once per run."""
        if self._sources is None:
            root, run = self.paths.repo_root, self.ctx.run
            self._sources = tools.backup_sources(root, run)
            self._keyforge = tools.keyforge_dirs(root, run)
        return self._sources, self._keyforge

    def collect(self) -> Listing:
        again = self.listing is not None  # the move lists until nothing changes
        self.ctx.say(
            "Checking that nothing changed while it was sent..."
            if again
            else "Listing the files and git work to move..."
        )
        sources, keyforge = self.sources()
        departure = self.load()
        listing = payload.collect(self.paths, sources, keyforge, departure.migration)
        repos = [repo.main.path for repo in listing.repos]
        save_json(self.paths.state / _REFS, {"migration": departure.migration, "repos": repos})
        lines = checklist.old_lines(
            self.paths.repo_root,
            self.ctx.run,
            self.machine.switches,
            sources,
            self.ctx.env,
            self.name,
        )
        self.listing = replace(listing, notes=listing.notes + lines)
        size = sum(entry.size for entry in listing.entries) / 1024**3
        if not again:
            self.ctx.say(
                f"{len(listing.entries)} files ({size:.2f} GB) and {len(repos)} repositories. "
                f"Sending what {self.other} doesn't have yet; a big first copy takes a while."
            )
        return self.listing

    # The Outbox.
    def source_path(self, entry: Entry) -> Path:
        return payload.source_path(self.paths, self.listing, entry)

    def bundle_path(self, n: int) -> Path:
        return payload.bundle_path(self.paths, self.load().migration, n)

    def rooms_secret(self) -> bytes | None:
        if not self.has_identity():
            return None
        return tools.send_rooms(self.paths.repo_root, self.ctx.run)

    def accounts_secret(self) -> bytes | None:
        return tools.job_logins(self.paths.repo_root, self.ctx.run, self.ctx.say)

    # The handover.
    def identity_is_moved(self) -> bool:
        return machine.identity_is_moved(self.paths)

    def let_go_of_jobs(self) -> None:
        machine.let_go_of_jobs(self.paths)

    def jobs_let_go(self) -> bool:
        return machine.jobs_let_go(self.paths)

    def hand_over(self) -> None:
        machine.hand_over(self.paths)

    def take_back(self) -> None:
        machine.take_back(self.paths)

    def confirm_changing(self, names: list[str]) -> bool:
        self.ctx.say("\nThese kept changing while they were copied (is a program still writing?):")
        for name in names:
            self.ctx.say(f"  {name}")
        self.ctx.say(f"Their copies on {self.other} may be a moment behind. A file that can't be")
        self.ctx.say("copied at all stays on this PC, and the checklist there names it.")
        return self.ctx.ask("Type `yes` to go on anyway, anything else to stop: ").strip() == "yes"

    def confirm_handover(self) -> bool:
        self.ctx.say(f"\nEverything is on {self.other} and checked there.")
        self.ctx.say(f"Handing over makes {self.other} your Signal and leaves it off on this PC.")
        while True:
            answer = self.ctx.ask(f"Everything is on {self.other}. Hand over now? (yes/no): ")
            if answer.strip().lower() in ("yes", "no"):
                return answer.strip().lower() == "yes"

    def after_handover(self) -> None:
        self.ctx.say("Handed over. Tidying up on this PC...")
        self.machine.release_locks()
        tidy_refs(self.paths, self.ctx.say)  # first: the backup mustn't carry the move's bundles
        words = tools.record_handover(self.paths.repo_root, self.ctx.run, self.ctx.sleep)
        if words:
            self.ctx.say(words)


def tidy_refs(paths: FleetPaths, say) -> None:
    """Drop the temporary git refs and bundles of this PC's move, if there are any."""
    note = paths.state / _REFS
    try:
        saved = json.loads(note.read_text(encoding="utf-8"))
        migration, repos = str(saved["migration"]), list(saved["repos"])
    except (OSError, ValueError, KeyError, TypeError):
        return
    for repo in repos:
        try:
            drop_temp_refs(Path(repo), migration)
        except GitError as error:
            say(f"Left fleet's temporary git refs in {repo} ({error}); they do no harm.")
    shutil.rmtree(paths.state / "bundles" / migration, ignore_errors=True)
    note.unlink(missing_ok=True)
