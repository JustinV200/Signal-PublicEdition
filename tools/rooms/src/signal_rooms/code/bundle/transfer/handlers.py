"""The frames a peer sends us: a bundle offer, a chunk ask and a rebuild ask.

Part of code/bundle/transfer. These run on the inbox thread under the room's lock, so they only
read the linked repos (saving a reset that is due) and queue a job: they never send and never run
git. The sender is
already known to be a full-trust member (the policy's `min_mode`); its node and key come from
the link and the log, never from the frame.
"""

import base64
from typing import Any

from signal_rooms.code.bundle.model import (
    CHUNK_METHOD,
    OFFER_METHOD,
    WIP_MODE,
    BundleError,
    parse_chunk_ask,
    parse_offer,
)
from signal_rooms.code.bundle.repo import read_chunk
from signal_rooms.code.bundle.transfer.jobs import OfferJob, RebuildJob
from signal_rooms.code.bundle.transfer.service import WipService
from signal_rooms.sync import Registration, Sender, SyncEngine
from signal_rooms.sync.protocol import Handler, RpcHandler
from signal_rooms.wire import Request


def _offer(service: WipService) -> RpcHandler:
    def handle(args: dict[str, Any], sender: Sender) -> dict[str, Any]:
        offer = parse_offer(args)
        assert sender.room_id is not None and sender.key is not None
        if service.linked(sender.room_id, offer.repo) is None:
            return {"status": "no_repo"}
        service.enqueue(
            ("offer", sender.room_id, sender.node, offer.repo),
            OfferJob(sender.room_id, sender.node, sender.key, offer),
        )
        return {"status": "queued"}

    return handle


def _chunk(service: WipService) -> RpcHandler:
    def handle(args: dict[str, Any], sender: Sender) -> dict[str, Any]:
        repo_id, commit, offset, length = parse_chunk_ask(args)
        assert sender.room_id is not None
        # A bundle stays on disk after the rules it was made under are gone: check them each time.
        assert sender.node is not None
        if not service.may_serve(sender.room_id, sender.node, repo_id, commit):
            raise ValueError("no such bundle")
        try:
            data = read_chunk(service.out_dir(sender.room_id), repo_id, commit, offset, length)
        except BundleError as error:
            raise ValueError(str(error)) from error
        return {"data": base64.b64encode(data).decode("ascii")}

    return handle


def _rebuild(service: WipService) -> Handler:
    def handle(request: Request, sender: Sender) -> dict[str, Any]:
        repo_id = request.body["repo"]
        assert sender.room_id is not None and sender.key is not None
        if service.linked(sender.room_id, repo_id) is None:
            raise ValueError("no such repo")
        service.enqueue(
            ("rebuild", sender.room_id, sender.node, repo_id),
            RebuildJob(sender.room_id, sender.node, sender.key, repo_id, request.body["have"]),
        )
        return {}

    return handle


def register_handlers(engine: SyncEngine, service: WipService) -> None:
    """Answer `wip_offer`, `wip_chunk` and `rebuild_wip` (full trust on both sides).

    Raises:
        ValueError: one of them is already registered.
    """
    engine.register_rpc(OFFER_METHOD, _offer(service), min_mode=WIP_MODE)
    engine.register_rpc(CHUNK_METHOD, _chunk(service), min_mode=WIP_MODE)
    engine.register("rebuild_wip", Registration(_rebuild(service), min_mode=WIP_MODE))
