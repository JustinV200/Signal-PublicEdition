"""feed_subscription: writes one subscription to an IPC connection as NDJSON, until it ends.

The server calls it after answering a subscribe request. Each snapshot line
and live event goes out as one JSON line. The stream ends when the client
hangs up or sends anything more, when the daemon closes the subscription, or
when the client reads too slowly: then it is dropped, gets one error line, and
the connection is closed.
"""

import asyncio
import logging
from typing import Any

from claude_sessions.daemon.events.subscription import Subscription
from claude_sessions.ipc import ProtocolError, encode_error, encode_line

logger = logging.getLogger(__name__)

DROPPED_ERROR = "dropped for reading events too slowly; subscribe again"
# A client that takes this long to accept buffered output is treated as gone.
DRAIN_TIMEOUT_S = 10.0


async def feed_subscription(
    subscription: Subscription, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
) -> None:
    """Write the subscription's lines until it ends; always closes it.

    Args:
        subscription: What to send.
        reader: The connection's read side, watched only for the client leaving.
        writer: Where the lines go.

    Raises:
        ConnectionError: The client went away mid-write.
        TimeoutError: The client stopped reading for DRAIN_TIMEOUT_S.
    """
    # A subscriber only reads; EOF or any further byte ends the stream.
    hangup = asyncio.ensure_future(reader.read(1))
    hangup.add_done_callback(lambda _: subscription.close())
    try:
        async for event in subscription:
            line = _encode(event)
            if line is not None:
                writer.write(line)
                await asyncio.wait_for(writer.drain(), DRAIN_TIMEOUT_S)
        if subscription.is_dropped:
            writer.write(encode_error(DROPPED_ERROR))
    finally:
        hangup.cancel()
        subscription.close()


def _encode(event: dict[str, Any]) -> bytes | None:
    """The event's line, or None (logged) when it is over the line cap."""
    try:
        return encode_line(event)
    except ProtocolError as error:
        # shortcut: an oversized event (a huge tool input) is skipped, not split; split
        # it if consoles start missing real messages. Snapshot texts are capped already.
        logger.warning("Skipped a %s event for %s: %s", event["type"], event["agent"], error)
        return None
