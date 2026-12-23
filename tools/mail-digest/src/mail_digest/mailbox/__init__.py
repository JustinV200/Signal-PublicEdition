"""mail_digest.mailbox: routine step 2 in code (account check, paged Gmail search, triage rules)."""

from mail_digest.mailbox.accounts import load_aliases
from mail_digest.mailbox.client import CliMailClient, MailClient, MailToolError
from mail_digest.mailbox.gather import SEARCH_FAILED, AccountProblem, GatheredMail, gather_mail
from mail_digest.mailbox.triage import Triage, apply_triage, load_triage

__all__ = [
    "SEARCH_FAILED",
    "AccountProblem",
    "CliMailClient",
    "GatheredMail",
    "MailClient",
    "MailToolError",
    "Triage",
    "apply_triage",
    "gather_mail",
    "load_aliases",
    "load_triage",
]
