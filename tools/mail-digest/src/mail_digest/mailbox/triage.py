"""The owner's triage rules ([triage] in mail-digest.toml): senders to skip or always keep.

Applied in code before claude starts. A skipped sender's mail never reaches the model,
and an always-kept sender's messages get "owner_rule": "always", a field the runner adds
(not email text) that the routine reads. The mail-rules skill sets the lists through
`setup config mail-digest`.
"""

import dataclasses
import logging
import re
import tomllib
from dataclasses import dataclass
from email.utils import parseaddr
from pathlib import Path

from mail_digest.mailbox.gather import GatheredMail
from mail_digest.settings import MODELS_PATH

log = logging.getLogger(__name__)

OWNER_RULE_KEY = "owner_rule"
ALWAYS = "always"
_TAG_OPEN, _TAG_CLOSE = "<untrusted_email_content>", "</untrusted_email_content>"
# An address, or "@domain" for a whole domain and its subdomains. Lowercase only
# (entries are lowercased first).
_ADDRESS = re.compile(r"[a-z0-9._%+-]+@[a-z0-9-]+(?:\.[a-z0-9-]+)+")
_DOMAIN = re.compile(r"@[a-z0-9-]+(?:\.[a-z0-9-]+)+")
# "Name <address>" with one angle pair, for names parseaddr gives up on ("Shop, Inc <a@b.c>").
_TRAILING_ANGLE = re.compile(r"[^<>]*<\s*([^<>\s]+)\s*>\s*")


@dataclass(frozen=True)
class Triage:
    """skip: rules whose mail is dropped; always: rules whose mail is marked.

    Each rule is an address or an @domain.
    """

    skip: frozenset[str] = frozenset()
    always: frozenset[str] = frozenset()


def _rules(table: dict, key: str) -> frozenset[str]:
    """The valid entries of table[key]; a bad list or entry is dropped with a warning."""
    value = table.get(key, [])
    if not isinstance(value, list):
        log.warning("mail-digest.toml: triage.%s isn't a list; ignoring it", key)
        return frozenset()
    kept = set()
    for entry in value:
        text = entry.strip().lower() if isinstance(entry, str) else ""
        if _ADDRESS.fullmatch(text) or _DOMAIN.fullmatch(text):
            kept.add(text)
        else:
            log.warning("mail-digest.toml: triage.%s has an entry that isn't an address", key)
    return frozenset(kept)


def load_triage(path: Path | None = None) -> Triage:
    """The rules in `path` (default: MODELS_PATH, read at call time). Never raises.

    A missing file or table gives no rules. An unreadable file or a TOML error gives no
    rules, with a warning. A list that isn't a list gives no rules for it, and an entry
    that isn't an address or @domain is dropped, each with a warning. An entry in both
    lists counts as always (missing wanted mail costs more than reading an unwanted one).
    """
    path = path or MODELS_PATH
    try:
        table = tomllib.loads(path.read_text(encoding="utf-8")).get("triage", {})
    except FileNotFoundError:
        return Triage()
    except (OSError, ValueError) as error:  # unreadable, not UTF-8, or a TOML error
        log.warning("%s: can't read it (%s); using no triage rules", path.name, error)
        return Triage()
    if not isinstance(table, dict):
        return Triage()
    always = _rules(table, "always_senders")
    return Triage(skip=_rules(table, "skip_senders") - always, always=always)


def sender_address(from_field: object) -> str:
    """The lowercased address in a message's `from` (the mail tool's wrapped text), or "".

    When parseaddr finds none (a comma in the display name), the text's single trailing
    <address> is used. Two angle addresses, or none, give "".
    """
    if not isinstance(from_field, str):
        return ""
    text = from_field.strip().removeprefix(_TAG_OPEN).removesuffix(_TAG_CLOSE)
    # parseaddr takes the real address, so a display name that looks like one can't match.
    address = parseaddr(text)[1].lower()
    if _ADDRESS.fullmatch(address):
        return address
    # The display name is never parsed for an address; only the one <...> pair is read.
    angle = _TRAILING_ANGLE.fullmatch(text) if text.count("<") == text.count(">") == 1 else None
    address = angle.group(1).lower() if angle else ""
    return address if _ADDRESS.fullmatch(address) else ""


def matches(address: str, rules: frozenset[str]) -> bool:
    """True when `address` is a rule, or its domain is an @domain rule or a subdomain of one."""
    if not address:
        return False
    if address in rules:
        return True
    domain = "@" + address.partition("@")[2]
    while domain:
        if domain in rules:
            return True
        # "@a.b.c" -> "@b.c"; stop once only the top-level part is left.
        _, dot, rest = domain[1:].partition(".")
        domain = "@" + rest if dot and "." in rest else ""
    return False


def apply_triage(mail: GatheredMail, triage: Triage) -> tuple[GatheredMail, int]:
    """`mail` with skipped senders' messages removed and always senders' messages marked,
    and how many were removed. `completed` and `problems` are unchanged, so the windows
    still move.
    """
    removed = 0
    kept: dict[str, list[dict]] = {}
    for alias, messages in mail.messages.items():
        kept[alias] = []
        for message in messages:
            address = sender_address(message.get("from"))
            if matches(address, triage.always):
                kept[alias].append({**message, OWNER_RULE_KEY: ALWAYS})
            elif matches(address, triage.skip):
                removed += 1
            else:
                kept[alias].append(message)
    return dataclasses.replace(mail, messages=kept), removed
