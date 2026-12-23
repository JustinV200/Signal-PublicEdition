"""Helpers for the room mark tests: a main, marked and unmarked managers, and the saved mark.

They work on a DaemonHarness (daemon/conftest.py).
"""

import asyncio
import json
from pathlib import Path
from typing import Any

from claude_sessions.daemon.owner_start import Answer

ROOM = "ab" * 32
OTHER_ROOM = "cd" * 32


async def start_main(daemon, repo: Path, **args: Any) -> str:
    """Create main and wait until it is idle; returns its id."""
    main = await daemon.call("ensure_main", repo=str(repo), **args)
    await daemon.wait_for_state(main["id"], "idle")
    return main["id"]


async def start_manager(daemon, repo: Path, **args: Any) -> str:
    """Create a manager (room_text=ROOM marks it) and wait until it is idle; returns its id."""
    args.setdefault("prompt", "a job")
    manager = await daemon.call("create_manager", repo=str(repo), **args)
    await daemon.wait_for_state(manager["id"], "idle")
    return manager["id"]


def saved(daemon) -> dict[str, Any]:
    """agents.json as it is on disk now."""
    return json.loads(daemon.records_file.read_text(encoding="utf-8"))


def saved_mark(daemon, claude_session_id: str) -> dict[str, Any] | None:
    """The mark agents.json holds for a conversation, or None."""
    entry = saved(daemon)["conversations"].get(claude_session_id)
    return None if entry is None else entry["mark"]


async def mark_of(daemon, agent_id: str) -> dict[str, Any] | None:
    """The agent's room_mark as the console sees it."""
    return (await daemon.call("status", id=agent_id))["room_mark"]


class FakeWindow:
    """owner_start's confirm window: records what it shows, and answers when told to.

    `answer` is what it returns once `release` is set (set by default); an Exception
    there is raised.
    """

    def __init__(self) -> None:
        self.answer: Answer | Exception = Answer.DENIED
        self.shown: list[str] = []
        self.release = asyncio.Event()
        self.release.set()

    async def show(self, title: str, message: str) -> Answer:
        self.shown.append(message)
        await self.release.wait()
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer
