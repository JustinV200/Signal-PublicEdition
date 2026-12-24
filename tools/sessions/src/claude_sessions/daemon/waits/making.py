"""BeingMade: the waits whose scheduler item is being made, so its id isn't known yet.

The scheduler can fire an event wait before its CLI has returned to WaitRegistry.add, and the
agent can be closed or its chat ended meanwhile.
"""

import asyncio


class BeingMade:
    """Each wait being made, as a future that is done once it isn't any more, and its agent."""

    def __init__(self) -> None:
        self._agents: dict[asyncio.Future[None], str] = {}

    def __contains__(self, made: asyncio.Future[None]) -> bool:
        return made in self._agents

    def begin(self, agent_id: str) -> asyncio.Future[None]:
        """Note that a wait of the agent is being made."""
        made = asyncio.get_running_loop().create_future()
        self._agents[made] = agent_id
        return made

    def end(self, made: asyncio.Future[None]) -> None:
        """Its id is known, or there will be none; again does nothing."""
        if self._agents.pop(made, None) is not None:
            made.set_result(None)

    def of(self, agent_id: str) -> list[asyncio.Future[None]]:
        """The agent's."""
        return [made for made, owner in self._agents.items() if owner == agent_id]
