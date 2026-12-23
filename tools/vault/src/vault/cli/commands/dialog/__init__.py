"""`vault dialog add|password|edit|remove`: the vault's own window or Allow dialog.

For the console and agents. No secret is ever on the command line; one JSON reply
line comes back. Pass every option as one `--opt=value` item: the password-flag guard
in main refuses any argv item starting with -p or /p, and argparse would read a leading
"-" as an option. Never name an option starting with --p for the same reason.
"""

import argparse

from vault.audit import EVENT_ADD, EVENT_EDIT, EVENT_PASSWORD, EVENT_REMOVE
from vault.cli.commands.dialog.add import run_add
from vault.cli.commands.dialog.common import run_dialog_command
from vault.cli.commands.dialog.edit import run_edit
from vault.cli.commands.dialog.password import run_password
from vault.cli.commands.dialog.remove import run_remove
from vault.cli.context import CliContext
from vault.dialogs.requests import VIA_AGENT, VIA_PAGE
from vault.store import POLICY_CONFIRM_ALWAYS, POLICY_CONFIRM_NEVER

NAME = "dialog"
HELP = (
    "Open the vault's own window to add, edit or remove a login "
    "(for the console and agents; no secret on the command line)."
)
CONFIRM_CHOICES = (POLICY_CONFIRM_ALWAYS, POLICY_CONFIRM_NEVER)
# kind -> (audit event, runner)
_KINDS = {
    "add": (EVENT_ADD, run_add),
    "password": (EVENT_PASSWORD, run_password),
    "edit": (EVENT_EDIT, run_edit),
    "remove": (EVENT_REMOVE, run_remove),
}


def _add_meta_arguments(parser: argparse.ArgumentParser, *, confirm_required: bool) -> None:
    """The name, origin and confirm options that `add` and `edit` share."""
    parser.add_argument("--name", required=True, help="Display name.")
    parser.add_argument("--origin", required=True, action="append", help="An exact https origin.")
    parser.add_argument(
        "--confirm",
        choices=CONFIRM_CHOICES,
        required=confirm_required,
        default=None if confirm_required else POLICY_CONFIRM_ALWAYS,
        help="Fill policy: always asks each time, never fills without asking.",
    )


def add_arguments(parser: argparse.ArgumentParser) -> None:
    """Add the nested add, password, edit and remove subcommands."""
    kinds = parser.add_subparsers(dest="kind", required=True, metavar="KIND")
    for kind in _KINDS:
        sub = kinds.add_parser(kind, help=f"{kind} a login")
        sub.add_argument("id", help="The credential id.")
        if kind in ("add", "edit"):
            _add_meta_arguments(sub, confirm_required=kind == "edit")
        sub.add_argument("--via", choices=(VIA_PAGE, VIA_AGENT), default="", help="Who asked.")


def run(args: argparse.Namespace, context: CliContext) -> int:
    """Run the chosen dialog command. Returns 0 when it succeeded, else 1."""
    event, runner = _KINDS[args.kind]
    return run_dialog_command(context, event, args.id, args.via, lambda: runner(args, context))
