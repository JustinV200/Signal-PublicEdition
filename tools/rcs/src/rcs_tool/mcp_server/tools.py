"""RcsTools: the behaviour behind each rcs MCP tool.

Each tool runs its blocking service call (a gmcli subprocess) in a worker
thread. Bad input and gmcli failures become ToolError with a fixed,
secret-free message; "not paired", "needs re-pair" and "phone offline" come
back from the service as ordinary results. rcs_notify posts into the owner
channel through rcs_tool.notify, from this server's own process; its
`needs_you` flag sends at URGENT priority, which skips quiet hours. rcs_send and
rcs_send_new text other people through rcs_tool.send, refusing everything
while rcs.toml `send.enabled` is false (the default; re-read on every send).
"""

import asyncio
import json
from collections.abc import Callable

from mcp.server.mcpserver.exceptions import ToolError
from signal_brief import BriefPaths, local_now
from signal_jsonstate import StateFileError

from rcs_tool.config import RcsConfig, StatePaths
from rcs_tool.engine import Engine, EngineError
from rcs_tool.notify import (
    DEFAULT_PRIORITY,
    DEFAULT_SOURCE,
    OUTCOME_MESSAGES,
    URGENT,
    Notifier,
    NotifyRequest,
)
from rcs_tool.send import PeopleSender, SendRefused
from rcs_tool.service import (
    DEFAULT_CONVERSATIONS,
    DEFAULT_MATCHES,
    DEFAULT_MESSAGES,
    ReadService,
    status_report,
)


class RcsTools:
    """Backs every rcs MCP tool. Parameters are named as the tools' schemas show them."""

    def __init__(self, config: RcsConfig, paths: StatePaths, brief_paths: BriefPaths) -> None:
        """Args: config: rcs.toml; paths: the state folder; brief_paths: the brief (temp
        ones in tests)."""
        self._engine = Engine(config.engine, paths)
        self._paths = paths
        self._poll_interval_s = config.daemon.poll_interval_s
        self._reads = ReadService(self._engine, paths)
        self._notifier = Notifier(self._engine, paths, brief_paths, config)
        self._sender = PeopleSender(self._engine, paths, brief_paths)

    async def rcs_status(self) -> str:
        """See descriptions.RCS_STATUS."""
        report = await asyncio.to_thread(
            status_report,
            self._engine,
            self._paths,
            self._poll_interval_s,
            local_now(),
        )
        return json.dumps(report, ensure_ascii=False)

    async def rcs_conversations(
        self, limit: int = DEFAULT_CONVERSATIONS, unread_only: bool = False
    ) -> str:
        """See descriptions.RCS_CONVERSATIONS."""
        return await _run(self._reads.conversations, limit, unread_only)

    async def rcs_read(
        self, conversation_id: str, limit: int = DEFAULT_MESSAGES, before: str = ""
    ) -> str:
        """See descriptions.RCS_READ."""
        return await _run(self._reads.read, conversation_id, limit, before)

    async def rcs_search(self, query: str, limit: int = DEFAULT_MATCHES) -> str:
        """See descriptions.RCS_SEARCH."""
        return await _run(self._reads.search, query, limit)

    async def rcs_notify(
        self,
        text: str,
        priority: str = DEFAULT_PRIORITY,
        source: str = DEFAULT_SOURCE,
        reply: bool = False,
        job_id: str = "",
        needs_you: bool = False,
    ) -> str:
        """See descriptions.RCS_NOTIFY."""
        # Something waiting on the owner (an approval, a question) goes out at once, sleep or not.
        request = NotifyRequest(text, URGENT if needs_you else priority, source, reply, job_id)
        try:
            outcome = await asyncio.to_thread(self._notifier.notify, request, local_now())
        except ValueError as error:  # NotifyRefused is a ValueError
            raise ToolError(str(error)) from None
        except StateFileError as error:
            raise ToolError(f"couldn't use rcs state, nothing sent: {error}") from None
        return OUTCOME_MESSAGES[outcome]

    async def rcs_send(self, conversation_id: str, text: str) -> str:
        """See descriptions.RCS_SEND."""
        return await _send(self._sender.send, conversation_id, text)

    async def rcs_send_new(self, recipient: str, text: str) -> str:
        """See descriptions.RCS_SEND_NEW."""
        return await _send(self._sender.send_new, recipient, text)


async def _send(operation: Callable[..., str], target: str, text: str) -> str:
    """Run a blocking send in a thread; a refusal or failure becomes ToolError."""
    try:
        return await asyncio.to_thread(operation, target, text, local_now())
    except SendRefused as error:
        raise ToolError(str(error)) from None


async def _run(operation: Callable[..., str], *args: object) -> str:
    """Run a blocking read in a thread; expected failures become ToolError."""
    try:
        return await asyncio.to_thread(operation, *args)
    except (ValueError, EngineError) as error:
        raise ToolError(str(error)) from None
