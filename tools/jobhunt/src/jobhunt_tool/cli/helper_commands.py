"""`account`, `scan-boards` and `tailor-resume`: the Linux side of the run's three helper scripts.

The flags keep the PowerShell names. The handlers import their package only when run, so
wiring the parsers costs nothing and works on Windows, where the .ps1 scripts do this job.
"""

import argparse
import sys
from datetime import date

from jobhunt_tool.errors import Refused

DEFAULT_TIMEOUT_S = 20
# The graduating class searched for is next year's from this month on.
NEXT_CLASS_FROM_MONTH = 7


def add_helper_parsers(sub: argparse._SubParsersAction) -> None:
    """Add the three commands to the `jobhunt` subparsers."""
    _add_account(sub.add_parser("account", help="a job site account's password (Linux)"))
    _add_scan(sub.add_parser("scan-boards", help="scan company job boards (Linux)"))
    _add_tailor(sub.add_parser("tailor-resume", help="make a tailored resume (Linux)"))


def _add_account(parser: argparse.ArgumentParser) -> None:
    what = parser.add_mutually_exclusive_group(required=True)
    what.add_argument("-Site", dest="site", help="the site's host name")
    what.add_argument("-Hosts", dest="hosts", action="store_true", help="list hosts and status")
    parser.add_argument("-Confirm", dest="confirm", action="store_true", help="the sign-up worked")
    parser.add_argument("-Email", dest="email")
    parser.set_defaults(run=account_command)


def _add_scan(parser: argparse.ArgumentParser) -> None:
    today = date.today()
    grad_year = today.year + (today.month >= NEXT_CLASS_FROM_MONTH)
    parser.add_argument("-Boards", dest="boards", required=True)
    parser.add_argument("-Locations", dest="locations", nargs="+", required=True)
    parser.add_argument("-Abroad", dest="abroad", default="")
    parser.add_argument("-Tracker", dest="tracker", nargs="*", default=[])
    parser.add_argument("-Out", dest="out")
    parser.add_argument("-TimeoutSec", dest="timeout_s", type=int, default=DEFAULT_TIMEOUT_S)
    parser.add_argument("-GradYear", dest="grad_year", type=int, default=grad_year)
    parser.set_defaults(run=scan_boards_command)


def _add_tailor(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("-List", dest="list", action="store_true")
    parser.add_argument("-Spec", dest="spec")
    parser.add_argument("-Name", dest="name")
    parser.add_argument("-Base", dest="base")
    parser.add_argument("-OutDir", dest="out_dir")
    parser.set_defaults(run=tailor_resume_command)


def account_command(args: argparse.Namespace) -> int:
    """`account -Site HOST [-Confirm] [-Email E]` or `account -Hosts`."""
    _refuse_on_windows()
    from jobhunt_tool import accounts

    if args.hosts:
        for host, status in accounts.list_hosts():
            print(host, status)
        return 0
    print(accounts.account_line(args.site, args.confirm, args.email))
    return 0


def scan_boards_command(args: argparse.Namespace) -> int:
    """`scan-boards -Boards F -Locations P [P ...]`: writes the candidates file."""
    _refuse_on_windows()
    from jobhunt_tool import boards

    print(boards.scan_boards(args))
    return 0


def tailor_resume_command(args: argparse.Namespace) -> int:
    """`tailor-resume -List` or `tailor-resume -Spec F -Name N`."""
    _refuse_on_windows()
    from jobhunt_tool import resume

    if args.list:
        print("\n".join(resume.base_paragraphs(args.base)))
        return 0
    if not args.spec or not args.name:
        raise Refused("use -List, or -Spec <edits.json> -Name <file name>")
    print(resume.tailor(args.spec, args.name, args.base, args.out_dir))
    return 0


def _refuse_on_windows() -> None:
    if sys.platform == "win32":
        raise Refused("on Windows use the .ps1 script")
