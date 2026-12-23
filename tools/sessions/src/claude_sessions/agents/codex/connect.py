"""The control calls on one app-server: hello, sign-in, models and threads. Each has a
time limit and fails in words.
"""

import re
from collections.abc import Mapping

from claude_sessions.agents.codex.words import STILL_OPEN_WORDS, TOO_SLOW
from claude_sessions.agents.jsonrpc import JsonRpcError, JsonRpcPeer, PeerClosed
from claude_sessions.daemon.session.errors import SessionError
from claude_sessions.models.ref import OTHER_ID

NO_ROLLOUT = "no rollout found"
_STILL_OPEN = "already has an active writer"
_VERSION = re.compile(r"/(\d+\.\d+\.\d+[\w.+-]*)")
_MAX_MODEL_PAGES = 10


class NotSaved(Exception):
    """The thread to resume never had a turn, so Codex didn't save it."""


class Connection:
    """The control calls on one process.

    Attributes:
        peer: The connection to it.
        version: Codex's version, once initialize answered.
    """

    def __init__(self, peer: JsonRpcPeer, timeout_s: float) -> None:
        self.peer = peer
        self.version = "unknown"
        self._timeout_s = timeout_s

    async def initialize(self) -> None:
        """Say hello; the profile needs the experimental API."""
        reply = await self._call(
            "initialize",
            {
                "clientInfo": {"name": "signal", "version": "1"},
                "capabilities": {"experimentalApi": True},
            },
        )
        found = _VERSION.search(str(reply.get("userAgent", "")))
        self.version = found.group(1) if found else "unknown"
        try:
            await self.peer.notify("initialized", {})
        except PeerClosed as error:
            raise SessionError(f"Codex stopped while it started: {error}") from error

    async def is_signed_in(self) -> bool:
        """Whether a turn could reach a model. The reply is never logged or repeated."""
        try:
            reply = await self.peer.call("account/read", {}, self._timeout_s)
        except TimeoutError as error:
            raise SessionError(TOO_SLOW) from error
        except PeerClosed as error:
            raise SessionError(f"Codex stopped while it started: {error}") from error
        except JsonRpcError:
            return False  # A sign-in that can't be read is none.
        if not isinstance(reply, Mapping):
            return False
        return reply.get("account") is not None or reply.get("requiresOpenaiAuth") is False

    async def models(self) -> tuple[str, ...]:
        """The model names Codex lists, its default one first."""
        found: list[tuple[bool, str]] = []
        cursor = None
        for _ in range(_MAX_MODEL_PAGES):
            reply = await self._call("model/list", {} if cursor is None else {"cursor": cursor})
            listed = reply.get("data")
            for entry in listed if isinstance(listed, list) else []:
                name = entry.get("model") if isinstance(entry, Mapping) else None
                if isinstance(name, str) and OTHER_ID.fullmatch(name) and not entry.get("hidden"):
                    found.append((entry.get("isDefault") is not True, name))
            cursor = reply.get("nextCursor")
            if not cursor:
                break
        return tuple(dict.fromkeys(name for _, name in sorted(found, key=lambda pair: pair[0])))

    async def start_thread(self, params: Mapping) -> Mapping:
        """thread/start's reply, to be checked."""
        return await self._call("thread/start", params)

    async def resume_thread(self, thread_id: str, params: Mapping) -> Mapping:
        """thread/resume's reply, to be checked.

        Raises:
            NotSaved: Codex has no such thread on disk.
            SessionError: Any other refusal.
        """
        asked = {**params, "threadId": thread_id, "excludeTurns": True}
        try:
            return await self._call("thread/resume", asked)
        except SessionError as error:
            cause = str(error.__cause__)
            if cause.startswith(NO_ROLLOUT):
                raise NotSaved from error
            if _STILL_OPEN in cause:
                raise SessionError(STILL_OPEN_WORDS) from error
            raise

    async def _call(self, method: str, params: Mapping) -> Mapping:
        try:
            result = await self.peer.call(method, params, self._timeout_s)
        except TimeoutError as error:
            raise SessionError(TOO_SLOW) from error
        except (PeerClosed, JsonRpcError) as error:
            raise SessionError(f"Codex failed at {method}: {error}") from error
        return result if isinstance(result, Mapping) else {}
