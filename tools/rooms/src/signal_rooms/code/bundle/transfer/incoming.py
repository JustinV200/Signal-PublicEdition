"""Receiver: pull an offered bundle, store it under the sender's ref, then check conflicts.

Part of code/bundle/transfer. Runs on the WIP service's thread. The sender is re-checked here
(still a full-trust member bound to the same key), the fingerprint comes from that key, and the
target ref is built from it alone. A missing base first triggers a fetch of the remote (at most
once a minute per clone) and then, if it is still missing, one rebuild ask per offered base.
"""

import logging
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

from signal_rooms.code.bundle.model import BundleError
from signal_rooms.code.bundle.repo import (
    fetch_remote,
    has_commit,
    peer_ref,
    resolve_ref,
    store_bundle,
)
from signal_rooms.code.bundle.transfer.jobs import OfferJob
from signal_rooms.code.bundle.transfer.link import (
    OFFER_TIMEOUT_MS,
    TransferError,
    ask,
    fetch_bundle,
)
from signal_rooms.code.bundle.transfer.peers import fingerprint_of, is_wip_member
from signal_rooms.code.repos import LinkedRepo
from signal_rooms.code.snapshot import SnapshotError, remote_main

if TYPE_CHECKING:
    from signal_rooms.code.bundle.transfer.service import WipService

logger = logging.getLogger(__name__)

REMOTE_FETCH_MIN_S = 60
STORE_MIN_S = 60
REBUILD_ASK_MIN_S = 60
_NEVER = float("-inf")


class Intake:
    """Handles offers: what we already asked a peer to rebuild, and when we last fetched."""

    def __init__(self, service: "WipService") -> None:
        self._service = service
        self._fetched_at: dict[str, float] = {}  # clone path -> when we last fetched its remote
        # (room, node, repo) -> when we last asked for a rebuild (at most one ask a minute)
        self._asked: dict[tuple[str, str, str], float] = {}
        self._stored_at: dict[tuple[str, str, str], float] = {}  # (room, node, repo) -> time

    def receive(self, job: OfferJob, now: float) -> None:
        """Take one offer; a failure is logged as a warning naming room, repo and sender."""
        offer = job.offer
        try:
            self._receive(job, now)
        except (BundleError, TransferError, SnapshotError) as error:
            logger.warning(
                "wip: room %s repo %s from %s: %s",
                job.room_id[:8],
                offer.repo,
                job.node[:12],
                error,
            )

    def _receive(self, job: OfferJob, now: float) -> None:
        service, offer = self._service, job.offer
        room = service.engine.rooms.get(job.room_id)
        repo = service.linked(job.room_id, offer.repo)
        if room is None or repo is None or not is_wip_member(room, job.node, job.key):
            return  # kicked, left, a mode drop or a rebind since the offer arrived
        root, ref = Path(repo.path), peer_ref(fingerprint_of(job.key))
        if resolve_ref(root, ref) == offer.commit:
            return
        slot = (job.room_id, job.node, offer.repo)
        if now - self._stored_at.get(slot, _NEVER) < STORE_MIN_S:
            # A member can't make us unpack a new bundle every few seconds (unreachable packs
            # pile up until gc), so an offer this soon after the last store is dropped.
            logger.warning(
                "wip: room %s repo %s from %s: offer dropped, one store a minute",
                job.room_id[:8],
                offer.repo,
                job.node[:12],
            )
            return
        if not self._have_base(job, repo, now):
            return
        # Stamped before the download, so offers that fail at the end count against the limit too.
        self._stored_at[slot] = now
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "wip.bundle"
            fetch_bundle(service.engine.link(), job.node, job.room_id, offer, path)
            store_bundle(repo, fingerprint_of(job.key), offer, path)
        service.check(job.room_id, repo)

    def _have_base(self, job: OfferJob, repo: LinkedRepo, now: float) -> bool:
        """Whether the offer's base is here, fetching the remote once and else asking a rebuild."""
        root, base = Path(repo.path), job.offer.base
        if has_commit(root, base):
            return True
        if now - self._fetched_at.get(repo.path, _NEVER) >= REMOTE_FETCH_MIN_S:
            self._fetched_at[repo.path] = now
            try:
                fetch_remote(repo)
            except BundleError as error:  # the remote may be down: still ask for a rebuild
                logger.info("wip: %s", error)
            if has_commit(root, base):
                return True
        have = remote_main(repo)
        key = (job.room_id, job.node, repo.id)
        if have is not None and now - self._asked.get(key, _NEVER) >= REBUILD_ASK_MIN_S:
            body = {"repo": repo.id, "have": have}
            ask(
                self._service.engine.link(),
                job.node,
                job.room_id,
                "rebuild_wip",
                body,
                OFFER_TIMEOUT_MS,
            )
            self._asked[key] = now  # timed, so a lost reply is asked again but two sides can't loop
        return False
