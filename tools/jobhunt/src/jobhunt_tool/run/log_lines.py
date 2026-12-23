"""The exact log lines a run writes and status and stop read.

Keep in step with run.ps1, status.ps1 and stop.ps1: they read and write the same words.
"""

# Logs holding one of these aren't real runs, so status and stop pass over them.
SKIP_LINES = (
    "dry run: not starting claude",
    "lock held by another run",
    "paused: not starting claude",
)
# A run that couldn't start.
START_FAIL_LINES = (
    "claude executable not found",
    "couldn't open the lock file",
    "couldn't read jobhunt's settings",
)
# Followed by the words saying why (Linux only).
NOT_STARTED = "didn't start: "
END_WORDS = "run ended with code"
STOP_LINE = "stopped by the owner from the console"
