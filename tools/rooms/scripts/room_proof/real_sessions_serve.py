"""A proof's own sessions daemon on the real Claude CLI, until stdin closes.

Run by sessions_env.real_sessions under the sessions project, not the rooms one. It reuses the
sessions room smoke's daemon: its own port and state folder under `temp`, only the room runs
service, no approval dialog and nothing in the brief.

  python real_sessions_serve.py <temp folder>
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "sessions" / "scripts"))

import room_run_smoke_daemon as harness  # noqa: E402

PORT_PREFIX = "PORT="


async def main(temp: Path) -> None:
    """Serve, print the port, and shut the daemon down once stdin closes."""
    # The room, model and time limit only matter to the smoke's own `start`, which isn't used.
    async with harness.serving(temp, "", "haiku", 0) as smoke:
        print(f"{PORT_PREFIX}{smoke.endpoint.port}", flush=True)
        await asyncio.to_thread(sys.stdin.read)


if __name__ == "__main__":
    asyncio.run(main(Path(sys.argv[1])))
