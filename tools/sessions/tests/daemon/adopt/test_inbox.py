"""send_peer writes the auth line and a message from signal-main; a refused token is an error."""

import pytest
from support.live_claude import fake_inbox

from claude_sessions.daemon.adopt import AdoptInboxError
from claude_sessions.daemon.adopt.inbox import send_peer

pytestmark = pytest.mark.asyncio


@pytest.mark.parametrize("is_refusing", [False, True])
async def test_send_peer(is_refusing: bool) -> None:
    async with fake_inbox(is_refusing=is_refusing) as inbox:
        if is_refusing:
            with pytest.raises(AdoptInboxError, match="refused"):
                await send_peer(inbox.address, "tok", "hi")
            return
        await send_peer(inbox.address, "tok", "line one\nline two")

    assert inbox.frames() == [
        {"type": "auth", "token": "tok"},
        {
            "type": "user",
            "from": "signal-main",
            "message": {"role": "user", "content": "line one\nline two"},
        },
    ]
