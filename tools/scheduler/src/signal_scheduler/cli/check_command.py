"""`scheduler check`: the health line `setup status` reads (setup's verify.py contract).

It prints one line of JSON and needs no token. Healthy (exit 0): {"words": "daemon
running · 7 schedules, next 08:00"}. Not healthy (exit 1): the words, a "fix" and the
"command" that fixes it, when the daemon isn't running or writes are off (no write
token: the daemon writes one at every start), or its items file can't be read. It always
prints JSON, so setup's verify can read it.
"""

import argparse
import json
from datetime import datetime

from signal_scheduler.cli.env import CliEnv
from signal_scheduler.cli.output import EXIT_OK, EXIT_REFUSED
from signal_scheduler.daemon import is_daemon_running
from signal_scheduler.store import ItemStore, StoreError, read_token
from signal_scheduler.triggers import trigger_kind

DOT = "·"
DAEMON_COMMAND = "uv run --project tools/scheduler --frozen --no-sync scheduler daemon"
NOT_RUNNING = {
    "words": "installed, daemon not running",
    "fix": "Start it with setup, or run it in a terminal.",
    "command": DAEMON_COMMAND,
}
BROKEN_STORE = {
    "words": "daemon running, but its schedules file can't be read",
    "fix": "Fix or remove tools/scheduler/.state/items.json; the daemon keeps its last good copy.",
}
WRITES_OFF = {
    "words": "daemon running, but writes are off: it has no write token",
    "fix": "Restart the scheduler daemon.",
    "command": DAEMON_COMMAND,
}


def run_check(args: argparse.Namespace, env: CliEnv) -> int:
    """Print the health line. Returns EXIT_OK when healthy, else EXIT_REFUSED."""
    if not is_daemon_running(env.state_dir):
        return _say(env, NOT_RUNNING, EXIT_REFUSED)
    if read_token(env.state_dir) is None:
        return _say(env, WRITES_OFF, EXIT_REFUSED)
    try:
        stored = ItemStore(env.state_dir).load()
    except (StoreError, OSError) as error:
        return _say(
            env, {**BROKEN_STORE, "words": f"{BROKEN_STORE['words']} ({error})"}, EXIT_REFUSED
        )
    items = [item for item in stored if not item.get("paused")]
    count = f"{len(items)} schedule{'' if len(items) == 1 else 's'}"
    soonest = _soonest_run(items, env)
    next_words = f", next {_say_when(soonest, env.now)}" if soonest else ""
    return _say(env, {"words": f"daemon running {DOT} {count}{next_words}"}, EXIT_OK)


def _soonest_run(items: list[dict], env: CliEnv) -> datetime | None:
    runs = []
    for item in items:
        kind = trigger_kind(item["trigger"]["kind"])
        if kind is not None and kind.next_runs is not None:
            runs += kind.next_runs(item["trigger"], env.now, 1, env.tz)
    return min(runs, default=None)


def _say_when(moment: datetime, now: datetime) -> str:
    """The time as HH:MM today, with the weekday ("Wed 08:00") on another day."""
    local = moment.astimezone(now.tzinfo)
    return f"{local:%H:%M}" if local.date() == now.date() else f"{local:%a %H:%M}"


def _say(env: CliEnv, line: dict, code: int) -> int:
    # ASCII-only JSON, so any console code page carries it.
    env.stdout.write(json.dumps(line) + "\n")
    return code
