"""Stand in for the owner's console on an isolated sessions daemon: answer one room question.

Run with the sessions project's Python and an isolated install's environment. It reports a
viewer, so no desktop dialog opens, prints "ready" once it hears events, then answers the first
room question with the label given and prints that question's event.
Used by scenario_agent.py.
"""

import asyncio
import json
import sys

from claude_sessions.config import load_settings
from claude_sessions.ipc import call_daemon, daemon_endpoint, subscribe


async def main(label: str) -> None:
    endpoint = daemon_endpoint(load_settings())
    await call_daemon(endpoint, "viewers", {"present": True})
    ready = False
    async for event in subscribe(endpoint, "console"):
        if not ready:
            print("ready", flush=True)
            ready = True
        if event["type"] == "question" and "room" in event:
            await call_daemon(
                endpoint, "answer_question", {"id": event["id"], "answers": {"1": label}}
            )
            print(json.dumps(event), flush=True)
            return


if __name__ == "__main__":
    asyncio.run(asyncio.wait_for(main(sys.argv[1]), 240))
