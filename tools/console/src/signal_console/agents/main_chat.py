"""Chat to main or a named agent through the sessions daemon (spec 7.2, 10, plan D12).

Main is found (or started) with `ensure_main` first; a named agent gets the
text directly. `stop` interrupts the agent's running turn and delivers the
text next (Stop & send) instead of queueing it behind the turn.
"""

from typing import Any

from signal_console.agents.client import DaemonClient


class MainChat:
    """Sends typed messages to main (or another agent) through the sessions daemon."""

    def __init__(self, client: DaemonClient | None = None) -> None:
        """Wire the chat.

        Args:
            client: The daemon client; tests pass one aimed at a fake daemon.
        """
        self._client = client or DaemonClient()

    async def send(self, text: str, agent: str | None = None, stop: bool = False) -> dict[str, Any]:
        """Send text to an agent, creating main first when it is the target and there is none.

        Args:
            text: What the agent gets.
            agent: The agent's id; None means main.
            stop: True interrupts a busy agent and sends now (`stop_and_send`).

        Returns:
            The daemon's reply, `{turn_id, queued}`: queued is true when the agent was busy.

        Raises:
            DaemonError: The daemon is unreachable or refused.
        """
        if agent is None:
            agent = (await self._client.call("ensure_main"))["id"]
        op = "stop_and_send" if stop else "send"
        return await self._client.call(op, {"id": agent, "prompt": text})
