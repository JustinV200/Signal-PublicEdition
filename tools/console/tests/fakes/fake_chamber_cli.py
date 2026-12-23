"""A stand-in for `analysis-chamber list|status|cancel|check` (a real child process).

Canned answers come from files in its working directory: `<command>.json` is printed to
stdout, `<command>-stderr` to stderr, `<command>-exit` is the exit code (default 0). Every
call's arguments are appended to `calls.jsonl` there.
"""

import json
import sys
from pathlib import Path

args = sys.argv[1:]
with Path("calls.jsonl").open("a", encoding="utf-8") as log:
    log.write(json.dumps(args) + "\n")
command = args[0]
for suffix, stream in ((".json", sys.stdout), ("-stderr", sys.stderr)):
    canned = Path(f"{command}{suffix}")
    if canned.exists():
        print(canned.read_text(encoding="utf-8").strip(), file=stream)
exit_file = Path(f"{command}-exit")
sys.exit(int(exit_file.read_text()) if exit_file.exists() else 0)
