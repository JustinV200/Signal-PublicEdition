"""The owner's own email address: the one line in `.state/owner-address.txt`.

It is the only address `mail send-self` sends to, with no dialog, and there is no default:
anything but exactly one plain address is refused. `mail owner-address` saves it. No error
here quotes the file's text.
"""

import re

from mail_tool.config import paths
from mail_tool.errors import SetupError

# One bare address: no display name, list, quotes or spaces, so it can't name a second person.
_ADDRESS = re.compile(r"[A-Za-z0-9][A-Za-z0-9._%+'-]*@(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,}")
# RFC 5321's limit on a whole address.
MAX_ADDRESS_CHARS = 254
SET_COMMAND = "uv run --project tools/setup --frozen setup step mail email"


def parse_owner_address(text: str) -> str:
    """`text` as one bare email address, without the spaces or line break around it.

    Raises:
        SetupError: It is empty, malformed or more than one address.
    """
    address = text.strip()
    if len(address) > MAX_ADDRESS_CHARS or not _ADDRESS.fullmatch(address):
        raise SetupError("That isn't exactly one plain email address, such as you@example.com.")
    return address


def load_owner_address() -> str:
    """The saved address, read afresh on each call.

    Raises:
        SetupError: The file is missing, unreadable or doesn't hold exactly one address.
            The message says what to run.
    """
    try:
        # utf-8-sig: Windows PowerShell puts a BOM in front of the text files it writes.
        return parse_owner_address(paths.OWNER_ADDRESS_PATH.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        problem = "Your own email address isn't set"
    except (OSError, UnicodeDecodeError, SetupError):
        problem = "Your own email address is saved wrongly (it must be exactly one address)"
    raise SetupError(f"{problem}. Run: {SET_COMMAND}")
