"""`scheduler commands list|set`: the allowed tool commands, for the page's Advanced block.

`list` (a read, no token) prints the list as config.toml holds it and where it stands:
"approved" (with when), "not_approved" or "changed", and the `tool_clis` a command may
start. The hashes are never printed.
`set` (a write: the dispatcher has checked the token) reads the new list as JSON on stdin
and hands it to the guarded setter, which asks on the desktop and saves only on Allow.
"""

import argparse
import json

from signal_scheduler.cli.env import CliEnv
from signal_scheduler.cli.json_input import read_json
from signal_scheduler.cli.output import done, invalid
from signal_scheduler.commands import (
    APPROVED,
    CHANGED,
    TOOL_CLIS,
    CommandFiles,
    check_approval,
    read_raw_table,
    set_commands,
)

STATE_WORDS = {
    APPROVED: "Approved",
    CHANGED: "Changed outside the dialog: tool commands won't run until it's approved again",
}
NOT_APPROVED_WORDS = "Not yet approved"


def run_commands_list(args: argparse.Namespace, env: CliEnv) -> int:
    """Print the list and its approval state.

    Raises:
        CommandListError: config.toml can't be read (the dispatcher words it).
    """
    raw = read_raw_table(env.config_file)  # one read: the list shown is the list checked
    approval = check_approval(raw, env.state_dir)
    # A hand-edited table may hold TOML dates or times; show them as text.
    commands = json.loads(json.dumps(raw, default=str))
    payload = {
        "commands": commands,
        "state": approval.state,
        "approved_at": approval.approved_at,
        "tool_clis": sorted(TOOL_CLIS),  # the tools a command may start, for the page's select
    }
    heading = STATE_WORDS.get(approval.state, NOT_APPROVED_WORDS)
    if approval.approved_at:
        heading += f" {approval.approved_at}"
    entries = commands.items() if isinstance(commands, dict) else []
    lines = [f"  {name}: {argv}" for name, argv in entries]
    return done(env, args.json, payload, "\n".join([heading, *lines]))


def run_commands_set(args: argparse.Namespace, env: CliEnv) -> int:
    """Ask on the desktop, then save and approve the list read on stdin, or change nothing.

    Raises:
        CommandListError, LockTimeoutError, OSError: The files couldn't be read or written.
    """
    raw, errors = read_json(env, "commands")
    if errors:
        return invalid(env, args.json, errors)
    files = CommandFiles(env.state_dir, env.config_file)
    result = set_commands(raw, files, env.now, env.ask_owner)
    if not result.is_saved:
        return invalid(env, args.json, result.errors, heading="Not saved.")
    return done(env, args.json, {"commands": raw}, "Saved and approved the allowed commands.")
