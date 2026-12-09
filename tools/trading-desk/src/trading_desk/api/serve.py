"""serve_api: run the API for as long as a block runs, with api.json published.

Order (as analysis-chamber's daemon/serve.py): bind 127.0.0.1 on a random port, then write
api.json with a fresh token, so a client never sees a token for a port that isn't
listening. On the way out the server stops first, then api.json goes.
"""

import logging
import os
import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from trading_desk.api.routes import ApiHandlers
from trading_desk.api.server import ApiServer, start_server
from trading_desk.api.state_file import ApiState, remove_state, write_state

logger = logging.getLogger(__name__)

TOKEN_BYTES = 32


@asynccontextmanager
async def serve_api(routes: ApiHandlers, state_dir: Path) -> AsyncIterator[ApiServer]:
    """Serve the API inside an `async with` block.

    Args:
        routes: The daemon's handlers.
        state_dir: Where api.json goes (STATE_DIR in the daemon).

    Yields:
        The running server.

    Raises:
        OSError: The port couldn't be bound or api.json couldn't be written.
    """
    token = secrets.token_urlsafe(TOKEN_BYTES)
    server = await start_server(routes, token)
    try:
        host, port = server.address
        write_state(state_dir, ApiState(port=port, token=token, pid=os.getpid()))
        logger.info("API listening on %s:%d", host, port)
        yield server
    finally:
        try:
            await server.close()
        finally:
            remove_state(state_dir, token)
