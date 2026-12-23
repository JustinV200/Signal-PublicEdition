"""Frame codec: round trips, refusals, size-before-decode and policy-before-body."""

import base64
import json

import pytest

from signal_rooms.wire import (
    FRAME_TYPES,
    MAX_FRAME_BYTES,
    FrameError,
    FrameRefused,
    encode_error,
    encode_reply,
    encode_request,
    parse_reply,
    parse_request,
)

ROOM = "ab" * 32
H = "cd" * 32
K = "ef" * 32
ITEM = {"author": K, "aseq": 3, "hash": H}

# type -> (request body, ok reply body)
SAMPLES = {
    "heads": ({"log": [H], "items": [ITEM]}, {"log": [], "items": [ITEM]}),
    "want_entries": ({"hashes": [H], "have": [H]}, {"entries": [{"any": "record"}]}),
    "want_items": (
        {"after": [{"author": K, "aseq": 0}], "hashes": [H], "limit": 10},
        {"items": []},
    ),
    "notify": ({"log": [H], "items": [ITEM]}, {}),
    "chunk": (
        {"sha256": H, "offset": 0, "length": 4},
        {"sha256": H, "offset": 0, "data": base64.b64encode(b"abcd").decode()},
    ),
    "typing": ({"typing": True}, {}),
    "receipt": ({"thread": "chat", "author": K, "aseq": 1}, {}),
    "presence": ({"online": False}, {}),
    "rpc": ({"method": "ask_agent", "args": {"q": "hi"}}, {"result": {"a": 1}}),
    "rebuild_wip": ({"repo": "0" * 16, "have": "a" * 40}, {}),
}


def allow_all(frame_type: str, room: str | None) -> None:
    return None


def frame(**changes: object) -> bytes:
    """A valid heads request with `changes` applied (the value "DROP" removes the key)."""
    base = {"v": 1, "room": ROOM, "t": "heads", "b": {"log": [], "items": []}}
    base.update(changes)
    return json.dumps({k: v for k, v in base.items() if v != "DROP"}).encode()


@pytest.mark.parametrize("name", sorted(FRAME_TYPES))
def test_every_type_round_trips(name: str) -> None:
    request_body, reply_body = SAMPLES[name]
    room = ROOM if FRAME_TYPES[name].room_required else None
    request = parse_request(encode_request(name, room, request_body), allow_all)
    assert (request.frame_type, request.room, request.body) == (name, room, request_body)
    reply = parse_reply(encode_reply(name, reply_body), name)
    assert reply.ok and reply.body == reply_body
    assert not parse_reply(encode_error("nope"), name).ok


BAD_REPLIES = [
    json.dumps({"v": 1, "ok": False, "error": "x‮y"}),
    json.dumps({"v": 1, "ok": "yes", "b": {}}),
    '{"v":1,"ok":false,"error":"x\\ud800y"}',  # lone surrogate escape
]


@pytest.mark.parametrize(
    "raw",
    [
        b"not json",
        b"[1]",
        frame(b="DROP"),
        frame(extra=1),
        frame(v=2),
        frame(v=True),
        frame(t="nope"),
        frame(t="HEADS"),
        frame(room="AB" * 32),
        frame(room=None),
        frame(t="presence", b={"online": True}),
        frame(b={"log": [], "items": [], "more": 1}),
        frame(b={"log": []}),
        frame(t="receipt", b={"thread": "chat", "author": K, "aseq": -1}),
        frame(t="want_entries", b={"hashes": [f"{i:064x}" for i in range(257)], "have": []}),
        frame(t="rpc", b={"method": "Bad", "args": {}}),
        pytest.param(b"[" * MAX_FRAME_BYTES, id="deeply-nested-1MiB"),
    ],
)
def test_malformed_frames_are_refused(raw: bytes) -> None:
    with pytest.raises(FrameError):
        parse_request(raw, allow_all)


@pytest.mark.parametrize("raw", BAD_REPLIES)
def test_malformed_replies_are_refused(raw: str) -> None:
    with pytest.raises(FrameError):
        parse_reply(raw.encode(), "typing")


DEEP: list = []
for _ in range(100_000):
    DEEP = [DEEP]


@pytest.mark.parametrize(
    "args",
    [
        {"f": 1.5},
        {"n": float("nan")},
        {"s": {1}},
        {1: "a", "1": "b"},
        pytest.param({"d": DEEP}, id="deep-nesting"),
    ],
    ids=str,
)
def test_encode_refuses_what_parse_would_refuse(args: dict) -> None:
    with pytest.raises(FrameError):
        encode_request("rpc", ROOM, {"method": "x", "args": args})


def test_size_limit_is_exact_and_checked_before_decoding(monkeypatch: pytest.MonkeyPatch) -> None:
    exact = frame()
    parse_request(exact + b" " * (MAX_FRAME_BYTES - len(exact)), allow_all)

    def fail(raw: bytes) -> None:
        pytest.fail("decoded an oversize frame")

    monkeypatch.setattr("signal_rooms.wire.frame.loads_strict", fail)
    with pytest.raises(FrameError, match="1 MiB"):
        parse_request(b" " * (MAX_FRAME_BYTES + 1), allow_all)


def test_policy_runs_once_before_the_body() -> None:
    seen: list[tuple[str, str | None]] = []

    def refuse_typing(frame_type: str, room: str | None) -> str | None:
        seen.append((frame_type, room))
        return "typing is off here"

    with pytest.raises(FrameRefused, match="typing is off here"):
        parse_request(frame(t="typing", b={"garbage": 1}), refuse_typing)
    assert seen == [("typing", ROOM)]
