"""The turns Signal starts itself (compact, clear), and the end of the process."""

import asyncio
import logging

from claude_sessions.agents.adapter import LaunchSpec
from claude_sessions.agents.agent_process import close_process
from claude_sessions.agents.codex.connect import Connection
from claude_sessions.agents.codex.conversation import Conversation
from claude_sessions.agents.codex.threads import Threads
from claude_sessions.agents.codex.turn import CodexTurn
from claude_sessions.agents.codex.words import CLEARED_BEFORE_STOP, INTERRUPTED
from claude_sessions.agents.events import AssistantText, Compacted, TurnEnded
from claude_sessions.agents.jsonrpc import JsonRpcPeer
from claude_sessions.daemon.session.errors import SessionError

logger = logging.getLogger(__name__)


async def compaction(chat: Conversation, turn: CodexTurn) -> TurnEnded:
    """Compact the thread, saying so if Codex didn't."""
    ended = await chat.run(turn, "thread/compact/start", {"threadId": turn.thread_id})
    if not ended.is_error and not turn.is_compacted:
        chat.events.put_nowait(Compacted("manual"))
    return ended


async def clearing(
    chat: Conversation, turn: CodexTurn, threads: Threads, link: Connection, spec: LaunchSpec
) -> TurnEnded:
    """Open a new thread as a turn; on failure the conversation is unchanged.

    The old thread's commands are ended first: nothing could stop them afterwards.
    """
    if turn.is_interrupted:
        return turn.ended(INTERRUPTED)
    if failed := await chat.stop_commands():
        return turn.ended(failed)
    if turn.is_interrupted:
        return turn.ended(INTERRUPTED)
    try:
        await threads.clear(chat, link, spec)
    except (SessionError, OSError) as error:
        return turn.ended(f"Clearing failed, so the conversation is unchanged: {error}")
    turn.thread_id = chat.thread_id
    if turn.is_interrupted:  # Too late: the new thread is in use.
        chat.events.put_nowait(AssistantText(CLEARED_BEFORE_STOP))
    return turn.ended(None)


async def shut_down(chat: Conversation, agent_id: str) -> None:
    """Stop the open turn and every process, then end events().

    Raises:
        SessionError: Some of its processes are still alive.
    """
    chat.is_closing = True
    if chat.turn is not None:
        chat.turn.stop()  # So nothing more is sent or allowed.
    await chat.asks.withdraw()
    try:
        if chat.peer is not None:
            await close_process(chat.peer, agent_id)
    finally:
        if chat.task is not None:
            await asyncio.wait({chat.task})
        chat.events.put_nowait(None)


async def wait_gone(chat: Conversation, peer: JsonRpcPeer, agent_id: str) -> str:
    """Wait for the process to go and the open turn to end; why it went."""
    reason = await peer.wait_closed()
    logger.info("Agent %s is gone: %s", agent_id, reason)
    if chat.task is not None:
        await asyncio.wait({chat.task})
    return chat.lost_reason or str(reason)
