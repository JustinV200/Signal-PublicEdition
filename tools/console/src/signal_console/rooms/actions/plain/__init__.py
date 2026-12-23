"""The actions that need no desktop dialog: `PLAIN`, one `Action` per route."""

from signal_console.rooms.actions.model import Action
from signal_console.rooms.actions.plain import (
    content,
    create,
    dms,
    files,
    join_confirm,
    joining,
    members,
    read_mark,
    recovery,
    report,
    work,
)

PLAIN: tuple[Action, ...] = (
    create.ACTION,
    join_confirm.ACTION,
    *joining.ACTIONS,
    *members.ACTIONS,
    *content.ACTIONS,
    *work.ACTIONS,
    read_mark.ACTION,
    report.ACTION,
    *recovery.ACTIONS,
    *files.ACTIONS,
    *dms.ACTIONS,
)

__all__ = ["PLAIN"]
