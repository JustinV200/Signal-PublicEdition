"""Send frames to a peer and download an offered bundle chunk by chunk.

Part of code/bundle/transfer. Runs on the WIP service's own thread, never on the inbox thread.
A chunk is an rpc (`wip_chunk`) because the `chunk` frame belongs to file transfer.
"""

import hashlib
import time
from pathlib import Path
from typing import Any

from signal_rooms.checks import CheckError, b64_field, check_object, decode_b64
from signal_rooms.code.bundle.model import CHUNK_BYTES, CHUNK_METHOD, Offer
from signal_rooms.sidecar import MsgLink, SidecarError
from signal_rooms.wire import FrameError, encode_request, parse_reply

OFFER_TIMEOUT_MS = 10_000
CHUNK_TIMEOUT_MS = 20_000
DOWNLOAD_DEADLINE_S = 300
# Keeps the receiver under sync's guard of 20 requests a second, so a 50 MB pull is no offense.
CHUNK_GAP_S = 0.06


class TransferError(RuntimeError):
    """A peer couldn't be reached, refused, or sent something wrong (message in words)."""


def ask(
    link: MsgLink | None,
    node: str,
    room_id: str,
    frame_type: str,
    body: dict[str, Any],
    timeout_ms: int,
) -> dict[str, Any]:
    """Send one request and return the ok reply body.

    Raises:
        TransferError: no link, a dead link, a malformed reply or an error reply.
    """
    if link is None:
        raise TransferError("the connection service isn't running")
    try:
        raw = link.send(node, encode_request(frame_type, room_id, body), timeout_ms=timeout_ms)
        reply = parse_reply(raw["frame"], frame_type)
    except (SidecarError, FrameError) as error:
        raise TransferError(str(error)) from error
    if not reply.ok or reply.body is None:
        raise TransferError(reply.error or "refused")
    return reply.body


def rpc(
    link: MsgLink | None,
    node: str,
    room_id: str,
    method: str,
    args: dict[str, Any],
    timeout_ms: int,
) -> dict[str, Any]:
    """Call an rpc method on a peer and return its `result` object.

    Raises:
        TransferError: as `ask`.
    """
    body = ask(link, node, room_id, "rpc", {"method": method, "args": args}, timeout_ms)
    return body["result"]


def fetch_bundle(link: MsgLink | None, node: str, room_id: str, offer: Offer, dest: Path) -> None:
    """Download the offered bundle into `dest`, checking every chunk, the size and the sha256.

    Raises:
        TransferError: a refusal, a bad or short chunk, the deadline, or a size or hash mismatch.
    """
    deadline = time.monotonic() + DOWNLOAD_DEADLINE_S
    digest = hashlib.sha256()
    got = 0
    with dest.open("wb") as out:
        while got < offer.size:
            if time.monotonic() > deadline:
                raise TransferError("the download took too long")
            length = min(CHUNK_BYTES, offer.size - got)
            ask_args = {"repo": offer.repo, "commit": offer.commit, "offset": got, "length": length}
            result = rpc(link, node, room_id, CHUNK_METHOD, ask_args, CHUNK_TIMEOUT_MS)
            try:
                data = decode_b64(check_object(result, {"data": b64_field(CHUNK_BYTES)})["data"])
            except CheckError as error:
                raise TransferError(f"bad chunk: {error}") from error
            if len(data) != length:
                raise TransferError("a chunk had the wrong length")
            out.write(data)
            digest.update(data)
            got += length
            if got < offer.size:
                time.sleep(CHUNK_GAP_S)
    if digest.hexdigest() != offer.sha256:
        raise TransferError("the bundle doesn't match its sha256")
