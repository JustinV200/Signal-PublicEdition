"""StatusReader: whether Codex is signed in and which models it lists, from a short-lived
app-server. The account reply holds the owner's email address, so it is never logged.
"""

import asyncio
import logging
import time
import uuid
from pathlib import Path
from typing import NamedTuple

from claude_sessions.agents.agent_process import close_process, marker_env
from claude_sessions.agents.codex.connect import Connection
from claude_sessions.agents.codex.home import clean_home
from claude_sessions.agents.codex.launch import FLAGS, base_env
from claude_sessions.agents.codex.seams import CodexDeps
from claude_sessions.agents.codex.words import TOO_SLOW, signed_out_words
from claude_sessions.agents.jsonrpc import METHOD_NOT_FOUND, JsonRpcError, JsonRpcPeer
from claude_sessions.daemon.session.errors import SessionError

logger = logging.getLogger(__name__)

CACHE_S = 15
NO_MODELS = "Codex lists no model Signal can use."


class CodexStatus(NamedTuple):
    """What a look at Codex found.

    Attributes:
        is_signed_in: None when Codex didn't say.
        models: The model names, the default one first.
        problem: Why Codex can't be used now, in words, or None.
    """

    is_signed_in: bool | None
    models: tuple[str, ...]
    problem: str | None


class StatusReader:
    """One home's status, asked at most once per CACHE_S unless is_fresh."""

    def __init__(self, home: Path, deps: CodexDeps) -> None:
        self._home, self._deps = home, deps
        self._seen: tuple[float, CodexStatus] | None = None
        self._looks: set[asyncio.Task] = set()  # Those still closing their Codex.

    async def read(self, *, is_fresh: bool = False) -> CodexStatus:
        """Never raises: what goes wrong is the status's problem."""
        seen = self._seen
        if not is_fresh and seen is not None and time.monotonic() - seen[0] < CACHE_S:
            return seen[1]
        status = await self._ask_in_time()
        self._seen = (time.monotonic(), status)
        return status

    async def _ask_in_time(self) -> CodexStatus:
        """_ask, within status_timeout_s in all. A slower one isn't cancelled, so its Codex
        is still closed; its answer is thrown away."""
        asking = asyncio.create_task(self._ask())
        self._looks.add(asking)
        asking.add_done_callback(self._looks.discard)
        done, _ = await asyncio.wait({asking}, timeout=self._deps.status_timeout_s)
        return asking.result() if done else CodexStatus(None, (), TOO_SLOW)

    async def _ask(self) -> CodexStatus:
        marker = f"codex-status-{uuid.uuid4().hex[:8]}"
        argv = (*self._deps.codex, *FLAGS, *self._deps.extra_argv)
        try:
            await asyncio.to_thread(clean_home, self._home)
            env = base_env(self._home) | marker_env(marker)
            peer = JsonRpcPeer(argv, self._home, env, _refuse, lambda method, params: None)
            await peer.start()
        except OSError as error:
            return CodexStatus(None, (), f"Codex couldn't be started: {error}")
        try:
            async with asyncio.timeout(self._deps.status_timeout_s):
                return await self._look(Connection(peer, self._deps.status_timeout_s))
        except TimeoutError:
            return CodexStatus(None, (), TOO_SLOW)
        except SessionError as error:
            return CodexStatus(None, (), str(error))
        finally:
            try:
                await close_process(peer, marker)
            except SessionError:
                logger.exception("Couldn't close the Codex status process completely")

    async def _look(self, link: Connection) -> CodexStatus:
        await link.initialize()
        if not await link.is_signed_in():
            return CodexStatus(False, (), signed_out_words(self._home, in_settings=True))
        models = await link.models()
        return CodexStatus(True, models, None if models else NO_MODELS)


async def _refuse(method: str, params: object, request_id: object) -> object:
    raise JsonRpcError(f"Signal has no method {method}.", METHOD_NOT_FOUND)
