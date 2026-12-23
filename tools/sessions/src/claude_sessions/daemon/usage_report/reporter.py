"""UsageReporter: sends plan windows and turn cost to the usage tool's `usage record`.

Reports coalesce: while one `usage record` process runs, newer windows replace the
pending ones and costs add up, and they go out together in the next run. So there is
never more than one process at a time, and a burst of events costs two runs at most.
"""

import asyncio
import json
import logging
from collections.abc import Awaitable, Callable, Mapping

from claude_sessions.daemon.usage_report.run import run_usage_command

logger = logging.getLogger(__name__)

RECORD_TIMEOUT_S = 30.0
STREAM_SOURCE = "stream"

# Sends one payload to `usage record`; raises on failure. Tests pass a fake.
RunUsageRecord = Callable[[bytes], Awaitable[None]]


async def run_usage_record(payload: bytes) -> None:
    """Pipe the payload to `usage record`.

    Raises:
        RuntimeError: It exited non-zero.
        TimeoutError: It took longer than RECORD_TIMEOUT_S (it is killed).
        OSError: It couldn't be started.
    """
    await run_usage_command(["record"], payload, RECORD_TIMEOUT_S)


class UsageReporter:
    """Coalesces reports and drains them to the usage tool, one process at a time."""

    def __init__(self, run: RunUsageRecord = run_usage_record) -> None:
        """Start with nothing pending."""
        self._run = run
        self._windows: dict[str, dict[str, float]] | None = None
        self._cost_usd = 0.0
        self._drain: asyncio.Task[None] | None = None

    def report_windows(self, windows: Mapping[str, tuple[float, int]]) -> None:
        """Queue plan windows ({name: (utilization, resets_at epoch s)}); the latest wins."""
        self._windows = {
            name: {"utilization": used, "resets_at": resets_at}
            for name, (used, resets_at) in windows.items()
        }
        self._ensure_drain()

    def add_cost(self, usd: float) -> None:
        """Queue cost (USD) to add to today's ledger."""
        self._cost_usd += usd
        self._ensure_drain()

    async def close(self) -> None:
        """Wait for everything queued to be sent (for shutdown)."""
        while self._drain is not None:
            await asyncio.wait({self._drain})

    def _ensure_drain(self) -> None:
        """Start the drain task unless one is running (it picks up what's pending)."""
        if self._drain is None:
            self._drain = asyncio.get_running_loop().create_task(self._drain_pending())

    async def _drain_pending(self) -> None:
        """Send pending reports until none are left."""
        try:
            while self._windows is not None or self._cost_usd > 0:
                payload = self._take_payload()
                try:
                    await self._run(payload)
                except Exception as error:
                    # shortcut: a dropped cost is lost from the ledger; add a retry if totals drift.
                    logger.warning("Reporting usage failed: %s: %s", type(error).__name__, error)
        finally:
            self._drain = None

    def _take_payload(self) -> bytes:
        """The pending report as `usage record` JSON; clears what is pending."""
        record: dict[str, object] = {"source": STREAM_SOURCE}
        if self._windows is not None:
            record["windows"] = self._windows
        if self._cost_usd > 0:
            record["cost_usd"] = self._cost_usd
        self._windows, self._cost_usd = None, 0.0
        return json.dumps(record).encode("utf-8")
