"""Owner-only ACL on gmcli's store folder, and the check `rcs status` runs on it.

The icacls sequence is copied from tools/mail (auth/owner_acl.py, itself from
tools/sessions), because tools never import each other. Mail locks one file;
the store is a folder, so the grant carries (OI)(CI) for everything created
inside it, and existing children are reset to inherit from it. The store holds
Google sign-in cookies in plaintext (session.json); this ACL and the BitLocker
check are the at-rest protection the owner chose.
"""

import getpass
import os
import re
import subprocess
from pathlib import Path

OWNER_ONLY_MODE = 0o700
_GROUP_OTHER_BITS = 0o077
# icacls prints "<path> ACCOUNT:(flags)" then "<spaces>ACCOUNT:(flags)" per entry.
_ACE = re.compile(r"^(.+?):\(")


class AclError(Exception):
    """icacls couldn't restrict the store; the message has its output."""


def owner_account() -> str:
    """This user as icacls names it: DOMAIN\\user, or user without a domain."""
    user = getpass.getuser()
    domain = os.environ.get("USERDOMAIN")
    return f"{domain}\\{user}" if domain else user


def restrict_store(store: Path) -> None:
    """Create the store if needed and make it (and everything in it) owner-only.

    Raises:
        AclError: icacls failed; the store must not be used until it's fixed.
    """
    store.mkdir(parents=True, exist_ok=True)
    if os.name != "nt":
        store.chmod(OWNER_ONLY_MODE)
        return
    # Drop inherited entries and grant this user alone, inherited by new children.
    _icacls([str(store), "/inheritance:r", "/grant:r", f"{owner_account()}:(OI)(CI)F"])
    if any(store.iterdir()):
        # Children made before the lock-down: replace their ACLs with the folder's.
        _icacls([str(store / "*"), "/reset", "/T"])


def is_owner_only(path: Path) -> bool | None:
    """Whether only this user has any access to `path`; None if it can't be checked."""
    if not path.exists():
        return None
    if os.name != "nt":
        return path.stat().st_mode & _GROUP_OTHER_BITS == 0
    completed = subprocess.run(
        ["icacls", str(path)], capture_output=True, text=True, errors="replace", check=False
    )
    if completed.returncode != 0:
        return None
    accounts = set()
    for index, line in enumerate(completed.stdout.splitlines()):
        entry = line[len(str(path)) :] if index == 0 else line
        match = _ACE.match(entry.strip())
        if match:
            accounts.add(match.group(1).casefold())
    return accounts == {owner_account().casefold()}


def _icacls(args: list[str]) -> None:
    completed = subprocess.run(
        ["icacls", *args], capture_output=True, text=True, errors="replace", check=False
    )
    if completed.returncode != 0:
        output = (completed.stdout + completed.stderr).strip()
        raise AclError(f"icacls failed: {output}")
