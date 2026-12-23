"""A stand-in for `scheduler ...` and for a tool's `<tool> schedules ...` (a real child process).

Run as `fake_scheduler_cli.py <folder> <args...>`. Canned answers come from files in
<folder>: `<key>.json` is printed to stdout, `<key>-stderr` to stderr and `<key>-exit` is
the exit code (default 0). The key is the scheduler subcommand (`list`, `check`, `history`,
`commands-list`, `commands-set`...), or `<tool>-<command>` when the first argument is a tool
(`<tool>-schedules`, `mail-accounts`).
Every call is written to its own file in <folder>/calls/ (calls run at the same time) as
{key, argv, stdin, token}.
"""

import json
import os
import sys
import time
from pathlib import Path

SCHEDULER_COMMANDS = {
    "list", "check", "history", "preview", "add", "edit", "pause", "resume", "delete", "run",
}  # fmt: skip

folder, args = Path(sys.argv[1]), sys.argv[2:]
if args[0] == "commands":
    key = f"commands-{args[1]}"
elif args[0] in SCHEDULER_COMMANDS:
    key = args[0]
else:
    key = f"{args[0]}-{args[1]}"
stdin = "" if sys.stdin is None or sys.stdin.isatty() else sys.stdin.read()
call = {"key": key, "argv": args, "stdin": stdin, "token": os.environ.get("SIGNAL_SCHEDULER_TOKEN")}
(folder / "calls").mkdir(exist_ok=True)
(folder / "calls" / f"{time.time_ns()}-{os.getpid()}.json").write_text(json.dumps(call))
for suffix, stream in ((".json", sys.stdout), ("-stderr", sys.stderr)):
    canned = folder / f"{key}{suffix}"
    if canned.exists():
        print(canned.read_text(encoding="utf-8").strip(), file=stream)
exit_file = folder / f"{key}-exit"
sys.exit(int(exit_file.read_text()) if exit_file.exists() else 0)
