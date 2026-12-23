"""The wire format's encoding: text UTF-8 can't carry still goes through."""

from claude_sessions.ipc import encode_ok
from claude_sessions.ipc.protocol import decode_line


def test_a_lone_surrogate_still_encodes_and_reads_back() -> None:
    line = encode_ok({"text": "a\ud800b"})

    assert decode_line(line) == {"ok": True, "result": {"text": "a?b"}}
