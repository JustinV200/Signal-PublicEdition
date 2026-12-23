"""app-server's requests: approvals, MCP tool calls and questions.

A request is judged only while its own turn is open and not stopped: a script can ask
after its turn ended (measured). The only answers to an approval are accept and decline,
never "cancel" (it ends the turn) and never an "always" form. Anything that goes wrong is
a decline, and an unknown method is refused.
"""

import logging
from collections.abc import Coroutine, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from claude_sessions.agents.acp.approvals import OpenAsks
from claude_sessions.agents.adapter import QuestionAsker, ToolCall
from claude_sessions.agents.codex import calls
from claude_sessions.agents.codex.questions import answer_questions
from claude_sessions.agents.codex.seams import Gate
from claude_sessions.agents.codex.turn import CodexTurn
from claude_sessions.agents.jsonrpc import METHOD_NOT_FOUND, JsonRpcError

logger = logging.getLogger(__name__)

COMMAND = "item/commandExecution/requestApproval"
FILE_CHANGE = "item/fileChange/requestApproval"
ELICITATION = "mcpServer/elicitation/request"
QUESTION = "item/tool/requestUserInput"
PERMISSIONS = "item/permissions/requestApproval"
ACCEPT, DECLINE = {"decision": "accept"}, {"decision": "decline"}
MCP_ACCEPT, MCP_DECLINE = {"action": "accept"}, {"action": "decline"}
_REFUSALS = {
    COMMAND: DECLINE,
    FILE_CHANGE: DECLINE,
    ELICITATION: MCP_DECLINE,
    QUESTION: {"answers": {}},
    PERMISSIONS: {"permissions": {}},  # Grants nothing, whatever the turn.
}


@dataclass
class Asked:
    """What one turn's requests are judged against.

    Attributes:
        turn: The open turn.
        items: This turn's fileChange items by id.
        item_ids: The items a request has already named.
    """

    turn: CodexTurn
    items: dict[str, Mapping] = field(default_factory=dict)
    item_ids: set[str] = field(default_factory=set)


class Requests:
    """Answers one session's requests.

    Attributes:
        gate: The gate in use; a new permission mode brings a new one.
        servers: The names of the MCP servers Signal passed.
    """

    def __init__(self, asks: OpenAsks, ask: QuestionAsker, gate: Gate, cwd: Path) -> None:
        self.gate = gate
        self.servers: frozenset[str] = frozenset()
        self._asks, self._ask = asks, ask
        self._cwd = cwd
        self._seen: set[int | str] = set()

    def answer(
        self, method: str, params: Mapping, request_id: int | str, asked: Asked | None
    ) -> Coroutine[Any, Any, dict]:
        """The reply to one request. The checks run now; the coroutine gives the reply.

        Args:
            asked: The open turn's state, or None when no turn is open.

        Raises:
            JsonRpcError: Signal offers no such method.
        """
        refusal = _REFUSALS.get(method)
        if refusal is None:
            raise JsonRpcError(f"Signal has no method {method}.", METHOD_NOT_FOUND)
        is_repeat = request_id in self._seen
        self._seen.add(request_id)
        if method == PERMISSIONS or is_repeat or not _is_current(params, asked):
            return _replied(refusal)
        try:
            if method == QUESTION:
                return answer_questions(params, asked.turn, self._asks, self._ask)
            found = self._call_of(method, params, asked)
        except Exception:
            logger.exception("Reading a %s request failed; declining", method)
            return _replied(refusal)
        if found is None:
            return _replied(refusal)
        return self._decided(method, *found, asked.turn)

    def _call_of(
        self, method: str, params: Mapping, asked: Asked
    ) -> tuple[ToolCall, tuple[Path, ...]] | None:
        if method == ELICITATION:
            return calls.mcp_call(params, self.servers)
        item_id = params.get("itemId")
        if not isinstance(item_id, str) or item_id in asked.item_ids:
            return None  # A second ask for one item is "retry without the sandbox?".
        asked.item_ids.add(item_id)
        if method == COMMAND:
            return calls.command_call(params, self._cwd)
        return calls.file_call(params, asked.items.get(item_id), self._cwd)

    async def _decided(
        self, method: str, call: ToolCall, paths: tuple[Path, ...], turn: CodexTurn
    ) -> dict:
        task = self._asks.start(self.gate.allows(call, paths))
        is_current, is_allowed = await self._asks.answer(task)
        is_accepted = is_current and is_allowed is True and not turn.is_interrupted
        if method == ELICITATION:
            return MCP_ACCEPT if is_accepted else MCP_DECLINE
        return ACCEPT if is_accepted else DECLINE


def _is_current(params: Mapping, asked: Asked | None) -> bool:
    if asked is None or asked.turn.is_interrupted or asked.turn.turn_id is None:
        return False
    turn = asked.turn
    return params.get("threadId") == turn.thread_id and params.get("turnId") == turn.turn_id


async def _replied(reply: dict) -> dict:
    return reply
