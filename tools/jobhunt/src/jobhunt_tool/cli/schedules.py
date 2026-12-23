"""`jobhunt schedules [--json]` and `jobhunt schedules <action> <id>`: the contract's CLI side."""

import json
from argparse import Namespace
from datetime import datetime

from jobhunt_tool import paths
from jobhunt_tool.contract import run_action, schedules_json
from jobhunt_tool.errors import Refused
from jobhunt_tool.schedule import read_task_state, read_task_times
from jobhunt_tool.settings import load_settings


def schedules_command(args: Namespace) -> int:
    """Print the contract's JSON, or do the action. Raises Refused or ConfigError."""
    if not args.action:
        settings = load_settings(paths.CONFIG_PATH)
        now = datetime.now().astimezone()
        state = read_task_state()
        # Read the task's times only when there is a task to disagree with.
        times = read_task_times() if state in ("on", "off") else None
        print(json.dumps(schedules_json(settings, state, now, times)))
        return 0
    if not args.schedule_id:
        raise Refused(f"name the schedule to {args.action}")
    options = {"every-hours": args.every_hours} if args.every_hours is not None else {}
    return run_action(args.action, args.schedule_id, args.when, options)
