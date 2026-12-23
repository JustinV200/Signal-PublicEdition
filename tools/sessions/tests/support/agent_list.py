"""FakeAgentList: a SessionManager stand-in with just list() and send(), for daemon services.

Services such as the approval relay look agents up through manager.list()
summaries and queue prompts with manager.send(); this fake records the sends.
"""

from typing import Any

from claude_sessions.daemon.session import SessionError


class FakeAgentList:
    """Agent summaries ({id, role, name, is_live}) and the prompts sent to them."""

    adapter = None  # says nothing about usage, so the usage guard applies

    def __init__(self, *agents: dict[str, Any]) -> None:
        self.agents = list(agents)
        self.sent: list[tuple[str, str]] = []

    def list(self) -> list[dict[str, Any]]:
        return list(self.agents)

    def by_id(self) -> dict:
        return {}  # No records, so no agent is marked.

    async def send(self, agent_id: str, prompt: str, interrupt: bool = False) -> dict[str, Any]:
        agent = next(agent for agent in self.agents if agent["id"] == agent_id)
        if not agent["is_live"]:
            raise SessionError(f"Session {agent_id} isn't running.")
        self.sent.append((agent_id, prompt))
        return {"id": agent_id, "queued": True}


def agent(agent_id: str, role: str, name: str = "", is_live: bool = True) -> dict[str, Any]:
    """One agent summary, as manager.list() gives it."""
    return {"id": agent_id, "role": role, "name": name or agent_id, "is_live": is_live}
