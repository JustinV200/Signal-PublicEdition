"""The new PC's ops for the move order: staging, preparing, placing and the checklist."""

import contextlib
import json
import shutil
import sys
from pathlib import Path

from signal_fleet import checklist, machine, payload, place, tools
from signal_fleet.cli.context import Context
from signal_fleet.cli.ops.base import PcOps, read_record
from signal_fleet.gitwork import GitError, drop_temp_refs
from signal_fleet.move import Arrival, Departure, Listing, Note
from signal_fleet.paths import save_json

SITES = "job-sites.json"
ARRIVING_IDENTITY = "identity.arriving.json"
_PLACING = "placing"  # in a staging folder: placing began


class Receiving(PcOps):
    """`NewOps`. `other` is the old PC's name once a move is known."""

    shape = Arrival

    def __init__(self, ctx: Context) -> None:
        super().__init__(ctx, ctx.machine(0))  # a request waits, so a job run is never waited for
        self.placed: tuple[Note, ...] = ()
        arrival = self.load()
        if arrival:
            self.other = arrival.peer_name

    @property
    def record(self) -> Path:
        return self.paths.arrival

    def staging(self) -> payload.Staging:
        return payload.Staging(self.paths, self.load().migration)

    def missing(self, listing: Listing) -> list[str]:
        staging = self.staging()
        staging.save_listing(listing)
        missing = staging.missing(listing)
        self.ctx.say(f"{self.other} listed {len(listing.entries)} files; {len(missing)} to get.")
        return missing

    def prepare(self, listing: Listing) -> list[str]:
        self.ctx.say("Checking everything that could stop the move...")
        root, run = self.paths.repo_root, self.ctx.run
        sources = tools.backup_sources(root, run)
        targets = payload.roots_of(self.paths, sources, tools.keyforge_dirs(root, run))
        prepared = place.prepare(self.staging(), listing, targets, self.paths)
        here = self.ctx.net.me().name
        # These are read on the old PC too, where "this PC" would mean the wrong one.
        problems = [words.replace("this PC", here) for words in prepared.problems]
        identity = self.paths.rooms_state / ARRIVING_IDENTITY
        if self.load().has_identity and not identity.is_file():
            problems.append(f"the rooms identity hasn't arrived on {here}")
        for words in problems:
            self.ctx.say(f"  Problem: {words}")
        if not problems:
            self.ctx.say(f"Everything is here and checked. Answer the question on {self.other}.")
        return problems

    def held_tools(self) -> tuple[str, ...]:
        prepared = place.load_prepared(self.staging())
        return tuple(sorted({tool for tool, _, _ in prepared.left_behind}))

    def clear_job_claim(self) -> None:
        machine.clear_job_claim(self.paths)

    def moved_to(self) -> str | None:
        departure = read_record(self.paths.departure, Departure)
        if departure and departure.phase in ("moved", "finished"):
            return departure.peer_name
        return None

    def place(self) -> None:
        self.ctx.say("Moving the files and git work into place...")
        staging = self.staging()
        (staging.root / _PLACING).touch()
        self.placed = place.place_all(staging, self.paths, self.load().peer_name)

    def activate_identity(self) -> None:
        tools.activate_identity(self.paths.repo_root, self.ctx.run)

    def write_checklist(self) -> None:
        staging = self.staging()
        listing = staging.load_listing()
        prepared = place.load_prepared(staging)
        found = checklist.Found(
            old=self.load().peer_name,
            platform=sys.platform,
            left_behind=prepared.left_behind,
            old_lines=listing.notes,
            named=self.placed or prepared.named,
            sites=self._sites(),
            still_off=self._still_off(),
        )
        checklist.rewrite(self.paths, checklist.build(found), self.load().migration)

    def _still_off(self) -> tuple[str, ...]:
        """What this PC's own earlier move had on, and this finish won't turn on."""
        earlier = read_record(self.paths.departure, Departure)
        if earlier is None:
            return ()
        arrival = self.load()
        coming = set(arrival.was_on.enabled)
        tools_back = set(arrival.sender_on) - set(arrival.held)
        return tuple(
            name
            for name in earlier.was_on.enabled
            if name not in coming and earlier.was_on.tools.get(name) not in tools_back
        )

    def forget_departure(self) -> None:
        self.paths.departure.unlink(missing_ok=True)

    def drop_staged(self) -> None:
        """A cancel or a replaced move: delete what arrived and the refs `prepare` fetched."""
        identity = self.paths.rooms_state / ARRIVING_IDENTITY
        if identity.is_file():
            tools.drop_identity(self.paths.repo_root, self.ctx.run)
        self._drop_fetched()
        self.clear_staging()

    def clear_staging(self) -> None:
        """Delete what arrived, a .env included. After a finish, git refs that hold work stay."""
        shutil.rmtree(payload.native(self.paths.state / "arrived"), ignore_errors=True)
        (self.paths.state / SITES).unlink(missing_ok=True)

    def _drop_fetched(self) -> None:
        """Remove the refs `prepare` fetched into this PC's repositories."""
        for folder in (self.paths.state / "arrived").glob("*"):
            if (folder / _PLACING).exists():
                continue  # it was placed: its refs may hold the only copy of some work
            try:
                repos = place.load_prepared(payload.Staging(self.paths, folder.name)).repos
            except (OSError, ValueError):
                continue  # stopped before the plan was saved
            for plan in repos:
                with contextlib.suppress(GitError):
                    drop_temp_refs(Path(plan.target), folder.name)

    def keep_sites(self, sites: dict[str, list[str]]) -> None:
        """Remember what the checklist says of the job sites."""
        save_json(self.paths.state / SITES, sites)

    def _sites(self) -> dict[str, list[str]]:
        try:
            return json.loads((self.paths.state / SITES).read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
