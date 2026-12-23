"""signal_rooms.wire: the strict codec for frames on the msg link."""

from signal_rooms.wire.frame import (
    MAX_FRAME_BYTES,
    WIRE_VERSION,
    FrameError,
    FramePolicy,
    FrameRefused,
    Reply,
    Request,
    encode_error,
    encode_reply,
    encode_request,
    parse_reply,
    parse_request,
)
from signal_rooms.wire.json_strict import JsonError, loads_strict
from signal_rooms.wire.types import FRAME_TYPES

__all__ = [
    "FRAME_TYPES",
    "MAX_FRAME_BYTES",
    "WIRE_VERSION",
    "FrameError",
    "FramePolicy",
    "FrameRefused",
    "JsonError",
    "Reply",
    "Request",
    "encode_error",
    "encode_reply",
    "encode_request",
    "loads_strict",
    "parse_reply",
    "parse_request",
]
