"""`mail owner-address ADDRESS`: save the owner's own address, which `mail send-self` mails.

The setup window's and terminal's "Your Gmail address" step runs it too.
"""

import argparse

from mail_tool.auth import write_owner_only
from mail_tool.config import parse_owner_address, paths

EXIT_OK = 0


def set_owner_address(args: argparse.Namespace) -> int:
    """Save args.address to `.state/owner-address.txt`.

    Raises:
        SetupError: It isn't exactly one address; the saved one is unchanged.
    """
    address = parse_owner_address(args.address)
    write_owner_only(paths.OWNER_ADDRESS_PATH, f"{address}\n".encode())
    print("Saved your own address.")
    return EXIT_OK
