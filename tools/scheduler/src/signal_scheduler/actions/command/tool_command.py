"""The tool_command action: start one entry of the allowed commands list, never a shell line.

`[commands]` is read once per run, and that one table is hashed, checked and launched
from, so a file swapped between a check and the launch can't slip in. Before anything
starts: the table must match the latest approval (else skipped, "not yet approved..." or
"...changed outside the dialog"), pass its checks (every argv starts with a Signal tool
CLI), and hold the item's entry, whose tool must be set up. The entry then starts as
`uv run --project tools/<tool> --frozen --no-sync <cli> <args>` from the repo root, as an
argv with no shell. It runs in the background (a mail digest run can take half an hour,
and the daemon mustn't stall), with its output in its own file under
`.state/command-logs/` (background.py). The history says "started"; when the process
ends, the run's report_end gets its exit code ("ran" for 0, else "failed"), which the
daemon logs and a chained item fires on. Past COMMAND_TIMEOUT_S its whole tree is killed.
"""

from datetime import datetime

from signal_scheduler.actions.command.background import new_log_file, start_process
from signal_scheduler.actions.runner import ActionError, ActionSkipped, RunContext, RunOutcome
from signal_scheduler.commands import (
    CommandListError,
    check_approval,
    checked_list,
    launch_argv,
    read_raw_table,
)

LOG_DIR_NAME = "command-logs"
# Longer than the slowest listed command (the mail digest's own 45-minute task limit).
COMMAND_TIMEOUT_S = 60 * 60.0
SECONDS_PER_MINUTE = 60


def end_words(name: str, returncode: int, timed_out: bool) -> tuple[str, str]:
    """How a command's run ended, for the history: ("ran" | "failed", words)."""
    if timed_out:
        minutes = COMMAND_TIMEOUT_S / SECONDS_PER_MINUTE
        return "failed", f"allowed command {name} ran over {minutes:g} minutes and was stopped"
    if returncode == 0:
        return "ran", f"allowed command {name} finished (exit code 0)"
    return "failed", f"allowed command {name} exited with code {returncode}"


def run_tool_command(context: RunContext) -> RunOutcome:
    """Start the item's allowed command.

    Raises:
        ActionSkipped: The list isn't approved as it stands.
        ActionError: The list is unreadable or invalid, the entry is gone, its tool isn't
            set up, or it can't start.
    """
    name = context.item["action"]["command"]
    try:
        raw = read_raw_table(context.config_file)
        approval = check_approval(raw, context.state_dir)
        if approval.reason:
            raise ActionSkipped(approval.reason)
        commands = checked_list(raw)
    except (CommandListError, OSError) as error:
        raise ActionError(f"couldn't check the allowed commands: {error}") from error
    if name not in commands:
        raise ActionError(f"there's no allowed command named {name}")
    report_end = context.report_end

    def on_exit(returncode: int, timed_out: bool) -> None:
        if report_end is not None:
            report_end(*end_words(name, returncode, timed_out))

    try:
        log_file = new_log_file(context.state_dir / LOG_DIR_NAME, name, datetime.now())
        pid = start_process(launch_argv(commands[name]), log_file, COMMAND_TIMEOUT_S, on_exit)
    except (OSError, ValueError) as error:
        raise ActionError(f"couldn't start {name}: {error}") from error
    words = f"started allowed command {name} (pid {pid}; output in {log_file.name})"
    return RunOutcome(words, is_running=True)


RUNNERS = {"tool_command": run_tool_command}
