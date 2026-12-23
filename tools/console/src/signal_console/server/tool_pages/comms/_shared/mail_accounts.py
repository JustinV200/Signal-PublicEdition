"""The mail tool's accounts (alias and email), for the schedule page's mail trigger and the
Select lists of settings that name an account.

Lives in comms (the mail tool's group); the schedule page imports it from there, never the
reverse.
"""

import json

from signal_console.server.tool_pages.comms._shared import cli
from signal_console.server.tool_pages.frame import ToolReadError

MAX_MAIL_ACCOUNTS = 50
MAIL_UNREADABLE = "mail printed something the console can't read"


async def read_mail_accounts() -> list[dict[str, str]]:
    """`mail accounts --json` as `[{alias, email}]` (at most 50; never the status detail).

    Raises:
        ToolReadError: mail failed, printed no JSON list, or couldn't be run.
    """
    result = await cli.run("mail", "accounts", "--json")
    if result.code != 0:
        raise ToolReadError(cli.error_words(result))
    try:
        rows = json.loads(result.stdout)
    except ValueError:
        rows = None
    if not isinstance(rows, list):
        raise ToolReadError(MAIL_UNREADABLE)
    accounts = [
        {"alias": row["alias"], "email": row["email"] if isinstance(row.get("email"), str) else ""}
        for row in rows
        if isinstance(row, dict) and isinstance(row.get("alias"), str)
    ]
    return accounts[:MAX_MAIL_ACCOUNTS]
