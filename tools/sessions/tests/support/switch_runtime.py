"""What the randomized switch test runs on: a virtual clock and a store that is checked."""

import asyncio
import selectors
from pathlib import Path
from typing import Any

from claude_sessions.agents import LaunchSpec
from claude_sessions.daemon import SessionStore
from claude_sessions.daemon.context import running_keeper


class VirtualLoop(asyncio.SelectorEventLoop):
    """An event loop whose clock jumps to the next timer instead of waiting for it."""

    def __init__(self) -> None:
        selector = selectors.DefaultSelector()
        super().__init__(selector)
        self.now = 0.0
        # The loop takes the OS clock's (coarse on Windows), which fires short timers early.
        self._clock_resolution = 1e-9
        real_select = selector.select

        def select(timeout: float | None = None) -> list:
            events = real_select(0)
            if not events:
                if timeout is None:
                    raise RuntimeError("deadlock: nothing is ready or scheduled")
                self.now += timeout
            return events

        selector.select = select

    def time(self) -> float:
        return self.now


class CheckedStore(SessionStore):
    """Checks the file at every save, not only between actions."""

    def __init__(self, path: Path, sequence: Any) -> None:
        super().__init__(path)
        self.sequence = sequence
        self.is_dead = False

    def save(self, records) -> None:
        records = list(records)
        if self.is_dead:
            return  # A crashed daemon writes nothing more.
        for record in records:
            if not record.claude_session_id:  # load() would drop the agent altogether.
                self.sequence.world.violations.append(f"saved {record.id} with no conversation")
        super().save(records)
        self.sequence.check_file()


async def eager_launch(session) -> None:
    """Some other caller of launch(), trying at every step of a switch."""
    for _ in range(200):
        if session.hold is None:
            return
        if not session.is_live:
            record = session.record
            spec = LaunchSpec(Path(record.repo_path), record.model, "default",
                              resume=record.claude_session_id)  # fmt: skip
            session.launch("intruder", spec)
        await asyncio.sleep(0)


async def clear_agent(agent: str) -> None:
    running_keeper().clear(agent)
