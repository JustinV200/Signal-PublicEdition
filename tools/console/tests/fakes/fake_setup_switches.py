"""A stand-in for tools/setup's `status --json`, `list`, `active`, `config` and `autostart`.

Canned answers come from files in its working directory, one per command: `status.json`,
`list.json`, `active.json`, `config.json` and `autostart.json`, printed for that command
(a write, `autostart <tool> ...`, uses `autostart-write` instead, so a list read and a
write can answer differently; the config file answers `--list` and `--set` alike).
`<command>-exit` holds that command's exit code (default 0), and `<command>-stderr` a line
printed after the answer, and `<command>-delay` a float of seconds it sleeps before printing (so
a test costs time like the real CLI). Every call's
arguments are appended to `calls.jsonl` there, so a test sees what the console ran.
"""

import json
import os
import sys
import time
from pathlib import Path

args = sys.argv[1:]
# Several calls run at once in a speed test; a lock file keeps their log lines whole.
_give_up = time.monotonic() + 5
while True:
    try:
        os.close(os.open("calls.lock", os.O_CREAT | os.O_EXCL))
        break
    # Windows raises PermissionError while another call is deleting the lock.
    except (FileExistsError, PermissionError):
        if time.monotonic() > _give_up:
            break  # a stale lock must not hang a test
        time.sleep(0.01)
try:
    with Path("calls.jsonl").open("a", encoding="utf-8") as log:
        log.write(json.dumps(args) + "\n")
finally:
    Path("calls.lock").unlink(missing_ok=True)
command = args[0]
if command == "autostart" and len(args) > 1:
    command = "autostart-write"  # `autostart <tool> off|on|remove|set`: its own canned answer
delay = Path(f"{command}-delay")
if delay.exists():
    time.sleep(float(delay.read_text()))
canned = Path(f"{command}.json")
if canned.exists():
    print(canned.read_text(encoding="utf-8"))
words = Path(f"{command}-stderr")
if words.exists():
    print(words.read_text(encoding="utf-8").strip())
exit_file = Path(f"{command}-exit")
sys.exit(int(exit_file.read_text()) if exit_file.exists() else 0)
