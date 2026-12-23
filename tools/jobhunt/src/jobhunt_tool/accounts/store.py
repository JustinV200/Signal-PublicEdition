"""The sealed account store, .state/accounts.json, and the `account` command's rules.

Same shape as account.ps1 writes ({host: {email, status, password, updated}}), so the
console reads it as it is. The password is on disk only sealed. It never locks on a
person, so unattended runs work.
"""

import base64
import json
import os
import re
import tempfile
from datetime import datetime
from pathlib import Path

from signal_jsonstate.lock import state_lock

from jobhunt_tool import paths
from jobhunt_tool.accounts import seal
from jobhunt_tool.accounts.key import OWNER_ONLY_DIR_MODE, SealError
from jobhunt_tool.accounts.password import new_password
from jobhunt_tool.errors import Refused
from jobhunt_tool.settings import load_settings, require_applicant

HOST_PATTERN = r"[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+"
CANT_OPEN = "the saved job passwords can't be opened; move .state/accounts.json aside to start over"


def account_line(site: str, confirm: bool = False, email: str | None = None) -> str:
    """One JSON line {site, email, status, password} for a host, making the entry if new.

    Args:
        site: The site's host name.
        confirm: Mark the existing entry "created" (the sign-up worked).
        email: The address for a new entry, else config.toml's [applicant] account_email; an
            existing entry keeps its own.

    Raises:
        Refused: Not a host name, -Confirm without an entry, or the store can't be
            opened (nothing is written then).
        StateFileError: Another writer held the store's lock too long.
        OSError: The store couldn't be read or written.
        ConfigError: No email given and config.toml lacks the applicant's values.
    """
    host = site.strip().lower()
    if not re.fullmatch(HOST_PATTERN, host):
        raise Refused(
            f"not a host name: {site} (pass the site's host, like acme.wd5.myworkdayjobs.com)"
        )
    with state_lock(paths.STATE_DIR / "accounts.lock"):
        accounts = _read()
        entry = accounts.get(host)
        if confirm and entry is None:
            raise Refused(f"no account for {host}; get its password first")
        if entry is None:
            email = email or require_applicant(load_settings(paths.CONFIG_PATH)).account_email
            entry, password = _new_entry(accounts, host, email)
            accounts[host] = entry
            _write(accounts)
        else:
            password = _open(host, entry)
            if confirm:
                entry.update(status="created", updated=_now())
                _write(accounts)
    line = {
        "site": host,
        "email": entry.get("email"),
        "status": entry.get("status"),
        "password": password,
    }
    return json.dumps(line, separators=(",", ":"))


def list_hosts() -> list[tuple[str, str]]:
    """(host, status) of every entry; opens no password.

    Raises:
        Refused: The store isn't readable JSON.
    """
    return [(host, str(entry.get("status", ""))) for host, entry in _read().items()]


def _store_path() -> Path:
    return paths.STATE_DIR / "accounts.json"


def _now() -> str:
    return datetime.now().astimezone().isoformat()


def _new_entry(accounts: dict, host: str, email: str) -> tuple[dict, str]:
    # A lost or changed key must not get a replacement: the old entries would be
    # unreadable for good. Opening one of them proves the key is still theirs.
    if accounts:
        _open(*next(iter(accounts.items())))
    password = new_password()
    try:
        sealed = seal.protect(password.encode(), host.encode())
    except SealError as error:
        raise Refused(str(error)) from None
    entry = {
        "email": email,
        "status": "pending",
        "password": base64.b64encode(sealed).decode("ascii"),
        "updated": _now(),
    }
    return entry, password


def _open(host: str, entry: dict) -> str:
    try:
        blob = base64.b64decode(entry["password"], validate=True)
        return seal.unprotect(blob, host.encode()).decode()
    except (SealError, KeyError, TypeError, ValueError):
        raise Refused(CANT_OPEN) from None


def _read() -> dict:
    try:
        data = _store_path().read_bytes()
    except FileNotFoundError:
        return {}
    # A broken file is refused, never read as empty: the next write would replace it.
    try:
        accounts = json.loads(data)
    except ValueError:
        raise Refused(CANT_OPEN) from None
    if not isinstance(accounts, dict) or not all(isinstance(e, dict) for e in accounts.values()):
        raise Refused(CANT_OPEN)
    return accounts


def _write(accounts: dict) -> None:
    path = _store_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(path.parent, OWNER_ONLY_DIR_MODE)
    # mkstemp makes the file 0600, and the replace keeps a crash from leaving half a file.
    descriptor, temp_name = tempfile.mkstemp(dir=path.parent, prefix=".accounts.", suffix=".tmp")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as file:
            json.dump(accounts, file, indent=1)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temp_name, path)
    finally:
        Path(temp_name).unlink(missing_ok=True)
