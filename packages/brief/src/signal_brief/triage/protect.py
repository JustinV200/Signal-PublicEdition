"""Protected waits: the ones triage must never close, merge or mark stale.

A wait is protected when its text touches security, permissions, money, sending or
deleting, when it names a deadline within 48 hours (or past, or unreadable), or when
it is urgent or high priority. The term lists over-protect on purpose: a term matches
at a word start with any ending ("pay" hits "payment", not "display"), so triage does
less rather than risk touching something that matters.
"""

import re
from datetime import datetime

from signal_brief.log import Entry
from signal_brief.triage.deadline import deadline_within

PROTECTED_TERMS: dict[str, tuple[str, ...]] = {
    "security": (
        "security",
        "secure",
        "password",
        "passcode",
        "2fa",
        "mfa",
        "otp",
        "login",
        "log in",
        "sign in",
        "sign-in",
        "credential",
        "token",
        "api key",
        "secret",
        "ssh",
        "vulnerab",
        "breach",
        "phish",
        "hack",
        "malware",
        "virus",
        "duo",
        "encrypt",
    ),
    "permissions": (
        "permission",
        "approve",
        "approval",
        "allow",
        "deny",
        "access",
        "grant",
        "consent",
        "authoriz",
        "authoris",
        "admin",
        "sudo",
        "role",
        "share",
    ),
    "money": (
        "pay",
        "invoice",
        "bill",
        "refund",
        "charge",
        "purchase",
        "buy",
        "order",
        "price",
        "cost",
        "tuition",
        "bank",
        "card",
        "transfer",
        "venmo",
        "zelle",
        "paypal",
        "salary",
        "offer",
        "subscription",
        "fee",
        "budget",
        "trade",
        "trading",
        "stock",
        "tax",
        "usd",
        "dollar",
        "loan",
        "rent",
    ),
    "sends": (
        "send",
        "sent",
        "email",
        "e-mail",
        "mail",
        "reply",
        "respond",
        "text",
        "sms",
        "message",
        "post",
        "publish",
        "submit",
        "rsvp",
        "invite",
        "push",
        "forward",
    ),
    "deletes": (
        "delete",
        "remove",
        "erase",
        "wipe",
        "purge",
        "drop",
        "uninstall",
        "cancel",
        "unsubscribe",
        "revoke",
        "force-push",
        "destroy",
    ),
}
MONEY_SYMBOLS = ("$", "€", "£")
PROTECTED_PRIORITIES = ("urgent", "high")

# One regex per category: a term at a word start, any ending.
_CATEGORY_PATTERNS = {
    category: re.compile("(?<![a-z0-9])(?:" + "|".join(re.escape(t) for t in terms) + ")")
    for category, terms in PROTECTED_TERMS.items()
}


def protected_reasons(entry: Entry, now: datetime) -> tuple[str, ...]:
    """Why triage must leave this entry alone: category names, plus "deadline" and "priority".

    Args:
        entry: The wait to check.
        now: The current time (aware), for the deadline rule.

    Returns:
        The reasons in the order of PROTECTED_TERMS, then "deadline", then "priority";
        () means triage may act on it.
    """
    text = f"{entry.content.title}\n{entry.content.detail}".casefold()
    hits = {name for name, pattern in _CATEGORY_PATTERNS.items() if pattern.search(text)}
    if any(symbol in text for symbol in MONEY_SYMBOLS):
        hits.add("money")
    reasons = [name for name in PROTECTED_TERMS if name in hits]
    if deadline_within(text, now):
        reasons.append("deadline")
    if entry.content.priority in PROTECTED_PRIORITIES:
        reasons.append("priority")
    return tuple(reasons)
