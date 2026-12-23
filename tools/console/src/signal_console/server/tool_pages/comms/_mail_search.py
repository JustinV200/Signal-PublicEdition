"""The mail page's searches: one `mail search` per account and query, as rows the page shows.

Leading `_`: discovery skips this module; `mail.py` imports it. Two queries run per `ok`
account, new inbound mail and mail sent in the last day; each row is tagged with its
direction. Sender and recipient lose the mail tool's untrusted frame here and never carry a
full address.
"""

import json
import re
from datetime import UTC, datetime
from email.utils import getaddresses, parseaddr
from typing import Any, Literal

from signal_console.server.tool_pages.comms._shared import cli, shown, unwrap_email
from signal_console.server.tool_pages.frame import ToolReadError

PROJECT = "mail"
NEW_MAIL_QUERY = "in:inbox is:unread newer_than:1d"
SENT_MAIL_QUERY = "in:sent newer_than:1d"
MAX_MESSAGES = 20
# An alias can't start with `-` (it would read as a flag) and has no spaces or shell marks.
ALIAS = re.compile(r"[A-Za-z0-9][A-Za-z0-9._@+-]{0,63}")
NAME_CHARS = 80
SUBJECT_CHARS = 200
DATE_CHARS = 40
DETAIL_CHARS = 600
UNREADABLE = "mail printed something the console can't read"
BAD_ALIAS = "this account's name can't be searched from here"

Direction = Literal["in", "out"]
# (count, messages, why it failed)
SearchResult = tuple[int | None, list[dict[str, str]], str | None]


def _display_name(name: str, address: str) -> str:
    """`name`, else `address`; an address keeps only the part before `@`."""
    label = name or address
    return shown(label.partition("@")[0] if "@" in label else label, NAME_CHARS)


# A valid address, and the one trailing `<address>` of a From text (the same rules as
# mail-digest's sender_address; tools stay standalone, so they're copied).
_VALID_ADDRESS = re.compile(r"[a-z0-9._%+-]+@[a-z0-9-]+(?:\.[a-z0-9-]+)+")
_TRAILING_ANGLE = re.compile(r"([^<>]*)<\s*([^<>\s]+)\s*>\s*")


def parse_from(text: str) -> tuple[str, str]:
    """`(display name, address)` of a `From` text, unwrapped.

    parseaddr gives up on an unquoted comma in the name (`Doe, John <j@x.example>`); then the
    single trailing `<address>` is used. Two angle pairs or none keep parseaddr's answer.
    """
    name, address = parseaddr(text)
    if _VALID_ADDRESS.fullmatch(address.lower()):
        return name, address
    angle = _TRAILING_ANGLE.fullmatch(text) if text.count("<") == text.count(">") == 1 else None
    if angle and _VALID_ADDRESS.fullmatch(angle.group(2).lower()):
        return angle.group(1).strip().strip('"').strip(), angle.group(2)
    return name, address


def sender_name(raw: object) -> str:
    """The display name of a `From` value, else the part of its address before `@`."""
    return _display_name(*parse_from(unwrap_email(str(raw))))


def _recipient_words(raw: object) -> str:
    """`Dana Reyes`, or `Dana Reyes and 2 more`: the first `To` name (else the part
    of its address before `@`) and how many others. Never a full address."""
    pairs = [
        (name, address)
        for name, address in getaddresses([unwrap_email(str(raw))])
        if name or address
    ]
    if not pairs:
        return ""
    first = _display_name(*pairs[0])
    return f"{first} and {len(pairs) - 1} more" if len(pairs) > 1 else first


def _message(row: dict[str, Any], direction: Direction) -> dict[str, str]:
    """One search row as the page shows it: when, which way, who (a name) and what."""
    inbound = direction == "in"
    return {
        "date": shown(row.get("date", ""), DATE_CHARS),
        "direction": direction,
        "from_name": sender_name(row.get("from", "")) if inbound else "",
        "to_name": "" if inbound else shown(_recipient_words(row.get("to", "")), NAME_CHARS),
        "subject": shown(unwrap_email(str(row.get("subject", ""))), SUBJECT_CHARS),
    }


async def search(alias: str, query: str, direction: Direction) -> SearchResult:
    """(count, messages, why the search failed) for one `ok` account and query."""
    if not ALIAS.fullmatch(alias):
        return None, [], BAD_ALIAS
    try:
        result = await cli.run(
            PROJECT, "search", alias, query, "--max", str(MAX_MESSAGES), "--paged"
        )
    except ToolReadError as error:
        return None, [], error.words
    if result.code != 0:
        return None, [], shown(cli.error_words(result), DETAIL_CHARS)
    try:
        page = json.loads(result.stdout)
        rows = [row for row in page["messages"] if isinstance(row, dict)]
    except (ValueError, KeyError, TypeError):
        return None, [], UNREADABLE
    total = page.get("estimated_total")
    # Gmail's estimate is the count the tab shows; without one the page's own length is.
    count = total if isinstance(total, int) and not isinstance(total, bool) else len(rows)
    return count, [_message(row, direction) for row in rows], None


def _when(message: dict[str, str]) -> datetime:
    """A message's time for sorting; no offset reads as UTC, an unparseable date sorts last."""
    try:
        moment = datetime.fromisoformat(message["date"])
    except ValueError:
        return datetime.min.replace(tzinfo=UTC)
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def newest_first(messages: list[dict[str, str]]) -> list[dict[str, str]]:
    """`messages` sorted newest first by `date` (ISO from the mail tool)."""
    return sorted(messages, key=_when, reverse=True)
