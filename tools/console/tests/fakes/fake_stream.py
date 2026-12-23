"""A fake daemon client for the stream bridge: scripted subscriptions, canned op answers.

Each `subscribe()` plays the next script: its dicts are yielded as daemon lines,
an exception is raised there (a dropped connection), and an asyncio.Queue is
read line by line for ever. Once the scripts run out a subscription stays open
and quiet. `call()` records the op and answers `tree` with TREE and
`set_full_auto` with off.
"""

import asyncio
from collections.abc import AsyncIterator
from typing import Any

from signal_console.agents.client import DaemonRefused

TREE = {
    "main": {"id": "main-id", "role": "main", "state": "idle", "repo_path": "C:\\Signal"},
    "managers": [],
}


class FakeStream:
    """Stands in for DaemonClient in AgentBridge."""

    def __init__(self, *scripts: list[Any]) -> None:
        self.scripts = list(scripts)
        self.subscribes = 0
        self.calls: list[tuple[str, Any]] = []
        # What `throttled_mode` answers; None: a daemon too old to know it.
        self.throttled: dict[str, Any] | None = None

    async def subscribe(self, client: str) -> AsyncIterator[dict[str, Any]]:
        self.subscribes += 1
        script = self.scripts.pop(0) if self.scripts else [asyncio.Queue()]
        for item in script:
            if isinstance(item, Exception):
                raise item
            if isinstance(item, asyncio.Queue):
                while True:
                    yield await item.get()
            yield item

    async def call(self, op: str, args: dict[str, Any] | None = None) -> Any:
        self.calls.append((op, args))
        if op == "tree":
            return TREE
        if op == "set_full_auto":
            return {"full_auto": False}
        if op == "throttled_mode" and self.throttled is None:
            raise DaemonRefused("unknown op 'throttled_mode'")
        if op == "throttled_mode":
            return dict(self.throttled)
        return {}
