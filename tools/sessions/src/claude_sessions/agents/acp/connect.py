"""The control calls of an ACP session: start, open a conversation, pick a model.

Each has a time limit (prompts have none) and fails in words. open_conversation and
clear_conversation put a conversation into use.
"""

from collections.abc import Mapping
from pathlib import Path

from claude_sessions.agents.acp.conversation import Conversation
from claude_sessions.agents.acp.profile import AcpProfile
from claude_sessions.agents.acp.turn import Turn
from claude_sessions.agents.events import AssistantText, SessionIdentified, TurnEnded
from claude_sessions.agents.jsonrpc import JsonRpcError, JsonRpcPeer, PeerClosed
from claude_sessions.daemon.session.errors import SessionError

CONTROL_TIMEOUT_S = 90.0
TOO_SLOW = "The local agent didn't start in time."
NOT_SAVED_TEXT = "The earlier conversation wasn't saved, so this is a new one."
_PROTOCOL_VERSION = 1


class Connection:
    """The control calls on one agent process."""

    def __init__(
        self,
        peer: JsonRpcPeer,
        cwd: Path,
        mcp_servers: tuple[dict, ...],
        timeout_s: float = CONTROL_TIMEOUT_S,
    ) -> None:
        self.peer = peer
        self._where = {"cwd": str(cwd), "mcpServers": list(mcp_servers)}
        self._timeout_s = timeout_s

    async def initialize(self) -> None:
        """Say hello; Signal can show form questions.

        Raises:
            SessionError: The agent failed or took too long.
        """
        await self._call(
            "initialize",
            {
                "protocolVersion": _PROTOCOL_VERSION,
                "clientInfo": {"name": "signal", "version": "1"},
                "clientCapabilities": {"elicitation": {"form": {}}},
            },
        )

    async def new_session(self) -> str:
        """A new conversation's id.

        Raises:
            SessionError: The agent failed, took too long or gave no id.
        """
        session_id = (await self._call("session/new", self._where)).get("sessionId")
        if not isinstance(session_id, str) or not session_id:
            raise SessionError("The local agent didn't say which session it opened.")
        return session_id

    async def resume(self, session_id: str) -> str:
        """Carry on a saved conversation; a refusal fails rather than replacing it.

        Raises:
            SessionError: The agent refused it, failed or took too long.
        """
        await self._call("session/resume", {"sessionId": session_id, **self._where})
        return session_id

    async def set_model(self, session_id: str, value: str) -> None:
        """Switch the conversation's model.

        Raises:
            SessionError: The agent refused it or took too long; it keeps its model.
        """
        params = {"sessionId": session_id, "configId": "model", "value": value}
        await self._call("session/set_config_option", params)

    async def _call(self, method: str, params: Mapping) -> Mapping:
        try:
            result = await self.peer.call(method, params, self._timeout_s)
        except TimeoutError as error:
            raise SessionError(TOO_SLOW) from error
        except (PeerClosed, JsonRpcError) as error:
            raise SessionError(f"The local agent failed at {method}: {error}") from error
        return result if isinstance(result, Mapping) else {}


async def open_conversation(
    chat: Conversation, link: Connection, profile: AcpProfile, saved: str | None
) -> None:
    """At start: resume the saved conversation, else open one.

    Args:
        chat: Takes the conversation into use.
        link: The control calls.
        profile: Says whether saved is an id of this CLI.
        saved: The record's session id on a resume, else None.

    Raises:
        SessionError: The agent failed, or refused an id it issued.
    """
    if saved is not None and profile.is_session_id(saved):
        _use(chat, await link.resume(saved))
        return
    _use(chat, await link.new_session())
    if saved is not None:  # A crash before the agent's first id was saved.
        chat.events.put_nowait(AssistantText(NOT_SAVED_TEXT))


async def clear_conversation(
    chat: Conversation, link: Connection, turn: Turn, model_value: str | None
) -> TurnEnded:
    """The clear turn's work: a new conversation, with the old one's commands stopped.

    Args:
        chat: The conversation to replace.
        link: The control calls.
        turn: The clear's turn; it takes the new session id.
        model_value: A model switched to live, which a new conversation needs again.

    Returns:
        How the turn ended.
    """
    chat.watch.stop_commands()
    await chat.watch.settle()
    try:
        session_id = await link.new_session()
        # Before it is taken into use: a new conversation on the wrong model never is.
        if model_value is not None:
            await link.set_model(session_id, model_value)
        _use(chat, session_id)
        turn.session_id = session_id
    except SessionError as error:
        turn.fail(f"Clearing failed, so the conversation is unchanged: {error}")
    if turn.is_interrupted:
        return turn.interrupted()
    return turn.on_reply({"stopReason": "end_turn"}).ended


def _use(chat: Conversation, session_id: str) -> None:
    chat.session_id = session_id
    chat.events.put_nowait(SessionIdentified(session_id))
