"""Which mail tool aliases the digest reads ([accounts] aliases in mail-digest.toml)."""

import logging
import re
import tomllib
from collections.abc import Iterable
from pathlib import Path

from mail_digest.settings import MODELS_PATH

log = logging.getLogger(__name__)

# The same slug an announced key allows ("signin|<alias>|<week>").
ALIAS = re.compile(r"[a-z0-9][a-z0-9-]{0,39}")


def load_aliases(known: Iterable[str], path: Path | None = None) -> tuple[str, ...]:
    """The aliases to digest. Never raises.

    known: the aliases the mail tool lists plus those earlier runs have digested (the
    state's windows). With no usable list in `path` (default: MODELS_PATH, read at call
    time), the result is all of them, so an account never drops out just because the
    setting is missing or mistyped. A list that isn't a non-empty list of aliases is
    warned about.
    """
    path = path or MODELS_PATH
    try:
        table = tomllib.loads(path.read_text(encoding="utf-8")).get("accounts", {})
        aliases = table.get("aliases") if isinstance(table, dict) else table
    except FileNotFoundError:
        aliases = None
    except (OSError, ValueError) as error:  # unreadable, not UTF-8, or a TOML error
        log.warning("%s: can't read it (%s); using every account", path.name, error)
        aliases = None
    if isinstance(aliases, list) and aliases and all(_is_alias(a) for a in aliases):
        return tuple(dict.fromkeys(aliases))
    if aliases is not None:
        log.warning("%s: accounts.aliases isn't a list of aliases; ignoring it", path.name)
    every = sorted(set(known))
    for alias in every:
        if not _is_alias(alias):
            log.warning("account %r can't be digested: use a-z, 0-9 and - in its alias", alias)
    return tuple(a for a in every if _is_alias(a))


def _is_alias(value: object) -> bool:
    """True if value is a well-formed alias."""
    return isinstance(value, str) and ALIAS.fullmatch(value) is not None
