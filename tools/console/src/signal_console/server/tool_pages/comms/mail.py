"""The mail page's data: each account's status, its newest unread mail and the mail it sent.

`view` reads `mail accounts --json`, then two `mail search ... --paged` per `ok` account (new
inbound mail, and mail sent in the last day; `_mail_search.py`), at most once a minute
(MinuteCache). Each message says which way it went. Sender, recipient and subject lose the
mail tool's untrusted frame there and never carry a full address. A read that sees an
account's status change, or a rise in either count, writes an activity row tagged with the
account (and the direction, for counts); the first read is only the baseline. `advanced` is
the accounts and downloads folders, the client file and the send-confirm setting.
`choices["accounts"]` is the mail accounts as a settings Select list.
"""

import asyncio
import json
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from signal_console.server.tool_pages.comms._mail_search import (
    BAD_ALIAS,  # noqa: F401 (the tests reach it as mail.BAD_ALIAS)
    DETAIL_CHARS,
    NAME_CHARS,
    NEW_MAIL_QUERY,
    SENT_MAIL_QUERY,
    UNREADABLE,
    SearchResult,
    newest_first,
    search,
)
from signal_console.server.tool_pages.comms._shared import (
    MinuteCache,
    cli,
    repo_path,
    shown,
    toml_value,
)
from signal_console.server.tool_pages.comms._shared.mail_accounts import read_mail_accounts
from signal_console.server.tool_pages.frame import ProviderContext, ToolReadError

PROJECT = "mail"
DEFAULT_DOWNLOADS = ".downloads"
# What the page and the activity rows call each status `mail accounts` prints.
STATUS_WORDS = {
    "ok": "ok",
    "needs re-auth": "needs sign-in",
    "offline": "offline",
    "error": "error",
}


async def _account_rows() -> list[dict[str, Any]]:
    """`mail accounts --json` as dicts.

    Raises:
        ToolReadError: The command failed or printed something that isn't a list.
    """
    result = await cli.run(PROJECT, "accounts", "--json")
    if result.code != 0:
        raise ToolReadError(shown(cli.error_words(result), DETAIL_CHARS))
    try:
        rows = json.loads(result.stdout)
    except ValueError as error:
        raise ToolReadError(UNREADABLE) from error
    if not isinstance(rows, list):
        raise ToolReadError(UNREADABLE)
    return [row for row in rows if isinstance(row, dict) and isinstance(row.get("alias"), str)]


