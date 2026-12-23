"""Reply checks and frame coding shared by the sidecar client modules.

Replies cross a trust boundary (the sidecar is a separate process), so each is type-checked
and a wrong shape is a SidecarError, never a KeyError further in. Frames are `bytes` in the
client; base64 exists only on the wire.
"""

import base64
import binascii

# Frame cap of the sidecar's message routes.
MAX_FRAME_BYTES = 1 << 20
QUICK_TIMEOUT_S = 5.0
PATHS = ("direct", "relay")
# Default send timeout of the message and pairing routes.
SEND_TIMEOUT_MS = 15000
# Extra HTTP time on top of the sidecar's own timeout, so its reply can arrive.
HTTP_SLACK_S = 10.0


class SidecarError(Exception):
    """The sidecar is unreachable, refused the request or sent a reply of the wrong shape.

    Attributes:
        status: The HTTP status when the sidecar sent one, else None.
    """

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


def checked(reply: dict, fields: dict[str, type]) -> dict:
    """Return `reply` if every field in `fields` is present with that type (bool isn't int)."""
    for name, kind in fields.items():
        value = reply.get(name)
        if not isinstance(value, kind) or (kind is int and isinstance(value, bool)):
            raise SidecarError(f"sidecar reply has a bad {name}")
    return reply


def check_choice(value: str, allowed: tuple[str, ...], name: str) -> None:
    if value not in allowed:
        raise SidecarError(f"sidecar reply has an unknown {name}")


def encode_frame(frame: bytes) -> str:
    if not isinstance(frame, bytes) or not 1 <= len(frame) <= MAX_FRAME_BYTES:
        raise ValueError(f"frame must be 1..={MAX_FRAME_BYTES} bytes")
    return base64.b64encode(frame).decode("ascii")


def decode_frame(text: str) -> bytes:
    """Strictly decode a reply frame (a bad one means a broken sidecar)."""
    try:
        frame = base64.b64decode(text, validate=True)
    except binascii.Error:
        raise SidecarError("sidecar reply has a bad frame") from None
    if not 1 <= len(frame) <= MAX_FRAME_BYTES:
        raise SidecarError("sidecar reply has a bad frame")
    return frame
