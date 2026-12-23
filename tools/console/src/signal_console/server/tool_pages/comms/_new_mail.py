"""new_mail: unread personal mail of the last day, for a desktop shell's notifications.

Leading `_`: discovery skips this module. Gmail's own categories leave out promotions, social
mail and updates. A sender in mail-digest's `[triage] always_senders` is marked chosen, one in
`skip_senders` is left out, so there is one place to say whose mail matters. One read a
minute at most (MinuteCache), shared by every caller.
"""

import asyncio
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from signal_console.paths import REPO_ROOT
from signal_console.server.tool_pages.comms._mail_search import (
    ALIAS,
    DATE_CHARS,
    DETAIL_CHARS,
    NAME_CHARS,
    PROJECT,
    SUBJECT_CHARS,
    UNREADABLE,
    parse_from,
    sender_name,
)
from signal_console.server.tool_pages.comms._shared import (
    MinuteCache,
    cli,
    shown,
    toml_value,
    unwrap_email,
)
from signal_console.server.tool_pages.comms._shared.mail_accounts import read_mail_accounts
from signal_console.server.tool_pages.frame import ToolReadError

QUERY = (
    "in:inbox is:unread newer_than:1d "
    "-category:promotions -category:social -category:updates -category:forums"
)
MAX_PER_ACCOUNT = 20
ID_CHARS = 40
TRIAGE_FILE = REPO_ROOT / "tools" / "mail-digest" / "mail-digest.toml"

_cache: MinuteCache[dict[str, Any]] = MinuteCache()


async def new_mail() -> dict[str, Any]:
    """`{messages: [{id, account, address, from, subject, at, isChosen}], errors: [text]}`.

    `account` is the mail tool's alias and `address` its email, so a shell can open the message.

    `errors` has one line per account that couldn't be read; the others still answer.

    Raises:
        ToolReadError: The mail tool couldn't list its accounts.
    """
    return await _cache.get(datetime.now(UTC), _read)


async def _read() -> dict[str, Any]:
    found = await asyncio.gather(
        *(
            _account(row["alias"], row["email"])
            for row in await read_mail_accounts()
            if ALIAS.fullmatch(row["alias"])
        ),
        return_exceptions=True,
    )
    messages: list[dict[str, Any]] = []
    errors: list[str] = []
    for outcome in found:
        if isinstance(outcome, ToolReadError):
            errors.append(outcome.words)
        elif isinstance(outcome, BaseException):
            raise outcome
        else:
            messages += outcome
    return {"messages": messages, "errors": errors}


async def _account(alias: str, address: str) -> list[dict[str, Any]]:
    """One account's new messages, skipped senders left out.

    Raises:
        ToolReadError: The search failed or printed something unreadable.
    """
    result = await cli.run(PROJECT, "search", alias, QUERY, "--max", str(MAX_PER_ACCOUNT))
    if result.code != 0:
        raise ToolReadError(shown(cli.error_words(result), DETAIL_CHARS))
    try:
        rows = [row for row in json.loads(result.stdout) if isinstance(row, dict)]
    except (ValueError, TypeError) as error:
        raise ToolReadError(UNREADABLE) from error
    chosen, skipped = _senders("always_senders"), _senders("skip_senders")
    messages = []
    for row in rows:
        sender = parse_from(unwrap_email(str(row.get("from", ""))))[1].lower()
        is_chosen = _is_from(sender, chosen)
        if is_chosen or not _is_from(sender, skipped):
            messages.append(_message(alias, row, is_chosen) | {"address": address})
    return messages


def _message(alias: str, row: dict[str, Any], is_chosen: bool) -> dict[str, Any]:
    return {
        "id": shown(row.get("id", ""), ID_CHARS),
        "account": shown(alias, NAME_CHARS),
        "from": sender_name(row.get("from", "")),
        "subject": shown(unwrap_email(str(row.get("subject", ""))), SUBJECT_CHARS),
        "at": shown(row.get("date", ""), DATE_CHARS),
        "isChosen": is_chosen,
    }


def _senders(key: str, path: Path | None = None) -> list[str]:
    """mail-digest's `[triage]` list `key`: addresses, or `@domain` for a whole domain."""
    entries = toml_value(path or TRIAGE_FILE, f"triage.{key}", [])
    return [entry.strip().lower() for entry in entries if isinstance(entry, str)]


def _is_from(address: str, rules: list[str]) -> bool:
    """Whether a rule names `address`, or its domain or a parent of it (mail-digest's rule)."""
    domain = "." + address.rpartition("@")[2]
    return any(
        domain.endswith("." + rule[1:]) if rule.startswith("@") else address == rule
        for rule in rules
        if len(rule) > 1
    )
