"""`vault import`: add job-site logins piped in as JSON, under one unlock.

`fleet migrate` pipes jobhunt's accounts in on a new PC:
`{"v":1,"logins":[{"site","username","password"}]}`. A terminal on stdin is refused. Nothing
already in the vault is changed, every new login asks before each fill, and only counts are
printed: no message ever quotes what arrived.
"""

import argparse
import asyncio
import dataclasses
import json
from typing import TextIO

from vault.audit import EVENT_ADD
from vault.cli.context import CliContext
from vault.cli.lock import dialog_lock
from vault.cli.terminal import CliError
from vault.crypto import DecryptionError
from vault.origin import OriginError, parse_registered_origin
from vault.store import (
    CREDENTIAL_ID_PATTERN,
    DEFAULT_POLICY,
    MAX_NAME_CHARS,
    CredentialMeta,
    CredentialRecord,
    TamperedRecordError,
    VaultData,
    load_vault,
    open_credential,
    save_vault,
    seal_credential,
    unlocked_dek,
    username_hint,
)
from vault.unlock import UnlockError

NAME = "import"
HELP = "Add job-site logins piped in as JSON (fleet migrate runs this)."
RESULT_OK = "ok"
INPUT_VERSION = 1
MAX_ID_CHARS = 64


@dataclasses.dataclass(frozen=True)
class _Login:
    host: str
    origin: str
    username: str
    password: str = dataclasses.field(repr=False)


def add_arguments(parser: argparse.ArgumentParser) -> None:
    """`import` takes no arguments: everything arrives on stdin."""


def run(args: argparse.Namespace, context: CliContext) -> int:
    """Add the piped logins that aren't there yet. Returns the exit code.

    Raises:
        CliError: A terminal on stdin, malformed input, or the unlock failed.
        VaultNotInitializedError: There's no vault.
    """
    if context.stdin.isatty():
        raise CliError("refusing: `vault import` reads from a pipe; `fleet migrate` runs it")
    logins = _read_logins(context.stdin)
    with dialog_lock(context.lock_path):
        data = load_vault(context.store_path)
        added: list[str] = []
        if logins:
            try:
                data, added = asyncio.run(_add_all(context, data, logins))
            except (UnlockError, DecryptionError, TamperedRecordError):
                raise CliError("could not unlock the vault; nothing was added") from None
        if added:
            save_vault(context.store_path, data)
    for credential_id in added:
        context.audit.record(EVENT_ADD, credential_id, RESULT_OK)
    context.out(json.dumps({"added": len(added), "skipped": len(logins) - len(added)}))
    return 0


def _read_logins(stdin: TextIO) -> list[_Login]:
    """The checked logins; all of them are checked before the owner is asked to unlock."""
    try:
        # The bytes, when there are any: Windows would read a pipe in its ANSI code page.
        buffer = getattr(stdin, "buffer", None)
        text = buffer.read().decode("utf-8-sig") if buffer else stdin.read()
        data = json.loads(text)
        if data["v"] != INPUT_VERSION:
            raise CliError("the logins are of an unknown version; nothing was added")
        return [_login(raw) for raw in data["logins"]]
    except (ValueError, KeyError, TypeError):
        # `from None`: the original error could quote a password.
        raise CliError("what arrived isn't a list of logins; nothing was added") from None


def _login(raw: dict) -> _Login:
    site, username, password = raw["site"], raw["username"], raw["password"]
    if not all(isinstance(value, str) for value in (site, username, password)) or not password:
        raise ValueError("not a login")
    try:
        origin = parse_registered_origin(f"https://{site}")
    except OriginError:
        raise ValueError("not a site") from None
    host = origin.removeprefix("https://")
    if not CREDENTIAL_ID_PATTERN.fullmatch(_base_id(host)):  # e.g. a port
        raise ValueError("not a site")
    return _Login(host, origin, username, password)


def _base_id(host: str) -> str:
    return f"job-{host.replace('.', '-')}"[:MAX_ID_CHARS]


async def _add_all(
    context: CliContext, data: VaultData, logins: list[_Login]
) -> tuple[VaultData, list[str]]:
    """Unlock once and seal every login the vault doesn't hold: (new data, added ids)."""
    added = []
    async with unlocked_dek(data.header, context.unlocker_for(data.header.provider)) as dek:
        for login in logins:
            credential_id = _free_id(dek, data, login)
            if credential_id is None:
                continue
            meta = CredentialMeta(
                credential_id,
                f"Job site: {login.host}"[:MAX_NAME_CHARS],
                (login.origin,),
                username_hint(login.username),
                dict(DEFAULT_POLICY),
            )
            record = seal_credential(dek, data.header, meta, login.username, login.password)
            data = data.with_record(record)
            added.append(credential_id)
    return data, added


def _free_id(dek: bytearray, data: VaultData, login: _Login) -> str | None:
    """The id to add `login` under, or None when it's there already."""
    base = _base_id(login.host)
    credential_id, number = base, 1
    while (record := data.find(credential_id)) is not None:
        if _holds(dek, data, record, login):
            return None
        number += 1
        suffix = f"-{number}"
        credential_id = base[: MAX_ID_CHARS - len(suffix)] + suffix
    return credential_id


def _holds(dek: bytearray, data: VaultData, record: CredentialRecord, login: _Login) -> bool:
    """Whether `record` is this origin's and this username's (usernames are sealed)."""
    if login.origin not in record.meta.origins:
        return False
    return open_credential(dek, data.header, record).username.reveal() == login.username
