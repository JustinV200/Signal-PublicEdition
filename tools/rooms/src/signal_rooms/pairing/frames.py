"""The frames on the pairing ALPN: pake1 and pake2 requests, their ok replies, error replies.

Part of pairing/. These aren't msg-ALPN frames, so wire/types.py doesn't list them. The size
check comes before any decoding, keys are exact, and unknown types are refused. Errors reuse
`wire.encode_error`.
"""

import base64
import json
from dataclasses import dataclass

from signal_rooms.checks import (
    CheckError,
    b64_field,
    check_object,
    decode_b64,
    hex_field,
    key_field,
)
from signal_rooms.pairing.errors import PairingError
from signal_rooms.sidecar import MAX_PAIR_FRAME_BYTES
from signal_rooms.wire import JsonError, loads_strict

VERSION = 1
SID_HEX_CHARS = 32
SPAKE_MSG_BYTES = 33
TAG_BYTES = 32
NONCE_BYTES = 12
GCM_TAG_BYTES = 16
# The sealed offer must fit a 32 KiB frame once base64 and the envelope are added.
MAX_SEALED_BYTES = 24 * 1024 - 1024 + GCM_TAG_BYTES

_SID = hex_field(SID_HEX_CHARS)
_REQUEST = {
    "pake1": {"sid": _SID, "msg": b64_field(SPAKE_MSG_BYTES, SPAKE_MSG_BYTES)},
    "pake2": {"sid": _SID, "confirm": b64_field(TAG_BYTES, TAG_BYTES), "joiner": key_field()},
}
_REPLY = {
    "pake1": {
        "msg": b64_field(SPAKE_MSG_BYTES, SPAKE_MSG_BYTES),
        "confirm": b64_field(TAG_BYTES, TAG_BYTES),
    },
    "pake2": {
        "nonce": b64_field(NONCE_BYTES, NONCE_BYTES),
        "sealed": b64_field(MAX_SEALED_BYTES),
    },
}


@dataclass(frozen=True)
class PairRequest:
    """A checked request: `t` is pake1 or pake2; `data` is msg or confirm (decoded).

    `joiner` is the identity key the joiner asks its pass for (pake2 only).
    """

    t: str
    sid: str
    data: bytes
    joiner: str | None = None


def _version_ok(value: object) -> bool:
    return type(value) is int and value == VERSION


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def _dump(frame: dict) -> bytes:
    raw = json.dumps(frame, separators=(",", ":")).encode("utf-8")
    if len(raw) > MAX_PAIR_FRAME_BYTES:
        raise PairingError("bad_payload", "frame is too big")
    return raw


def _decode(raw: bytes, reason: str) -> dict:
    """Size check, then strict decode to an object; `reason` is what a failure is called."""
    if not isinstance(raw, bytes) or len(raw) > MAX_PAIR_FRAME_BYTES:
        raise PairingError(reason, "frame is too big")
    try:
        value = loads_strict(raw)
    except JsonError as error:
        raise PairingError(reason, str(error)) from error
    if not isinstance(value, dict):
        raise PairingError(reason, "frame must be an object")
    return value


def _check(body: object, schema: dict, reason: str) -> dict:
    try:
        return check_object(body, schema, what="pair frame")
    except CheckError as error:
        raise PairingError(reason, str(error)) from error


def encode_pake1(sid: str, msg: bytes) -> bytes:
    """The joiner's first request: its session id and SPAKE2 message."""
    return _dump({"v": VERSION, "t": "pake1", "b": {"sid": sid, "msg": _b64(msg)}})


def encode_pake2(sid: str, confirm: bytes, joiner: str) -> bytes:
    """The joiner's second request: its confirm tag and the identity key the pass is for."""
    body = {"sid": sid, "confirm": _b64(confirm), "joiner": joiner}
    return _dump({"v": VERSION, "t": "pake2", "b": body})


def parse_request(raw: bytes) -> PairRequest:
    """Check an inbound request.

    Raises:
        PairingError: reason "refused" for anything oversize, malformed or unknown.
    """
    frame = _decode(raw, "refused")
    if set(frame) != {"v", "t", "b"} or not _version_ok(frame["v"]):
        raise PairingError("refused", "frame has the wrong fields")
    kind = frame["t"]
    if not isinstance(kind, str) or kind not in _REQUEST:
        raise PairingError("refused", "unknown frame type")
    body = _check(frame["b"], _REQUEST[kind], "refused")
    data = decode_b64(body["msg" if kind == "pake1" else "confirm"])
    return PairRequest(kind, body["sid"], data, body.get("joiner"))


def encode_ok(body: dict[str, bytes]) -> bytes:
    """An ok reply; `body` maps field names to raw bytes (base64 here)."""
    return _dump({"v": VERSION, "ok": True, "b": {k: _b64(v) for k, v in body.items()}})


def parse_reply(raw: bytes, t: str) -> dict[str, bytes]:
    """Check a reply to a `t` request and return its fields as bytes.

    Raises:
        PairingError: "refused" (with the host's words) for an error reply, "bad_payload" for
            a malformed one.
    """
    frame = _decode(raw, "bad_payload")
    if frame.get("ok") is False:
        words = frame.get("error")
        raise PairingError("refused", words if isinstance(words, str) else "")
    if set(frame) != {"v", "ok", "b"} or frame["ok"] is not True or not _version_ok(frame["v"]):
        raise PairingError("bad_payload", "reply has the wrong fields")
    body = _check(frame["b"], _REPLY[t], "bad_payload")
    return {name: decode_b64(text) for name, text in body.items()}
