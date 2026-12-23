"""A fake setup runner for the snapshot cache's tests: canned JSON per command, no process.

`status` filters its canned rows by `--only`, can be held on an `asyncio.Event` (`gate`) and
records every call's args and background flag, plus the peak number of calls running at once.
"""

import asyncio
import json
from typing import Any


class FakeRunner:
    """Stands in for SetupRunner: `run(call, on_line)` prints the canned JSON of the command."""

    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self.rows = rows
        self.tasks: list[dict[str, Any]] = []
        self.calls: list[tuple[list[str], bool]] = []
        self.gate: asyncio.Event | None = None
        self.running = 0
        self.peak = 0

    async def run(self, call, on_line) -> int:
        self.calls.append((call.args, call.is_background))
        self.running += 1
        self.peak = max(self.peak, self.running)
        try:
            if self.gate is not None and call.args[0] == "status":
                await self.gate.wait()
            for line in json.dumps(self._answer(call.args), indent=2).splitlines():
                await on_line(line)
        finally:
            self.running -= 1
        return 0

    def _answer(self, args: list[str]) -> Any:
        if args[0] == "autostart":
            return self.tasks
        if "--only" in args:
            only = args[args.index("--only") + 1].split(",")
            return [row for row in self.rows if row["id"] in only]
        return self.rows
