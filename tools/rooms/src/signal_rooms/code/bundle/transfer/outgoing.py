"""Sender: snapshot a repo, bundle it, offer it to the online full-trust members, and rebuild.

Part of code/bundle/transfer. Everything here runs on the WIP service's thread. A new snapshot
is offered once to each peer (`_offered` remembers the commit), a peer that can't be reached is
retried after PEER_RETRY_S, and a rebuild (a snapshot on the peer's own base) goes to that one
peer at most once a minute and never moves our own WIP ref.

A cached bundle holds code, so it remembers the link and the mode agreement it was made under, and
is offered or served only while both are what they are now.
"""

import logging
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from signal_rooms.checks import CheckError, check_object, one_of
from signal_rooms.code.bundle.model import OFFER_METHOD, BundleError, Offer
from signal_rooms.code.bundle.repo import bundle_name, create_bundle, rebuild_ref, resolve_ref
from signal_rooms.code.bundle.transfer.jobs import RebuildJob
from signal_rooms.code.bundle.transfer.link import OFFER_TIMEOUT_MS, TransferError, rpc
from signal_rooms.code.bundle.transfer.peers import fingerprint_of, is_wip_member, wip_peers
from signal_rooms.code.repos import LinkedRepo
from signal_rooms.code.snapshot import Skipped, Snapshot, SnapshotError, build_snapshot, wip_ref
from signal_rooms.sync import OpenRoom

if TYPE_CHECKING:
    from signal_rooms.code.bundle.transfer.service import WipService

logger = logging.getLogger(__name__)

PEER_RETRY_S = 30
# Shorter than the receiver's 60 s ask spacing, so queueing delay can't drop an honest ask;
# still caps a hostile member at 2 rebuilds a minute per repo.
REBUILD_MIN_S = 30
_NEVER = float("-inf")
_STATUS = {"status": one_of("queued", "no_repo")}


class _Cached(NamedTuple):
    offer: Offer
    stamp: str | None  # the mode agreement
    repo: LinkedRepo  # as linked, rules included


