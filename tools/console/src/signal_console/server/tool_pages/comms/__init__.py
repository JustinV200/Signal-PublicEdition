"""The comms group's tool pages: mail, calendar, Texts (rcs), mail digest and brief.

Each module defines `PROVIDER` (see `tool_pages.discovery`); `_shared/` holds what they share
(the CLI runner, the minute cache, untrusted-text handling). The public API is the two page
actions the routes call: `start_digest_run` (Run now) and `ack_seen` (Got it); `entry_view`
is one brief entry as the page shows it (the Needs you list reuses it); `read_mail_accounts`
is the mail tool's accounts (the schedule page and the mail `accounts` choices use it);
`new_mail` is the unread personal mail a desktop shell notifies about, and `calendar_events`
the events it shows and reminds of.
"""

from signal_console.server.tool_pages.comms._new_mail import new_mail
from signal_console.server.tool_pages.comms._shared.mail_accounts import read_mail_accounts
from signal_console.server.tool_pages.comms._shell_calendar import calendar_events
from signal_console.server.tool_pages.comms.brief import ack_seen, entry_view
from signal_console.server.tool_pages.comms.mail_digest import start_digest_run

__all__ = [
    "ack_seen",
    "calendar_events",
    "entry_view",
    "new_mail",
    "read_mail_accounts",
    "start_digest_run",
]
