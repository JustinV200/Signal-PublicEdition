"""`console tasks show`: print the task list in display order.

.state/tasks.json is the console's mirror of the sessions daemon's manager tasks
(server/agent_tasks.py); managers report with report_progress. rcs's `status`
text reply reads this output.
"""

import argparse

from signal_tasks import STATUS_NUMBERS, STATUS_WORDS, group_tasks, read_tasks

from signal_console.paths import STATE_DIR, TASKS_FILE


def add_tasks_parser(commands: argparse._SubParsersAction) -> None:
    """Register `console tasks show` on the top-level subparsers."""
    tasks = commands.add_parser("tasks", help="show the agents' tasks (the Tasks page)")
    actions = tasks.add_subparsers(required=True, metavar="action")

    show = actions.add_parser("show", help="print the tasks in display order")
    show.set_defaults(run=_run_show)


def _run_show(args: argparse.Namespace) -> int:
    groups = group_tasks(read_tasks(STATE_DIR / TASKS_FILE).tasks)
    rows = (*groups.active, *groups.queued, *groups.done)
    if not rows:
        print("No tasks.")
    for task in rows:
        print(_line(task.id, task.status, task.pct, task.name))
        if task.you:
            print(f"    YOU: {task.you}")
        if task.next:
            print(f"    next: {task.next}")
    return 0


def _line(task_id: str, status: str, pct: int, name: str) -> str:
    return f"[{STATUS_NUMBERS[status]} {STATUS_WORDS[status]}] {task_id}  {name}  {pct}%"
