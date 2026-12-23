"""Fleet: managers on a test daemon whose turns run until the test ends them (throttled mode)."""

from pathlib import Path

from claude_sessions.agents import TurnEnded


class Fleet:
    """Agents whose turns run until the test ends them."""

    def __init__(self, daemon, repo: Path) -> None:
        self.daemon, self.repo = daemon, repo
        daemon.adapter.reply = lambda prompt, session_id: []

    async def start(self, prompt: str) -> str:
        """Start a manager and return its id."""
        return (await self.daemon.call("start", repo=str(self.repo), prompt=prompt))["id"]

    @property
    def mode(self):
        """The daemon's throttled mode."""
        return self.daemon.manager.throttled_mode

    async def waiting(self, count: int) -> None:
        """Wait until this many agents stand in line."""
        await self.daemon.until(lambda: self.mode.view()["waiting"] == count)

    def delivered(self, agent_id: str) -> list[str]:
        """Every prompt the agent was sent, over all its processes."""
        opened = self.daemon.adapter.sessions
        return [
            text for agent in opened if agent.spec.agent_id == agent_id for text in agent.prompts
        ]

    def agent(self, agent_id: str):
        """The fake agent behind a session."""
        return self.daemon.manager.session(agent_id).agent

    async def working_on(self, agent_id: str, *prompts: str) -> None:
        """Wait until the agent has been sent exactly these prompts so far."""
        await self.daemon.until(lambda: self.agent(agent_id).prompts == list(prompts))

    def end_turn(self, agent_id: str) -> None:
        """Let the agent's running turn finish."""
        agent = self.agent(agent_id)
        agent._events.put_nowait(TurnEnded(agent.session_id, "done", False, None, 0.0))

    async def view(self, **args: int) -> tuple[bool, int, int, int]:
        view = await self.daemon.call("throttled_mode", **args)
        return view["on"], view["agents"], view["working"], view["waiting"]
