"""expected_address: the address `calendar add` checks the sign-in against without --email.

Signing in again expects the account already saved, which may not be the one the digest
emails go to. A first sign-in expects the owner's own address, from the mail tool's state file.

The mail tool owns the file and the strict rules for it (tools/mail's config/owner_address.py).
This only needs one address to compare.
"""

import re
from pathlib import Path

from calendar_tool.auth.token_file import load_sign_in
from calendar_tool.errors import ReauthRequired, SetupError

_ONE_ADDRESS = re.compile(r"[^@\s,;<>\"]+@[^@\s,;<>\"]+")


def expected_address(token_path: Path, owner_path: Path) -> str:
    """The saved sign-in's address, or with no readable sign-in the one in `owner_path`.

    Raises:
        SetupError: Neither is there: `owner_path` is missing, unreadable or doesn't hold
            exactly one address.
    """
    try:
        return load_sign_in(token_path).email
    except (SetupError, ReauthRequired):
        pass  # a first sign-in, or a token file that no longer opens
    try:
        address = owner_path.read_text(encoding="utf-8-sig").strip()
    except (OSError, UnicodeDecodeError):
        address = ""
    if not _ONE_ADDRESS.fullmatch(address):
        raise SetupError(
            "Your own email address isn't set. Run "
            "`uv run --project tools/setup --frozen setup step mail email`, "
            "or give it here with `calendar add --email <address>`."
        )
    return address