class Outbox:
    """What we offer: the cached bundle of each repo and who has been offered which commit."""

    def __init__(self, service: "WipService") -> None:
        self._service = service
        self._offers: dict[tuple[str, str], _Cached] = {}  # (room, repo) -> our current bundle
        self._rebuilds: dict[tuple[str, str, str], _Cached] = {}  # (room, repo, node)
        self._offered: dict[tuple[str, str, str], str] = {}  # (room, repo, node) -> commit
        self._retry_at: dict[tuple[str, str, str], float] = {}
        self._rebuilt_at: dict[tuple[str, str, str], float] = {}

    def keep_files(self, room_id: str) -> set[str]:
        """File names in this room's wip_out folder that are still on offer."""
        offers = [o for (room, _), o in self._offers.items() if room == room_id]
        offers += [o for (room, _, _), o in self._rebuilds.items() if room == room_id]
        return {bundle_name(c.offer.repo, c.offer.commit) for c in offers}

    def _is_current(self, room_id: str, cached: _Cached) -> bool:
        stamp, repo = self._service.stamped(room_id, cached.repo.id)
        return repo is not None and repo.rules.shared and (stamp, repo) == cached[1:]

    def holds(self, room_id: str, node: str, repo_id: str, commit: str) -> bool:
        """Whether a current bundle of `commit` is here for `node` to pull."""
        found = (self._offers.get((room_id, repo_id)), self._rebuilds.get((room_id, repo_id, node)))
        return any(
            c is not None and c.offer.commit == commit and self._is_current(room_id, c)
            for c in found
        )

    def drop_stale(self, room_id: str, stamp: str | None, repos: list[LinkedRepo]) -> None:
        """Forget the bundles of repos no longer linked, shared and ruled as when they were made."""
        live = {repo.id: (stamp, repo) for repo in repos if repo.rules.shared}
        for cache in (self._offers, self._rebuilds):
            for key, cached in list(cache.items()):
                if key[0] == room_id and live.get(key[1]) != cached[1:]:
                    del cache[key]
        for key in list(self._offered):
            if key[0] == room_id and key[1] not in live:
                del self._offered[key]

    def offer_repo(self, room: OpenRoom, repo: LinkedRepo, stamp: str | None, now: float) -> None:
        """Snapshot `repo`, bundle a new snapshot, then offer the bundle to the peers."""
        service, key = self._service, (room.room_id, repo.id)
        try:
            built = build_snapshot(repo, service.own_fp)
            if isinstance(built, Skipped) and built.reason != "unchanged":
                self._offers.pop(key, None)  # nothing to share now: stop offering the old one
                return
            commit = resolve_ref(Path(repo.path), wip_ref(service.own_fp))
            cached = self._offers.get(key)
            if commit is not None:
                # The ref holds what these rules allow, also when the snapshot is unchanged.
                if cached is None or cached.offer.commit != commit:
                    out_dir = service.out_dir(room.room_id)
                    offer = create_bundle(repo, wip_ref(service.own_fp), out_dir)
                else:
                    offer = cached.offer
                self._offers[key] = _Cached(offer, stamp, repo)
            if isinstance(built, Snapshot):
                service.check(room.room_id, repo)
        except (SnapshotError, BundleError) as error:
            logger.warning("wip: room %s repo %s: %s", room.room_id[:8], repo.id, error)
            return
        # Forced: a peer that answered `queued` may have dropped the offer later (its store
        # limit, a failed fetch), so every snapshot attempt offers again.
        self.send_cached(room, repo, now, force=True)

    def send_cached(
        self, room: OpenRoom, repo: LinkedRepo, now: float, force: bool = False
    ) -> None:
        """Offer the cached bundle to online peers not yet offered that commit (`force`: all)."""
        cached = self._offers.get((room.room_id, repo.id))
        if cached is None:
            return
        offer = cached.offer
        for peer in wip_peers(self._service.engine, room):
            key = (room.room_id, repo.id, peer.node)
            if (not force and self._offered.get(key) == offer.commit) or now < self._retry_at.get(
                key, _NEVER
            ):
                continue
            if not self._is_current(room.room_id, cached):  # a send can take a while
                return
            if self._send(room.room_id, peer.node, offer):
                self._offered[key] = offer.commit
            else:
                self._retry_at[key] = now + PEER_RETRY_S

    def _send(self, room_id: str, node: str, offer: Offer) -> bool:
        """Offer one bundle to one node; True once it queued it (or has no such repo)."""
        link = self._service.engine.link()
        try:
            result = rpc(link, node, room_id, OFFER_METHOD, offer.to_args(), OFFER_TIMEOUT_MS)
            check_object(result, _STATUS)
        except (TransferError, CheckError) as error:
            logger.info("wip: offer to %s failed: %s", node[:12], error)
            return False
        return True

    def rebuild(self, job: RebuildJob, now: float) -> None:
        """Snapshot on the peer's commit `have`, bundle that and offer it to that peer alone."""
        service, engine = self._service, self._service.engine
        room = engine.rooms.get(job.room_id)
        stamp, repo = service.stamped(job.room_id, job.repo_id)
        if room is None or repo is None or not is_wip_member(room, job.node, job.key):
            return
        key = (job.room_id, job.repo_id, job.node)
        if now - self._rebuilt_at.get(key, _NEVER) < REBUILD_MIN_S:
            return
        self._rebuilt_at[key] = now
        try:
            ref = rebuild_ref(fingerprint_of(job.key))
            built = build_snapshot(repo, service.own_fp, job.have, ref=ref)
            if isinstance(built, Skipped) and built.reason != "unchanged":
                return
            offer = create_bundle(repo, ref, service.out_dir(job.room_id))
            cached = self._rebuilds[key] = _Cached(offer, stamp, repo)
        except (SnapshotError, BundleError) as error:
            logger.warning("wip: can't rebuild %s for %s: %s", job.repo_id, job.node[:12], error)
            return
        if self._is_current(job.room_id, cached) and self._send(job.room_id, job.node, offer):
            normal = self._offers.get((job.room_id, job.repo_id))
            # Mark the normal bundle as offered so it isn't pushed again (it has the same bad
            # base) until we make a newer one.
            self._offered[key] = normal.offer.commit if normal else ""
        logger.info("wip: rebuilt %s on %s", job.repo_id, job.have[:8])
