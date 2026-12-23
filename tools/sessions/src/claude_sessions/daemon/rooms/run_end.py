"""Ending a run's processes: the proof that nothing it started is alive.

Part of daemon/rooms. A run reads `stopped`, and its place and folder are given up, only
after this returned.
"""

import asyncio

from claude_sessions.daemon.rooms.run_live import LiveRun

# Past this, a close that hasn't confirmed counts as failed and is tried again.
KILL_TIMEOUT_S = 30.0


async def end_run_processes(live: LiveRun) -> None:
    """Stop its agent and everything it started (one attempt at a time, shared).

    Raises:
        Exception: Something may still be alive.
    """
    if live.is_dead:
        return
    if live.killing is None or live.killing.done():
        live.killing = asyncio.create_task(_close(live))
    await asyncio.shield(live.killing)


async def _close(live: LiveRun) -> None:
    """Stop the session, then close its agent again, which raises if anything is left.

    ManagedSession.stop only logs a failed close, so the second close is the proof.
    """
    if live.session is not None:
        await live.session.stop()
    if live.agent is not None:
        await asyncio.wait_for(live.agent.close(), KILL_TIMEOUT_S)
    live.is_dead = True
