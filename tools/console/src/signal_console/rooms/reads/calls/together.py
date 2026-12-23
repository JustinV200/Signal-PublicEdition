"""Run reads at once; when one fails, the others are stopped and not left holding read slots.

Part of rooms/reads/calls.
"""

import asyncio
from collections.abc import Awaitable
from typing import Any


async def together(*reads: Awaitable[Any]) -> list[Any]:
    """Every result, in order.

    Raises:
        Exception: The first failure, after the other reads were cancelled and awaited.
    """
    tasks = [asyncio.ensure_future(read) for read in reads]
    try:
        return await asyncio.gather(*tasks)
    finally:
        for task in tasks:
            task.cancel()  # does nothing to a finished one
        await asyncio.gather(*tasks, return_exceptions=True)