class MailProvider:
    """Provides the mail page."""

    tool = PROJECT

    def __init__(self) -> None:
        self._cache: MinuteCache[dict[str, Any]] = MinuteCache()
        # The accounts last served by alias (None until the first read): the diff baseline.
        self._last: dict[str, dict[str, Any]] | None = None

    async def view(self, ctx: ProviderContext) -> dict[str, Any]:
        """The accounts with their new and sent counts and newest messages.

        Raises:
            ToolReadError: `mail accounts` failed or printed something unreadable.
        """
        return await self._cache.get(ctx.now(), lambda: self._read(ctx))

    async def _read(self, ctx: ProviderContext) -> dict[str, Any]:
        rows = await _account_rows()
        found = await asyncio.gather(*(_searches(row) for row in rows))
        accounts = [
            {
                "alias": shown(row["alias"], NAME_CHARS),
                "email": shown(row.get("email", ""), NAME_CHARS),
                "status": shown(row.get("status", ""), NAME_CHARS),
                "detail": shown(row.get("detail", ""), DETAIL_CHARS),
                "new_count": inbound[0],
                "sent_count": sent[0],
                "messages": newest_first(inbound[1] + sent[1]),
                "search_error": inbound[2],
                "sent_error": sent[2],
            }
            for row, (inbound, sent) in zip(rows, found, strict=True)
        ]
        by_alias = {account["alias"]: account for account in accounts}
        if self._last is not None:  # the first read is only the baseline
            _record_changes(ctx, self._last, by_alias)
        self._last = by_alias
        return {"read_at": ctx.now().isoformat(), "accounts": accounts}

    @property
    def choices(self) -> dict[str, Callable[[ProviderContext], Awaitable[dict[str, Any]]]]:
        """The Select lists other pages' settings read: the mail accounts."""
        return {"accounts": self.accounts}

    async def accounts(self, ctx: ProviderContext) -> dict[str, Any]:
        """The accounts as Select options valued by address (alias when it has none).

        Raises:
            ToolReadError: `mail accounts` failed or printed something unreadable.
        """
        rows = await read_mail_accounts()
        options = [
            {
                "value": row["email"] or row["alias"],
                "label": f"{row['alias']} ({row['email']})" if row["email"] else row["alias"],
                "group": "",
            }
            for row in rows
        ]
        empty = "" if options else "No mail accounts yet. Add one on the Mail page."
        return {"options": options, "missing": "not a mail account here", "empty": empty}

    async def advanced(self, ctx: ProviderContext) -> dict[str, Any]:
        """The accounts and downloads folders, the client file and the send gate."""
        view = await self.view(ctx)
        tool_dir = ctx.repo_root / "tools" / PROJECT
        state = tool_dir / ".state"
        config = state / "mail.toml"
        folder = Path(toml_value(config, "downloads.folder", DEFAULT_DOWNLOADS))
        downloads = folder if folder.is_absolute() else tool_dir / folder
        return {
            "accounts_saved": len(view["accounts"]),
            "accounts_dir": repo_path(state / "accounts", ctx.repo_root),
            "client_file": {
                "path": repo_path(state / "google_client.json", ctx.repo_root),
                "present": (state / "google_client.json").is_file(),
            },
            "downloads": {
                "path": repo_path(downloads, ctx.repo_root),
                "files": await asyncio.to_thread(_count_files, downloads),
            },
            "send_confirm": toml_value(config, "send.confirm", True),
        }


async def _searches(row: dict[str, Any]) -> tuple[SearchResult, SearchResult]:
    """(inbound, sent) results for one account; one that isn't `ok` has nothing to search."""
    if row.get("status") != "ok":
        return (None, [], None), (None, [], None)
    alias = row["alias"]
    return await asyncio.gather(
        search(alias, NEW_MAIL_QUERY, "in"), search(alias, SENT_MAIL_QUERY, "out")
    )


def _count_files(folder: Path) -> int:
    """Regular files directly in `folder`; 0 when it isn't there (nothing downloaded yet)."""
    try:
        return sum(1 for entry in folder.iterdir() if entry.is_file())
    except OSError:
        return 0


def _record_changes(
    ctx: ProviderContext, old: dict[str, dict[str, Any]], new: dict[str, dict[str, Any]]
) -> None:
    """Write the rows a status change or a rise in either count implies (none for a new alias)."""
    for alias, account in new.items():
        before = old.get(alias)
        if before is None:
            continue
        if before["status"] != account["status"]:
            names = (
                STATUS_WORDS.get(before["status"], before["status"]),
                STATUS_WORDS.get(account["status"], account["status"]),
            )
            ctx.activity.record(
                "mail", f"{alias}: {names[0]} → {names[1]}", tags={"account": alias}
            )
        _record_rise(ctx, alias, before["new_count"], account["new_count"], "in")
        _record_rise(ctx, alias, before["sent_count"], account["sent_count"], "out")


def _record_rise(
    ctx: ProviderContext, alias: str, was: int | None, now: int | None, direction: str
) -> None:
    """Write a tagged row when a mail count (known in both reads) went up."""
    if was is None or now is None or now <= was:
        return
    words = f"{now} new in {alias}" if direction == "in" else f"{now} sent from {alias}"
    ctx.activity.record("mail", words, tags={"account": alias, "direction": direction})


PROVIDER = MailProvider()
