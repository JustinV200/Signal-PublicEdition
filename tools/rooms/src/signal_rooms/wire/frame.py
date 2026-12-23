"""Parse and encode the frames on ALPN signal/rooms/msg/0.

Inbound order for a request: size, JSON decode of the envelope, the receiver's policy
on (type, room), then the body schema. A refused frame's body is never looked at.
Encoding applies the same rules, so we never send what a peer would refuse.
"""

import json
import unicodedata
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from signal_rooms.checks import CheckError, check_object, has_control_chars, is_hex, text_field
from signal_rooms.wire.json_strict import JsonError, loads_strict
from signal_rooms.wire.types import FRAME_TYPES, FrameType

WIRE_VERSION = 1
MAX_FRAME_BYTES = 1024 * 1024
MAX_ERROR_CHARS = 512
REQUEST_KEYS = frozenset({"v", "room", "t", "b"})
_OK_KEYS = frozenset({"v", "ok", "b"})
_ERROR_KEYS = frozenset({"v", "ok", "error"})
_ERROR_CHECK = text_field(MAX_ERROR_CHARS)


class FrameError(ValueError):
    """A frame is malformed, oversize, or has an unknown type or field."""


class FrameRefused(FrameError):
    """The receiver's policy said no; str() is its reason."""


# (frame type, room id or None) -> None to allow, else the reason in words
FramePolicy = Callable[[str, str | None], str | None]


@dataclass(frozen=True)
class Request:
    """A checked inbound request."""

    frame_type: str
    room: str | None
    body: dict[str, Any]


@dataclass(frozen=True)
class Reply:
    """A checked reply: ok with a body, or an error in words."""

    ok: bool
    body: dict[str, Any] | None
    error: str | None


def _decode(raw: bytes) -> dict[str, Any]:
    """Size check first, then strict decode; the result is a dict."""
    if len(raw) > MAX_FRAME_BYTES:
        raise FrameError("frame is over 1 MiB")
    try:
        value = loads_strict(raw)
    except JsonError as error:
        raise FrameError(str(error)) from error
    if not isinstance(value, dict):
        raise FrameError("frame must be an object")
    return value


def _check_version(value: object) -> None:
    if type(value) is not int or value != WIRE_VERSION:
        raise FrameError("unsupported frame version")


def _spec(frame_type: object) -> FrameType:
    spec = FRAME_TYPES.get(frame_type) if isinstance(frame_type, str) else None
    if spec is None:
        raise FrameError("unknown frame type")
    return spec


def _check_room(spec: FrameType, room: object) -> None:
    if spec.room_required:
        if not is_hex(room):
            raise FrameError(f"{spec.name} needs a room id (64 lowercase hex)")
    elif room is not None:
        raise FrameError(f"{spec.name} must not name a room")


def _check_body(body: object, schema: Mapping, what: str) -> dict[str, Any]:
    try:
        return check_object(body, schema, what=what)
    except CheckError as error:
        raise FrameError(str(error)) from error


def _dump(frame: Mapping[str, Any]) -> bytes:
    # Re-read our own output with the strict loader so we never send what a peer refuses
    # (floats, NaN, duplicate keys like 1 and "1", lone surrogates in free-form fields).
    try:
        raw = json.dumps(frame, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode(
            "utf-8"
        )
        loads_strict(raw)
    except (JsonError, TypeError, ValueError, RecursionError) as error:
        raise FrameError(f"can't be sent: {error}") from error
    if len(raw) > MAX_FRAME_BYTES:
        raise FrameError("frame is over 1 MiB")
    return raw


def parse_request(raw: bytes, policy: FramePolicy) -> Request:
    """Check an inbound request frame; `policy` runs once, before the body is looked at.

    Raises:
        FrameError: anything malformed. FrameRefused: the policy refused (str() is why).
    """
    frame = _decode(raw)
    if set(frame) != REQUEST_KEYS:
        raise FrameError("frame has the wrong fields")
    _check_version(frame["v"])
    spec = _spec(frame["t"])
    _check_room(spec, frame["room"])
    reason = policy(spec.name, frame["room"])
    if reason is not None:
        raise FrameRefused(reason)
    body = _check_body(frame["b"], spec.request, f"{spec.name} body")
    return Request(spec.name, frame["room"], body)


def encode_request(frame_type: str, room: str | None, body: Mapping[str, Any]) -> bytes:
    """Build a request frame, checking it with the receiver's rules.

    Raises:
        FrameError: unknown type, bad room, bad body or over 1 MiB.
    """
    spec = _spec(frame_type)
    _check_room(spec, room)
    _check_body(body, spec.request, f"{frame_type} body")
    return _dump({"v": WIRE_VERSION, "room": room, "t": frame_type, "b": body})


def parse_reply(raw: bytes, frame_type: str) -> Reply:
    """Check a reply to a `frame_type` request.

    Raises:
        FrameError: anything malformed (including a bad error text).
    """
    spec = _spec(frame_type)
    frame = _decode(raw)
    ok = frame.get("ok")
    if not isinstance(ok, bool):
        raise FrameError("reply ok must be true or false")
    if set(frame) != (_OK_KEYS if ok else _ERROR_KEYS):
        raise FrameError("reply has the wrong fields")
    _check_version(frame["v"])
    if ok:
        return Reply(True, _check_body(frame["b"], spec.reply, f"{frame_type} reply"), None)
    problem = _ERROR_CHECK(frame["error"])
    if problem:
        raise FrameError(f"error: {problem}")
    return Reply(False, None, frame["error"])


def encode_reply(frame_type: str, body: Mapping[str, Any]) -> bytes:
    """Build an ok reply, checking `body` against the type's reply schema.

    Raises:
        FrameError: unknown type, bad body or over 1 MiB.
    """
    spec = _spec(frame_type)
    _check_body(body, spec.reply, f"{frame_type} reply")
    return _dump({"v": WIRE_VERSION, "ok": True, "b": body})


def _is_unsafe_char(char: str) -> bool:
    """Control, format or lone-surrogate character."""
    return has_control_chars(char) or unicodedata.category(char) == "Cs"


def encode_error(words: str) -> bytes:
    """Build an error reply; control, format and surrogate chars become spaces, cut to 512."""
    cleaned = "".join(" " if _is_unsafe_char(c) else c for c in words).strip()
    return _dump(
        {"v": WIRE_VERSION, "ok": False, "error": cleaned[:MAX_ERROR_CHARS].strip() or "refused"}
    )
